"""Cliente HTTP de la API publica de RadarDeTrenes.

Datos de Renfe y ADIF servidos por RadarDeTrenes (https://radardetrenes.com).
Son datos orientativos: no sirven para confirmar cancelaciones ni comprar billetes.
Respetamos sus condiciones: User-Agent descriptivo, cache por ETag y reintentos con espera.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from ..config import Settings

log = logging.getLogger(__name__)


class DataSourceError(RuntimeError):
    """La fuente de datos no responde o devuelve algo inutilizable."""


class RadarDeTrenesClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None):
        self._s = settings
        self._http = http or httpx.Client(
            base_url=settings.api_base,
            timeout=settings.http_timeout,
            headers={"User-Agent": settings.user_agent, "Accept": "application/json"},
        )
        # ETag y ultima respuesta por URL: si el servidor contesta 304 reutilizamos el cuerpo.
        self._etags: dict[str, str] = {}
        self._bodies: dict[str, Any] = {}

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        key = f"{path}?{sorted((params or {}).items())}"
        headers = {"If-None-Match": self._etags[key]} if key in self._etags else {}
        last_error: Exception | None = None
        for attempt in range(1, self._s.http_retries + 1):
            try:
                resp = self._http.get(path, params=params, headers=headers)
                if resp.status_code == 304 and key in self._bodies:
                    return self._bodies[key]
                if resp.status_code == 429:
                    wait = float(resp.headers.get("Retry-After", 2 * attempt))
                    log.warning("Limite de uso alcanzado (429); espero %.1f s", wait)
                    time.sleep(min(wait, 10))
                    continue
                resp.raise_for_status()
                body = resp.json()
                if "etag" in resp.headers:
                    self._etags[key] = resp.headers["etag"]
                    self._bodies[key] = body
                return body
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                log.warning("Intento %d/%d fallido en %s: %s", attempt, self._s.http_retries, path, exc)
                time.sleep(min(2**attempt * 0.5, 5))
        raise DataSourceError(f"No se pudo leer {path}: {last_error}")

    def fleet(self) -> dict[str, Any]:
        """Snapshot de trenes en circulacion con posicion y retraso."""
        return self._get("/fleet", {"type": self._s.fleet_type})

    def station_alerts(self, code: str) -> dict[str, Any]:
        return self._get(f"/stations/{code}/alerts")

    def station_stats(self, code: str, window: str = "24h") -> dict[str, Any]:
        return self._get(f"/stats/station/{code}", {"window": window})

    def close(self) -> None:
        self._http.close()
