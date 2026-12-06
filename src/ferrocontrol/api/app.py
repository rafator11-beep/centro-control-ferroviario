"""API REST (FastAPI) del centro de control."""

from __future__ import annotations

import json
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request, Response
from pydantic import BaseModel, Field

from ..almacen import Store
from ..config import Settings, get_settings
from ..ingesta import RadarDeTrenesClient
from ..monitorizacion import Metrics
from ..rag import ProtocolIndex
from .servicio import ControlService

MAP_COLUMNS = ["id", "train_code", "product", "lat", "lon", "delay_min", "late", "origin",
               "destination", "next_station"]


class Consulta(BaseModel):
    pregunta: str = Field(min_length=1, max_length=2000)


def build_service(settings: Settings | None = None) -> ControlService:
    settings = settings or get_settings()
    return ControlService(settings, RadarDeTrenesClient(settings), Store(settings.db_path),
                          ProtocolIndex.from_directory(settings.docs_path), Metrics())


def create_app(service: ControlService | None = None, *, background: bool = True) -> FastAPI:
    svc = service or build_service()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        svc.bootstrap()
        if background:
            svc.start()
        yield
        svc.stop()

    app = FastAPI(title="Centro de control ferroviario", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def measure(request: Request, call_next):
        t0 = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            endpoint = getattr(route, "path", "no_encontrada")
            svc.metrics.http_requests.labels(endpoint=endpoint, status=str(status)).inc()
            svc.metrics.http_latency.labels(endpoint=endpoint).observe(time.perf_counter() - t0)
            if status >= 500:
                svc.metrics.http_errors.labels(endpoint=endpoint).inc()

    @app.get("/health")
    def health() -> dict:
        s = svc.state
        return {"status": "ok", "data_source": s.meta.get("source"), "updated_at": s.meta.get("updated_at"),
                "data_age_s": svc.data_age(), "trains": int(len(s.fleet)),
                "agent_mode": "llm" if svc.settings.llm_enabled else "local"}

    @app.get("/api/resumen")
    def resumen() -> dict:
        return svc.summary()

    @app.get("/api/trenes")
    def trenes(min_retraso: int = Query(0, ge=0), limite: int = Query(2000, ge=1, le=5000)) -> list[dict]:
        df = svc.state.fleet
        if df.empty:
            return []
        sel = df[df["delay_min"] >= min_retraso].sort_values("delay_min", ascending=False).head(limite)
        return json.loads(sel[MAP_COLUMNS].to_json(orient="records"))

    @app.get("/api/anomalias")
    def anomalias() -> list[dict]:
        return [a.to_dict() for a in svc.state.anomalies]

    @app.get("/api/incidencias")
    def incidencias() -> list[dict]:
        a = svc.state.alerts
        return [] if a.empty else json.loads(a.to_json(orient="records"))

    @app.get("/api/historial")
    def historial() -> list[dict]:
        return json.loads(svc.store.history().to_json(orient="records"))

    @app.post("/api/consulta")
    def consulta(body: Consulta) -> dict:
        return svc.ask(body.pregunta).to_dict()

    @app.get("/metrics")
    def metrics() -> Response:
        age = svc.data_age()
        if age >= 0:
            svc.metrics.data_age.set(age)
        return Response(svc.metrics.render(), media_type="text/plain; version=0.0.4")

    return app


def app() -> FastAPI:  # para `uvicorn ferrocontrol.api.app:app --factory`
    return create_app()
