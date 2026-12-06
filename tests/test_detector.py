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
