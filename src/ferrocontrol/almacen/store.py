"""Almacen local en SQLite: ultimo estado de la red e historico reciente.

Sirve para tres cosas: (1) seguir funcionando si la API cae, (2) calcular la linea base
de retrasos por tipo de tren y (3) dibujar la evolucion en el panel.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd


class Store:
    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._memory = sqlite3.connect(":memory:", check_same_thread=False) if self.path == ":memory:" else None
        self._init()

    def _conn(self) -> sqlite3.Connection:
        return self._memory or sqlite3.connect(self.path)

    def _init(self) -> None:
        conn = self._conn()
        try:
            with conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS snapshots(
                        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, source TEXT NOT NULL,
                        trains INTEGER, late INTEGER, avg_delay REAL, max_delay INTEGER);
                    CREATE TABLE IF NOT EXISTS alerts(
                        snapshot_id INTEGER, station_code TEXT, station_name TEXT, text TEXT);
                    CREATE INDEX IF NOT EXISTS idx_alerts_snap ON alerts(snapshot_id);
                    """
                )
        finally:
            if self._memory is None:
                conn.close()

    def save_snapshot(self, fleet: pd.DataFrame, alerts: pd.DataFrame, source: str) -> int:
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        trains = len(fleet)
        late = int(fleet["late"].sum()) if trains else 0
        avg = float(fleet["delay_min"].mean()) if trains else 0.0
        mx = int(fleet["delay_min"].max()) if trains else 0
        conn = self._conn()
        try:
            with conn:
                cur = conn.execute(
                    "INSERT INTO snapshots(ts, source, trains, late, avg_delay, max_delay) VALUES (?,?,?,?,?,?)",
                    (ts, source, trains, late, avg, mx),
                )
                sid = int(cur.lastrowid)
                if trains:
                    obs = fleet.copy()
                    obs["observed_at"] = obs["observed_at"].astype("string")
                    obs.insert(0, "snapshot_id", sid)
                    obs.to_sql("observations", conn, if_exists="append", index=False)
                if len(alerts):
                    conn.executemany(
                        "INSERT INTO alerts VALUES (?,?,?,?)",
                        [(sid, r.station_code, r.station_name, r.text) for r in alerts.itertuples()],
                    )
        finally:
            if self._memory is None:
                conn.close()
        return sid

    def load_latest(self) -> tuple[pd.DataFrame, pd.DataFrame, dict] | None:
        conn = self._conn()
        try:
            snap = conn.execute(
                "SELECT id, ts, source, trains, late, avg_delay, max_delay FROM snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if not snap:
                return None
            fleet = pd.read_sql_query("SELECT * FROM observations WHERE snapshot_id = ?", conn, params=(snap[0],))
            alerts = pd.read_sql_query(
                "SELECT station_code, station_name, text FROM alerts WHERE snapshot_id = ?", conn, params=(snap[0],)
            )
        except (sqlite3.OperationalError, pd.errors.DatabaseError):
            return None
        finally:
            if self._memory is None:
                conn.close()
        fleet = fleet.drop(columns=["snapshot_id"])
        fleet["observed_at"] = pd.to_datetime(fleet["observed_at"], utc=True, errors="coerce")
        fleet["late"] = fleet["late"].astype(bool)
        return fleet, alerts, {"snapshot_id": snap[0], "ts": snap[1], "source": snap[2]}

    def baseline_by_product(self) -> dict[str, tuple[float, float]]:
        """Media y desviacion tipica del retraso por producto sobre el historico guardado."""
        conn = self._conn()
        try:
            df = pd.read_sql_query("SELECT product, delay_min FROM observations", conn)
        except (sqlite3.OperationalError, pd.errors.DatabaseError):
            return {}
        finally:
            if self._memory is None:
                conn.close()
        out: dict[str, tuple[float, float]] = {}
        for product, g in df.groupby("product"):
            if len(g) >= 30:
                out[str(product)] = (float(g["delay_min"].mean()), float(g["delay_min"].std() or 0.0))
        return out

    def history(self, limit: int = 200) -> pd.DataFrame:
        conn = self._conn()
        try:
            return pd.read_sql_query(
                "SELECT ts, source, trains, late, avg_delay, max_delay FROM snapshots ORDER BY id DESC LIMIT ?",
                conn, params=(limit,),
            ).iloc[::-1].reset_index(drop=True)
        finally:
            if self._memory is None:
                conn.close()

    def purge(self, keep_days: int) -> int:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).isoformat(timespec="seconds")
        conn = self._conn()
        try:
            with conn:
                ids = [r[0] for r in conn.execute("SELECT id FROM snapshots WHERE ts < ?", (cutoff,))]
                for sid in ids:
                    conn.execute("DELETE FROM alerts WHERE snapshot_id = ?", (sid,))
                    try:
                        conn.execute("DELETE FROM observations WHERE snapshot_id = ?", (sid,))
                    except sqlite3.OperationalError:
                        pass
                    conn.execute("DELETE FROM snapshots WHERE id = ?", (sid,))
            return len(ids)
        finally:
            if self._memory is None:
                conn.close()
