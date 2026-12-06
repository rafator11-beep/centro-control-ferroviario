"""Herramientas (solo lectura) que los agentes pueden usar.

Lista cerrada: un nombre que no este aqui no se ejecuta nunca. Ninguna herramienta modifica
circulaciones ni escribe en ningun sistema.
"""

from __future__ import annotations

from typing import Any, Callable

import pandas as pd

from ..estado import NetworkState
from ..rag import ProtocolIndex

FUENTE_DATOS = "RadarDeTrenes (datos de Renfe y ADIF, orientativos)"

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "estado_red",
        "description": "Resumen del estado actual de la red: trenes en circulación, cuántos van con retraso, retraso medio y número de anomalías.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "trenes_con_retraso",
        "description": "Lista los trenes con más retraso en este momento. Permite filtrar por retraso mínimo y por tipo de servicio.",
        "input_schema": {
            "type": "object",
            "properties": {
                "min_retraso": {"type": "integer", "description": "Retraso mínimo en minutos (por defecto 10)."},
                "producto": {"type": "string", "description": "Filtro por servicio: AVE, Alvia, Avlo, Avant, Cercanías, Regional, Media Distancia..."},
                "limite": {"type": "integer", "description": "Máximo de trenes a devolver (por defecto 10)."},
            },
            "required": [],
        },
    },
    {
        "name": "anomalias_activas",
        "description": "Anomalías detectadas ahora: retrasos fuera de lo normal, retrasos propagados e incidencias que afectan a varios servicios.",
        "input_schema": {
            "type": "object",
            "properties": {"severidad": {"type": "string", "enum": ["critica", "aviso"]}},
            "required": [],
        },
    },
    {
        "name": "incidencias_activas",
        "description": "Avisos e incidencias operativas publicados para las estaciones monitorizadas.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "consultar_tren",
        "description": "Estado de un tren concreto a partir de su número de tren.",
        "input_schema": {
            "type": "object",
            "properties": {"codigo": {"type": "string", "description": "Número del tren, por ejemplo 02142."}},
            "required": ["codigo"],
        },
    },
    {
        "name": "buscar_protocolo",
        "description": "Busca en la base de conocimiento de protocolos el procedimiento aplicable. Devuelve fragmentos con su fuente para citarla.",
        "input_schema": {
            "type": "object",
            "properties": {"consulta": {"type": "string", "description": "Qué procedimiento se busca."}},
            "required": ["consulta"],
        },
    },
]

ALLOWED_TOOLS = {spec["name"] for spec in TOOL_SPECS}


class ToolLimitError(RuntimeError):
    pass


class Tools:
    """Conjunto de herramientas ligado al estado actual de la red y al indice de protocolos."""

    def __init__(self, get_state: Callable[[], NetworkState], rag: ProtocolIndex, max_calls: int = 6):
        self._get_state = get_state
        self._rag = rag
        self._max_calls = max_calls
        self._calls = 0

    @property
    def rag(self) -> ProtocolIndex:
        return self._rag

    def reset(self) -> None:
        self._calls = 0

    def call(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        if name not in ALLOWED_TOOLS:
            return {"error": f"Herramienta no permitida: {name}"}
        if self._calls >= self._max_calls:
            raise ToolLimitError("Se alcanzó el máximo de llamadas a herramientas por consulta")
        self._calls += 1
        try:
            return getattr(self, f"_{name}")(**(args or {}))
        except TypeError as exc:
            return {"error": f"Argumentos no válidos para {name}: {exc}"}

    # ---------------------------------------------------------------- herramientas
    def _meta(self, state: NetworkState) -> dict[str, Any]:
        return {"fuente": FUENTE_DATOS, "origen_datos": state.meta.get("source"), "actualizado": state.meta.get("updated_at")}

    def _estado_red(self) -> dict[str, Any]:
        s = self._get_state()
        df = s.fleet
        if df.empty:
            return {"error": "Sin datos de la red en este momento", **self._meta(s)}
        by_prod = (
            df[df["late"]].groupby("product").size().sort_values(ascending=False).head(5).to_dict()
        )
        sev = pd.Series([a.severity for a in s.anomalies]).value_counts().to_dict() if s.anomalies else {}
        return {
            "trenes": int(len(df)),
            "con_retraso": int(df["late"].sum()),
            "porcentaje_con_retraso": round(100 * float(df["late"].mean()), 1),
            "retraso_medio_min": round(float(df["delay_min"].mean()), 1),
            "retraso_maximo_min": int(df["delay_min"].max()),
            "retrasados_por_servicio": {str(k): int(v) for k, v in by_prod.items()},
            "anomalias": {"critica": int(sev.get("critica", 0)), "aviso": int(sev.get("aviso", 0))},
            **self._meta(s),
        }

    def _trenes_con_retraso(self, min_retraso: int = 10, producto: str | None = None, limite: int = 10) -> dict[str, Any]:
        s = self._get_state()
        df = s.fleet
        if df.empty:
            return {"trenes": [], "error": "Sin datos de la red en este momento", **self._meta(s)}
        sel = df[df["delay_min"] >= int(min_retraso)]
        if producto:
            sel = sel[sel["product"].str.contains(str(producto), case=False, na=False)]
        sel = sel.sort_values("delay_min", ascending=False)
        limite = max(1, min(int(limite), 25))
        rows = [
            {"tren": r.train_code, "servicio": r.product, "origen": r.origin, "destino": r.destination,
             "proxima_parada": r.next_station, "retraso_min": int(r.delay_min)}
            for r in sel.head(limite).itertuples()
        ]
        return {"total_encontrados": int(len(sel)), "trenes": rows, **self._meta(s)}

    def _anomalias_activas(self, severidad: str | None = None) -> dict[str, Any]:
        s = self._get_state()
        items = [a for a in s.anomalies if not severidad or a.severity == severidad]
        return {
            "total": len(items),
            "anomalias": [a.to_dict() | {"trains": a.trains[:8]} for a in items[:8]],
            **self._meta(s),
        }

    def _incidencias_activas(self) -> dict[str, Any]:
        s = self._get_state()
        rows = s.alerts.to_dict(orient="records") if not s.alerts.empty else []
        return {"total": len(rows), "incidencias": rows[:10], **self._meta(s)}

    def _consultar_tren(self, codigo: str) -> dict[str, Any]:
        s = self._get_state()
        code = str(codigo).strip().zfill(5)
        sel = s.fleet[s.fleet["train_code"].str.zfill(5) == code] if not s.fleet.empty else s.fleet
        if sel.empty:
            return {"encontrado": False, "codigo": code, **self._meta(s)}
        r = sel.iloc[0]
        return {
            "encontrado": True, "tren": r["train_code"], "servicio": r["product"], "origen": r["origin"],
            "destino": r["destination"], "proxima_parada": r["next_station"], "retraso_min": int(r["delay_min"]),
            "posicion": {"lat": round(float(r["lat"]), 4), "lon": round(float(r["lon"]), 4)}, **self._meta(s),
        }

    def _buscar_protocolo(self, consulta: str) -> dict[str, Any]:
        chunks = self._rag.search(consulta, k=5)
        return {
            "fragmentos": [c.to_dict() for c in chunks],
            "encontrado": bool(chunks),
            "nota": "" if chunks else "No hay ningún protocolo en la base de conocimiento que responda a esto.",
        }
