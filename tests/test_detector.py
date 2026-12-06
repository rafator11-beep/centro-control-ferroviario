from ferrocontrol.anomalias import detect_all


def test_detects_on_sample(fleet, alerts):
    an = detect_all(fleet, alerts)
    assert an
    assert {a.severity for a in an} <= {"aviso", "critica"}


def test_thresholds_respected(fleet):
    an = detect_all(fleet, None, warning=10, critical=30)
    for a in an:
        if a.kind == "retraso_individual":
            assert a.delay_min >= 10


def test_no_anomalies_when_on_time(fleet):
    f = fleet.copy()
    f["delay_min"] = 0
    f["late"] = False
    assert detect_all(f, None) == []


def test_to_dict(fleet, alerts):
    d = detect_all(fleet, alerts)[0].to_dict()
    assert {"kind", "severity", "title", "detail"} <= set(d)


def test_dato_sospechoso_no_es_retraso_real():
    from ferrocontrol.anomalias.detector import detect_all
    from ferrocontrol.ingesta.limpieza import clean_fleet
    raw = {"trains": [{"id": "x1", "trainCode": "7134", "type": "commuter", "latitude": 40.4, "longitude": -3.7,
                       "timestamp": "2026-12-06T10:00:00Z", "delayMinutes": 75000, "productName": "Cercanías"}]}
    kinds = [a.kind for a in detect_all(clean_fleet(raw))]
    assert kinds == ["dato_sospechoso"]
