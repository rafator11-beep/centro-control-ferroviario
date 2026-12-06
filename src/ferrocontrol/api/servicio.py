"""Servicio de aplicacion: mantiene el estado de la red actualizado y atiende consultas.

Orden de preferencia de los datos: lectura en vivo -> ultimo estado guardado (cache) -> muestra
local incluida en el repositorio. Asi el panel siempre tiene algo que mostrar y el origen queda
visible (`meta.source`) para no hacer pasar datos viejos por datos en tiempo real.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd

from ..agentes import AgentResponse, ControlAgent
from ..agentes.tools import Tools
from ..almacen import Store
from ..anomalias import detect_all
from ..config import STATION_NAMES, Settings
from ..estado import NetworkState
from ..ingesta import DataSourceError, RadarDeTrenesClient, clean_alerts, clean_fleet
from ..monitorizacion import Metrics
from ..rag import ProtocolIndex

log = logging.getLogger(__name__)
SOURCE_VALUE = {"live": 1.0, "cache": 0.5, "sample": 0.0}


class ControlService:
    def __init__(self, settings: Settings, client: RadarDeTrenesClient | None, store: Store,
                 rag: ProtocolIndex, metrics: Metrics):
        self.settings, self.client, self.store, self.rag, self.metrics = settings, client, store, rag, metrics
        self.state = NetworkState(meta={"source": "ninguna", "updated_at": None})
        self._last_ok = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------ ciclo de datos
    def bootstrap(self) -> None:
        """Carga rapida sin red: ultimo estado guardado o, si no hay, la muestra local."""
        cached = self.store.load_latest()
        if cached:
            fleet, alerts, meta = cached
            self._publish(fleet, alerts, "cache", meta["ts"])
        elif self.settings.sample_path.exists():
            raw = json.loads(self.settings.sample_path.read_text(encoding="utf-8"))
            self._publish(clean_fleet(raw), pd.DataFrame(columns=["station_code", "station_name", "text"]),
                          "sample", None)

    def refresh(self) -> str:
        """Un ciclo de ingesta. Devuelve la fuente usada: live, cache, sample o ninguna."""
        t0 = time.perf_counter()
        try:
            if self.client is None:
                raise DataSourceError("cliente no configurado")
            fleet = clean_fleet(self.client.fleet())
            if fleet.empty:
                raise DataSourceError("la API devolvio un snapshot vacio")
            alerts = self._fetch_alerts()
            self.store.save_snapshot(fleet, alerts, "live")
            self.store.purge(self.settings.history_days)
            self._last_ok = time.monotonic()
            self._publish(fleet, alerts, "live", datetime.now(timezone.utc).isoformat(timespec="seconds"))
            self.metrics.ingest_runs.labels(result="ok").inc()
            return "live"
        except DataSourceError as exc:
            log.warning("Ingesta fallida: %s", exc)
            self.metrics.ingest_runs.labels(result="error").inc()
            self.state.meta["error"] = str(exc)
            if self.state.meta.get("source") == "ninguna":
                self.bootstrap()
            return self.state.meta.get("source", "ninguna")
        finally:
            self.metrics.ingest_latency.observe(time.perf_counter() - t0)

    def _fetch_alerts(self) -> pd.DataFrame:
        def one(code: str) -> pd.DataFrame:
            try:
                return clean_alerts(self.client.station_alerts(code), code, STATION_NAMES.get(code, code))
            except DataSourceError:
                return pd.DataFrame(columns=["station_code", "station_name", "text"])

        with ThreadPoolExecutor(max_workers=5) as pool:
            frames = list(pool.map(one, self.settings.alert_stations))
        frames = [f for f in frames if not f.empty]
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
            columns=["station_code", "station_name", "text"])

    def _publish(self, fleet: pd.DataFrame, alerts: pd.DataFrame, source: str, updated_at: str | None) -> None:
        anomalies = detect_all(fleet, alerts, warning=self.settings.delay_warning,
                               critical=self.settings.delay_critical, baseline=self.store.baseline_by_product())
        self.state = NetworkState(fleet=fleet, alerts=alerts, anomalies=anomalies,
                                  meta={"source": source, "updated_at": updated_at})
        m = self.metrics
        m.trains.set(len(fleet))
        m.trains_late_ratio.set(float(fleet["late"].mean()) if len(fleet) else 0.0)
        m.avg_delay.set(float(fleet["delay_min"].mean()) if len(fleet) else 0.0)
        m.data_source.set(SOURCE_VALUE.get(source, 0.0))
        for sev in ("critica", "aviso"):
            m.anomalies.labels(severity=sev).set(sum(a.severity == sev for a in anomalies))

    def data_age(self) -> float:
        return round(time.monotonic() - self._last_ok, 1) if self._last_ok else -1.0

    def start(self) -> None:
        if self._thread:
            return
        def loop() -> None:
            while not self._stop.is_set():
                self.refresh()
                self._stop.wait(self.settings.refresh_seconds)
        self._thread = threading.Thread(target=loop, name="ingesta", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    # ------------------------------------------------------------------ consultas
    def ask(self, question: str) -> AgentResponse:
        tools = Tools(lambda: self.state, self.rag, self.settings.max_tool_calls)
        return ControlAgent(tools, self.settings, self.metrics).ask(question)

    def summary(self) -> dict:
        tools = Tools(lambda: self.state, self.rag, self.settings.max_tool_calls)
        return tools.call("estado_red")
