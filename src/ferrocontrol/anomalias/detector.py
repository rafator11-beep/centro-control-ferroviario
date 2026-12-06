"""Deteccion de situaciones anomalas en la red.

Cuatro reglas, de lo individual a lo colectivo (la 0 es de calidad del dato):
0. dato_sospechoso: la fuente informa de un retraso imposible (mas de 6 h). Se avisa y no se
   cuenta como retraso real.
1. retraso_individual: un tren supera los umbrales de aviso/critico, o se aleja mucho de lo
   habitual para su tipo de servicio (linea base del historico).
2. retraso_propagado: varias circulaciones retrasadas comparten la misma proxima estacion o
   el mismo destino, lo que apunta a una causa comun y no a retrasos sueltos.
3. incidencia_multiservicio: una incidencia en una estacion afecta a varios servicios que
   la tienen como origen, destino o proxima parada.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import pandas as pd

from ferrocontrol.ingesta.limpieza import MAX_PLAUSIBLE_DELAY

AVISO = "aviso"
CRITICA = "critica"


@dataclass
class Anomaly:
    kind: str
    severity: str
    title: str
    detail: str
    trains: list[str] = field(default_factory=list)
    station: str | None = None
    delay_min: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _label(row: pd.Series) -> str:
    return f"{row['product']} {row['train_code']} ({row['origin']} → {row['destination']})"


def _individual(df, warning, critical, baseline) -> list[Anomaly]:
    out: list[Anomaly] = []
    for _, r in df[df["delay_min"] >= warning].sort_values("delay_min", ascending=False).iterrows():
        sev = CRITICA if r["delay_min"] >= critical else AVISO
        extra = ""
        mean_std = baseline.get(str(r["product"]))
        if mean_std and mean_std[1] > 0:
            z = (r["delay_min"] - mean_std[0]) / mean_std[1]
            if z >= 3:
                extra = f" Es muy superior a lo habitual en {r['product']} (media {mean_std[0]:.1f} min)."
        out.append(Anomaly(
            kind="retraso_individual", severity=sev,
            title=f"Retraso de {r['delay_min']} min en {r['product']} {r['train_code']}",
            detail=f"{_label(r)}, próxima parada {r['next_station'] or 'desconocida'}.{extra}",
            trains=[str(r["train_code"])], station=r["next_station"], delay_min=int(r["delay_min"]),
        ))
    return out


def _suspicious(df) -> list[Anomaly]:
    if "delay_raw" not in df.columns:
        return []
    out: list[Anomaly] = []
    for _, r in df[df["delay_raw"] > MAX_PLAUSIBLE_DELAY].iterrows():
        out.append(Anomaly(
            kind="dato_sospechoso", severity=AVISO,
            title=f"Dato sospechoso en {r['product']} {r['train_code']}: retraso de {int(r['delay_raw'])} min",
            detail=(f"{_label(r)}. La fuente informa de un retraso imposible (más de {MAX_PLAUSIBLE_DELAY} min); "
                    "se ignora como retraso real y se debe comprobar la fuente."),
            trains=[str(r["train_code"])], station=r["next_station"], delay_min=None,
        ))
    return out


def _propagated(df, warning, critical, min_trains=3) -> list[Anomaly]:
    out: list[Anomaly] = []
    late = df[df["delay_min"] >= warning]
    for column, what in (("next_station", "próxima parada"), ("destination", "destino")):
        grouped = late.dropna(subset=[column]).groupby(column)
        for key, g in grouped:
            if len(g) < min_trains or not str(key).strip():
                continue
            mean = float(g["delay_min"].mean())
            sev = CRITICA if (len(g) >= 5 or mean >= critical) else AVISO
            out.append(Anomaly(
                kind="retraso_propagado", severity=sev,
                title=f"{len(g)} trenes con retraso comparten {what}: {key}",
                detail=(f"Retraso medio {mean:.0f} min, máximo {int(g['delay_min'].max())} min. "
                        "Puede haber una causa común (infraestructura o saturación)."),
                trains=[str(t) for t in g["train_code"]], station=str(key), delay_min=int(g["delay_min"].max()),
            ))
    return out


def _alert_impact(df, alerts, warning) -> list[Anomaly]:
    out: list[Anomaly] = []
    if alerts is None or alerts.empty or df.empty:
        return out
    for code, g in alerts.groupby("station_code"):
        mask = (df["next_station_code"] == str(code)) | (df["origin_code"] == str(code)) | (df["destination_code"] == str(code))
        affected = df[mask]
        if len(affected) < 2:
            continue
        delayed = int((affected["delay_min"] >= warning).sum())
        name = g["station_name"].iloc[0] or str(code)
        out.append(Anomaly(
            kind="incidencia_multiservicio", severity=CRITICA if delayed >= 2 else AVISO,
            title=f"Incidencia en {name} con {len(affected)} servicios afectados",
            detail=f"{g['text'].iloc[0][:200]} Servicios con retraso: {delayed}.",
            trains=[str(t) for t in affected["train_code"]][:20], station=name,
        ))
    return out


def detect_all(df: pd.DataFrame, alerts: pd.DataFrame | None = None, *, warning: int = 10,
               critical: int = 30, baseline: dict | None = None) -> list[Anomaly]:
    if df is None or df.empty:
        return []
    found = _suspicious(df)
    found += _individual(df, warning, critical, baseline or {})
    found += _propagated(df, warning, critical)
    found += _alert_impact(df, alerts, warning)
    order = {CRITICA: 0, AVISO: 1}
    return sorted(found, key=lambda a: (order[a.severity], -(a.delay_min or 0)))
