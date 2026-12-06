"""Estado de la red en un instante, compartido entre API, agentes y panel."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from .anomalias import Anomaly


@dataclass
class NetworkState:
    fleet: pd.DataFrame = field(default_factory=pd.DataFrame)
    alerts: pd.DataFrame = field(default_factory=pd.DataFrame)
    anomalies: list[Anomaly] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)  # source, updated_at, error...
