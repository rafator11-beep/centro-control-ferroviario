import pytest
from fastapi.testclient import TestClient

from ferrocontrol.api import create_app
from ferrocontrol.api.servicio import ControlService


@pytest.fixture()
def client(settings, store, rag, metrics):
    svc = ControlService(settings, None, store, rag, metrics)
    with TestClient(create_app(svc, background=False)) as c:
        yield c


def test_health(client):
    j = client.get("/health").json()
    assert j["status"] == "ok" and j["trains"] > 0 and j["data_source"] == "sample"


def test_endpoints(client):
    assert client.get("/api/resumen").status_code == 200
    assert isinstance(client.get("/api/anomalias").json(), list)
    assert isinstance(client.get("/api/incidencias").json(), list)
    t = client.get("/api/trenes", params={"min_retraso": 10}).json()
    assert all(x["delay_min"] >= 10 for x in t)


def test_consulta(client):
    r = client.post("/api/consulta", json={"pregunta": "¿cuántos trenes hay con retraso?"})
    assert r.status_code == 200 and r.json()["answer"]


def test_consulta_validation(client):
    assert client.post("/api/consulta", json={"pregunta": ""}).status_code == 422


def test_metrics_endpoint(client):
    client.get("/health")
    body = client.get("/metrics").text
    assert "ferro_http_requests_total" in body and "ferro_trains" in body


def test_refresh_falls_back_without_client(settings, store, rag, metrics):
    svc = ControlService(settings, None, store, rag, metrics)
    assert svc.refresh() == "sample"
