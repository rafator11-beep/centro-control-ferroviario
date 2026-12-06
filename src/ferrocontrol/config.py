"""Configuracion centralizada.

Todo lo configurable sale de variables de entorno (ver `.env.example`).
Los secretos (por ejemplo ANTHROPIC_API_KEY) nunca se escriben en el codigo.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Estaciones cuyas incidencias se consultan en cada refresco (codigos de RadarDeTrenes).
DEFAULT_ALERT_STATIONS = (
    "60000",  # Madrid Puerta de Atocha
    "17000",  # Madrid Chamartin
    "10000",  # Madrid Principe Pio
    "71801",  # Barcelona Sants
    "3216",  # Valencia Joaquin Sorolla
    "51003",  # Sevilla Santa Justa
    "54413",  # Malaga Maria Zambrano
    "4040",  # Zaragoza Delicias
    "31400",  # Santiago de Compostela
)

STATION_NAMES = {
    "60000": "Madrid Puerta de Atocha", "17000": "Madrid Chamartín", "10000": "Madrid Príncipe Pío",
    "71801": "Barcelona Sants", "3216": "Valencia Joaquín Sorolla", "51003": "Sevilla Santa Justa",
    "54413": "Málaga María Zambrano", "4040": "Zaragoza Delicias", "31400": "Santiago de Compostela",
}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    api_base: str
    user_agent: str
    fleet_type: str
    http_timeout: float
    http_retries: int
    db_path: Path
    sample_path: Path
    docs_path: Path
    refresh_seconds: int
    alert_stations: tuple[str, ...]
    delay_warning: int
    delay_critical: int
    llm_model: str
    anthropic_api_key: str | None
    max_question_chars: int
    max_tool_calls: int
    history_days: int

    @property
    def llm_enabled(self) -> bool:
        return bool(self.anthropic_api_key)


def get_settings() -> Settings:
    return Settings(
        api_base=os.environ.get("FERRO_API_BASE", "https://radardetrenes.com/api/v1").rstrip("/"),
        user_agent=os.environ.get(
            "FERRO_USER_AGENT", "UCJC-Master-IA-CentroControl/1.0 (practica academica)"
        ),
        fleet_type=os.environ.get("FERRO_FLEET_TYPE", "all"),
        http_timeout=float(os.environ.get("FERRO_HTTP_TIMEOUT", 15)),
        http_retries=_env_int("FERRO_HTTP_RETRIES", 3),
        db_path=Path(os.environ.get("FERRO_DB_PATH", ROOT / "data" / "ferro.sqlite")),
        sample_path=Path(
            os.environ.get("FERRO_SAMPLE_PATH", ROOT / "data" / "sample" / "fleet_sample.json")
        ),
        docs_path=Path(os.environ.get("FERRO_DOCS_PATH", ROOT / "docs" / "protocolos")),
        refresh_seconds=_env_int("FERRO_REFRESH_SECONDS", 60),
        alert_stations=tuple(
            s.strip()
            for s in os.environ.get("FERRO_ALERT_STATIONS", ",".join(DEFAULT_ALERT_STATIONS)).split(",")
            if s.strip()
        ),
        delay_warning=_env_int("FERRO_DELAY_WARNING", 10),
        delay_critical=_env_int("FERRO_DELAY_CRITICAL", 30),
        llm_model=os.environ.get("FERRO_LLM_MODEL", "claude-sonnet-5-5"),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY") or None,
        max_question_chars=_env_int("FERRO_MAX_QUESTION_CHARS", 500),
        max_tool_calls=_env_int("FERRO_MAX_TOOL_CALLS", 6),
        history_days=_env_int("FERRO_HISTORY_DAYS", 3),
    )
