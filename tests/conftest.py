import json
from pathlib import Path

import pandas as pd
import pytest

from ferrocontrol.agentes.tools import Tools
from ferrocontrol.almacen import Store
from ferrocontrol.anomalias import detect_all
from ferrocontrol.config import Settings, get_settings
from ferrocontrol.estado import NetworkState
from ferrocontrol.ingesta import clean_fleet
from ferrocontrol.monitorizacion import Metrics
from ferrocontrol.rag import ProtocolIndex

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def raw_fleet():
    return json.loads((ROOT / "data/sample/fleet_sample.json").read_text(encoding="utf-8"))


@pytest.fixture()
def fleet(raw_fleet):
    return clean_fleet(raw_fleet)


@pytest.fixture()
def alerts():
    return pd.DataFrame([{"station_code": "60000", "station_name": "Madrid Puerta de Atocha",
                          "text": "Incidencia en vía, circulación limitada"}])


@pytest.fixture()
def settings() -> Settings:
    return get_settings()


@pytest.fixture(scope="session")
def rag():
    return ProtocolIndex.from_directory(ROOT / "docs/protocolos")


@pytest.fixture()
def state(fleet, alerts):
    return NetworkState(fleet=fleet, alerts=alerts, anomalies=detect_all(fleet, alerts),
                        meta={"source": "sample", "updated_at": None})


@pytest.fixture()
def tools(state, rag):
    return Tools(lambda: state, rag, 6)


@pytest.fixture()
def metrics():
    return Metrics()


@pytest.fixture()
def store():
    return Store(":memory:")
