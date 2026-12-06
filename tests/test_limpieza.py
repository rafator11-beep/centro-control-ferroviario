from ferrocontrol.ingesta import clean_fleet
from ferrocontrol.ingesta.limpieza import FLEET_COLUMNS


def test_columns_and_no_duplicates(fleet):
    assert list(fleet.columns) == FLEET_COLUMNS
    assert fleet["id"].is_unique
    assert len(fleet) > 0


def test_delay_never_negative(fleet):
    assert (fleet["delay_min"] >= 0).all()


def test_invalid_rows_dropped():
    raw = [
        {"id": "1", "trainCode": "A", "type": "ld", "latitude": 40.4, "longitude": -3.7, "delayMinutes": 7},
        {"id": "2", "trainCode": "B", "type": "ld", "latitude": None, "longitude": -3.7},
        {"id": "3", "trainCode": "C", "type": "ld", "latitude": 0, "longitude": 0},
        {"id": "1", "trainCode": "A", "type": "ld", "latitude": 40.4, "longitude": -3.7, "delayMinutes": 9},
    ]
    df = clean_fleet(raw)
    assert list(df["id"]) == ["1"]


def test_negative_delay_clipped():
    df = clean_fleet([{"id": "1", "trainCode": "A", "type": "ld", "latitude": 40.4, "longitude": -3.7,
                       "delayMinutes": -1}])
    assert df.loc[0, "delay_min"] == 0


def test_punctuality_threshold():
    raw = [
        {"id": "1", "trainCode": "A", "type": "commuter", "latitude": 40.4, "longitude": -3.7, "delayMinutes": 4},
        {"id": "2", "trainCode": "B", "type": "ld", "latitude": 40.5, "longitude": -3.7, "delayMinutes": 4},
    ]
    df = clean_fleet(raw).set_index("id")
    assert bool(df.loc["1", "late"]) and not bool(df.loc["2", "late"])


def test_empty_input():
    assert clean_fleet([]).empty


def test_retraso_imposible_se_ignora_y_se_conserva():
    from ferrocontrol.ingesta.limpieza import clean_fleet
    raw = {"trains": [{"id": "x1", "trainCode": "7134", "type": "commuter", "latitude": 40.4, "longitude": -3.7,
                       "timestamp": "2026-12-06T10:00:00Z", "delayMinutes": 75000, "productName": "Cercanías"}]}
    df = clean_fleet(raw)
    assert df.loc[0, "delay_min"] == 0 and bool(df.loc[0, "late"]) is False
    assert df.loc[0, "delay_raw"] == 75000
