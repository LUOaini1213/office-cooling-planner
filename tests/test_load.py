import pytest

from cooling import db
from cooling.load import area_name, load_file, read_header

HEAD = "Date,z1_AC1(kW),z1_AC2(kW),z1_Light(kW),z1_Plug(kW),z1_S1(degC),z1_S1(RH%),z1_S1(lux),z3_Light(kW),z3_Plug(kW)\n"


def make(tmp_path, body, head=HEAD, name="2019Floor6.csv"):
    path = tmp_path / name
    path.write_text(head + body, encoding="utf-8")
    return path


def test_two_long_tables_and_missing_values(tmp_path):
    path = make(tmp_path, "2019-01-01 00:00:00,1.5,2.25,0.1,0.2,25.1,60,30,0.3,0.4\n"
                          "2019-01-01 00:01:00,,2.0,0.1,0.2,,60,30,0.3,0.4\n"
                          "2019-01-01 00:02:00,,,0.1,0.2,25.3,60,30,0.3,0.4\n")
    con = db.connect()
    assert load_file(con, path, 6)
    got = con.execute("SELECT area, ac_kw::DOUBLE, temp::DOUBLE FROM area_minute ORDER BY ts").fetchall()
    # 一台有数就相加；两台都没数是没数，不是 0
    assert got == [("6楼1区", 3.75, 25.1), ("6楼1区", 2.0, None), ("6楼1区", None, 25.3)]
    assert con.execute("SELECT unit, count(*) FROM unit_minute GROUP BY unit ORDER BY unit").fetchall() == \
        [("AC1", 1), ("AC2", 2)]


def test_broken_last_row_is_dropped_and_counted(tmp_path):
    path = make(tmp_path, "2019-10-22 13:26:00,1,1,0,0,25,60,30,0,0\n2")
    con = db.connect()
    load_file(con, path, 6)
    kept, dropped, last = con.execute("SELECT rows_kept, rows_dropped, last_ts FROM load_log").fetchone()
    assert (kept, dropped, str(last)) == (1, 1, "2019-10-22 13:26:00")
    assert con.execute("SELECT count(*) FROM area_minute").fetchone() == (1,)


def test_loading_twice_changes_nothing(tmp_path):
    path = make(tmp_path, "2019-01-01 00:00:00,1,1,0,0,25,60,30,0,0\n")
    con = db.connect()
    assert load_file(con, path, 6) and not load_file(con, path, 6)
    assert con.execute("SELECT count(*) FROM area_minute").fetchone() == (1,)


def test_zones_without_cooling_are_left_out(tmp_path):
    assert list(read_header(make(tmp_path, ""))) == [1]
    assert area_name(6, 1) == "6楼1区"


def test_unknown_column_stops_the_load(tmp_path):
    with pytest.raises(ValueError):
        read_header(make(tmp_path, "", head="Date,z1_AC1(kW),z1_Heater(kW)\n"))
