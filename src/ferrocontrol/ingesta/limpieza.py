"""Limpieza y normalizacion de los datos antes de que los consuma la aplicacion.

Decisiones (se justifican en el documento de la entrega):
- Se descartan registros sin identificador o sin posicion valida, y los que caen fuera de
  una caja que contiene Espana peninsular, Baleares y Canarias.
- Un tren aparece una sola vez: nos quedamos con su observacion mas reciente.
- La API usa -1 como retraso en algunos trenes (sin retraso medible o adelantado):
  el retraso util se recorta a 0 y se conserva el valor original en `delay_raw`.
- Medida defensiva: un retraso mayor de MAX_PLAUSIBLE_DELAY minutos (6 h) se considera un dato
  erroneo de la fuente (no se ha observado en los datos de prueba, pero una API externa puede
  enviarlo): no se usa como retraso real, se pone a 0 y se conserva en `delay_raw` para que el
  detector lo señale como dato sospechoso.
- Umbral de puntualidad: 3 min en Cercanias y 5 min en el resto (criterio de la fuente).
"""

from __future__ import annotations

import json
from typing import Any

import pandas as pd

FLEET_RENAME = {
    "id": "id",
    "trainCode": "train_code",
    "type": "type",
    "latitude": "lat",
    "longitude": "lon",
    "timestamp": "observed_at",
    "originName": "origin",
    "destinationName": "destination",
    "originCode": "origin_code",
    "destinationCode": "destination_code",
    "nextStationName": "next_station",
    "nextStationCode": "next_station_code",
    "productName": "product",
    "productCategory": "category",
    "delayMinutes": "delay_raw",
}

FLEET_COLUMNS = [
    "id", "train_code", "type", "product", "category", "lat", "lon", "observed_at",
    "origin", "destination", "origin_code", "destination_code",
    "next_station", "next_station_code", "delay_raw", "delay_min", "late",
]

# Caja geografica generosa: Canarias (lat ~27.5) hasta el norte peninsular (lat ~43.9).
LAT_RANGE = (27.0, 44.5)
LON_RANGE = (-19.0, 5.5)

# Retraso maximo creible en minutos; por encima se trata como dato erroneo.
MAX_PLAUSIBLE_DELAY = 360


def punctuality_threshold(train_type: str) -> int:
    """Minutos a partir de los cuales un tren se considera con retraso."""
    return 3 if train_type == "commuter" else 5


def clean_fleet(raw: dict[str, Any]) -> pd.DataFrame:
    trains = (raw if isinstance(raw, list) else (raw or {}).get("trains")) or []
    df = pd.DataFrame(trains)
    if df.empty:
        return pd.DataFrame(columns=FLEET_COLUMNS)

    for col in FLEET_RENAME:
        if col not in df.columns:
            df[col] = pd.NA
    df = df[list(FLEET_RENAME)].rename(columns=FLEET_RENAME)

    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    df["delay_raw"] = pd.to_numeric(df["delay_raw"], errors="coerce")
    df["observed_at"] = pd.to_datetime(df["observed_at"], utc=True, errors="coerce")

    df = df.dropna(subset=["id", "lat", "lon"])
    df = df[df["lat"].between(*LAT_RANGE) & df["lon"].between(*LON_RANGE)]

    for col in ("train_code", "type", "product", "category", "origin", "destination",
                "next_station", "origin_code", "destination_code", "next_station_code"):
        df[col] = df[col].astype("string").str.strip()
    df["product"] = df["product"].fillna("Desconocido")
    df["type"] = df["type"].fillna("desconocido")

    df = df.sort_values("observed_at").drop_duplicates(subset="id", keep="last")

    valid = df["delay_raw"].fillna(0).where(df["delay_raw"].fillna(0) <= MAX_PLAUSIBLE_DELAY, 0)
    df["delay_min"] = valid.clip(lower=0).astype(int)
    df["late"] = df["delay_min"] > df["type"].map(punctuality_threshold)
    return df[FLEET_COLUMNS].reset_index(drop=True)


_TEXT_KEYS = ("message", "text", "description", "title", "observation", "comment", "detail")


def clean_alerts(raw: dict[str, Any], station_code: str, station_name: str = "") -> pd.DataFrame:
    """Normaliza los avisos de una estacion. El formato de origen no es estable, asi que el
    texto se busca en varias claves posibles y, si no hay ninguna, se guarda el JSON."""
    items = raw.get("alerts") or raw.get("observations") or []
    rows = []
    for item in items:
        if isinstance(item, dict):
            text = next((str(item[k]).strip() for k in _TEXT_KEYS if item.get(k)), "")
            text = text or json.dumps(item, ensure_ascii=False)
        else:
            text = str(item).strip()
        if text:
            rows.append({"station_code": str(station_code), "station_name": station_name, "text": text})
    return pd.DataFrame(rows, columns=["station_code", "station_name", "text"])
