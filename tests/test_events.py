from datetime import date

import pytest

from cooling import events
from cooling.config import LAST_DAY

FIRST, LAST = date(2019, 6, 3), date(2019, 7, 14)


@pytest.fixture
def ready(con):
    events.prepare(con)
    return con


def find(con, kind, area="3楼1区", first=FIRST, last=LAST):
    return [e for e in events.find(con, kind, first, last) if e["area"] == area]


def test_biggest_unit_is_the_main_one(ready):
    got = {a: (u, float(off), float(comp)) for a, u, off, comp in
           ready.execute("SELECT area, unit, off_kw, comp_kw FROM main_unit").fetchall()}
    assert got == {"3楼1区": ("AC4", 0.5, 5.0), "4楼5区": ("AC1", 0.5, 2.5)}


def test_morning_start_found_every_weekday_and_timed(ready):
    got = find(ready, "早上")
    assert len(got) == 30                                        # 6 个星期，每个星期 5 天
    e = got[0]
    assert str(e["start_ts"]) == "2019-06-03 07:47:00"
    # 27 度降到 25 度，每分钟 0.1 度，要 20 分钟；降到 26 度要 10 分钟
    assert (e["minutes_25"], e["minutes_26"], e["temp_known"], e["dropped"]) == (20, 10, 27.0, None)


def test_lunch_restart_uses_reading_from_15_minutes_before(ready):
    e = find(ready, "午休")[0]
    assert str(e["start_ts"]) == "2019-06-03 13:00:00" and e["off_minutes"] == 75
    # 11:45 起从 20 度每分钟升 0.08 度；12:41 到 12:45 的中间值是 12:43，58 分钟，24.64 度
    assert e["temp_known"] == pytest.approx(24.64, abs=0.01)
    assert e["minutes_25"] == 10                                 # 重开时 26 度，每分钟降 0.1 度


def test_exam_days_are_locked(ready):
    with pytest.raises(PermissionError):
        events.find(ready, "午休", FIRST, LAST_DAY)
    events.find(ready, "早上", FIRST, LAST_DAY)                  # 早上的早就看过，不锁
    events.find(ready, "午休", FIRST, LAST_DAY, exam=True)


def test_short_stop_is_not_a_restart(con):
    con.execute("""UPDATE unit_minute SET kw = 20 WHERE area = '3楼1区' AND unit = 'AC4'
                   AND ts BETWEEN TIMESTAMP '2019-06-03 11:45' AND TIMESTAMP '2019-06-03 12:41'""")   # 只停 18 分钟
    events.prepare(con)
    assert len(find(con, "午休")) == 29


def test_gap_in_the_data_is_not_a_stop(con):
    con.execute("""DELETE FROM unit_minute WHERE area = '3楼1区'
                   AND ts BETWEEN TIMESTAMP '2019-06-04 07:30' AND TIMESTAMP '2019-06-04 07:46'""")
    events.prepare(con)
    assert len(find(con, "早上")) == 29                          # 前面断过数，不知道几点开的


def test_gap_in_the_night_means_we_do_not_know_how_long_it_was_off(con):
    con.execute("""DELETE FROM unit_minute WHERE area = '3楼1区'
                   AND ts BETWEEN TIMESTAMP '2019-06-04 05:00' AND TIMESTAMP '2019-06-04 06:00'""")
    events.prepare(con)
    assert len(find(con, "早上")) == 29                          # 断数以后只看得到关了 106 分钟


def test_short_pause_in_the_morning_is_not_a_second_start(con):
    con.execute("""UPDATE unit_minute SET kw = 0 WHERE area = '3楼1区' AND unit = 'AC4'
                   AND ts BETWEEN TIMESTAMP '2019-06-04 08:30' AND TIMESTAMP '2019-06-04 09:29'""")      # 停 1 小时
    events.prepare(con)
    assert len(find(con, "早上")) == 30


def test_never_cooled_is_999(con):
    con.execute("UPDATE area_minute SET temp = 27 WHERE area = '3楼1区' AND ts::DATE = DATE '2019-06-05'")
    events.prepare(con)
    e = [e for e in find(con, "早上") if e["start_ts"].date() == date(2019, 6, 5)][0]
    assert e["minutes_25"] == 999 and e["dropped"] is None


def drop_reason(**change):
    e = {"area": "3楼1区", "comp_after": 2, "temp_known": 26.0, "temp_start": 26.5, "readings": 61, **change}
    return events.why_dropped(e)


def test_reasons_for_dropping():
    assert drop_reason() is None
    assert drop_reason(comp_after=15) is None and drop_reason(comp_after=16) == "先吹风后制冷"
    assert drop_reason(comp_after=None) == "先吹风后制冷"
    assert drop_reason(readings=50) is None and drop_reason(readings=49) == "温度读数缺了"
    assert drop_reason(temp_start=None) == drop_reason(temp_known=None) == "温度读数缺了"
    assert drop_reason(area="5楼1区") == "温度计不可信"


def rows_for_pace(temps_needs):
    return [{"kind": "早上", "area": "3楼1区", "start_ts": f"2019-05-{i + 1:02d} 07:47:00", "off_minutes": 900,
             "comp_after": 2, "temp_known": t, "rh_known": 60, "lux_known": 50, "temp_start": t, "temp_15": t - 1,
             "minutes_25": n, "minutes_26": 0, "readings": 61, "dropped": None} for i, (t, n) in enumerate(temps_needs)]


def test_pace_by_hand_and_only_from_the_past(tmp_path):
    data = [(27, 16), (26, 8), (27, 20), (26, 10), (25.5, 6), (28, 999), (24, 0), (27, 40)]
    events.write_csv(tmp_path / "e.csv", rows_for_pace(data))
    got = events.read([tmp_path / "e.csv"])
    # 前 5 次：用了 16+8+20+10+6=60 分钟，降了 2+1+2+1+0.5=6.5 度，每度 9.231 分钟
    assert [e["pace"] for e in got] == [None] * 5 + [9.231] * 3  # 没降到的、本来就凉的都不算进去
    assert got[7]["longest"] == 60 and got[5]["longest"] == 20   # 没降到的按 60 分钟记
    data[7] = (27, 1)                                            # 改掉当天的结果，当天的 pace 不许变
    events.write_csv(tmp_path / "e.csv", rows_for_pace(data))
    assert events.read([tmp_path / "e.csv"])[7]["pace"] == 9.231


def test_pace_forgets_after_20_starts(tmp_path):
    events.write_csv(tmp_path / "e.csv", rows_for_pace([(26, 30)] * 5 + [(26, 10)] * 20 + [(26, 10)]))
    assert events.read([tmp_path / "e.csv"])[-1]["pace"] == 10.0


def test_dropped_rows_are_not_read(tmp_path):
    rows = rows_for_pace([(27, 16), (26, 8)])
    rows[0]["dropped"] = "先吹风后制冷"
    events.write_csv(tmp_path / "e.csv", rows)
    assert len(events.read([tmp_path / "e.csv"])) == 1


def test_target_26_uses_the_other_column(tmp_path):
    rows = rows_for_pace([(27, 16)])
    rows[0]["minutes_26"] = 7
    events.write_csv(tmp_path / "e.csv", rows)
    assert events.read([tmp_path / "e.csv"], 26)[0]["need"] == 7
