from datetime import date

import pytest

from cooling import events
from cooling.db import rows
from measure import cold_list, compare_lists

FIRST, LAST = date(2019, 6, 3), date(2019, 7, 14)


@pytest.fixture
def ready(con):
    events.prepare(con)
    con.execute(f"CREATE TABLE area_day AS {events.sql_text('07_area_day')}", {"first_day": FIRST, "last_day": LAST})
    return con


def test_area_day_counts_core_hours_only(ready):
    got = {r["area"]: r for r in rows_of(ready) if r["day"] == date(2019, 6, 3)}
    a, b = got["3楼1区"], got["4楼5区"]
    # 9:00 到 11:29 是 150 分钟，13:30 到 16:29 是 180 分钟
    assert a["on_minutes"] == b["on_minutes"] == 330
    assert a["paused_minutes"] == 0 and b["paused_minutes"] == 45 + 45      # 每小时头 15 分钟停着
    assert b["below_24"] == 330 and b["below_22"] == 0 and b["median_temp"] == 23.0


def rows_of(con):
    cur = con.execute("SELECT * FROM area_day")
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def test_two_signs_give_three_answers(ready):
    got = {r["area"]: r["advice"] for r in cold_list(ready, FIRST, LAST)}
    assert got == {"3楼1区": "建议调高", "4楼5区": "先去看一眼"}


def fill(con, area, cold, paused, days=30, readings=330):
    con.execute(f"""INSERT INTO area_day SELECT '{area}', DATE '2019-06-01' + (i::INTEGER), 330, {paused}, {readings},
                    {cold}, 0, 23 FROM range({days}) r(i)""")


def test_thresholds_of_the_cold_list(ready):
    ready.execute("DELETE FROM area_day")
    fill(ready, "刚好冷", 264, 16)                  # 八成的时间冷，停 4.8%
    fill(ready, "差一点冷", 263, 16)
    fill(ready, "停得多", 330, 17)                  # 停 5.2%
    fill(ready, "都没有", 0, 100)
    fill(ready, "天数少", 330, 0, days=19)
    fill(ready, "5楼1区", 330, 0)
    got = {r["area"]: r["advice"] for r in cold_list(ready, date(2019, 6, 1), date(2019, 7, 1))}
    assert got == {"刚好冷": "建议调高", "差一点冷": "先去看一眼", "停得多": "先去看一眼", "都没有": "不动",
                   "天数少": "读数太少，不判", "5楼1区": "温度计不可信，不判"}


def test_share_of_days_decides(ready):
    ready.execute("DELETE FROM area_day")
    fill(ready, "三天两天", 330, "CASE WHEN i % 3 < 2 THEN 0 ELSE 100 END")
    fill(ready, "差一天", 330, "CASE WHEN i % 3 < 2 AND i > 0 THEN 0 ELSE 100 END")
    got = {r["area"]: r["advice"] for r in cold_list(ready, date(2019, 6, 1), date(2019, 7, 1))}
    assert got == {"三天两天": "建议调高", "差一天": "先去看一眼"}


def lists(*tops, all_=("a", "b", "c", "d", "e", "f")):
    return [{"area": x, "advice": "建议调高" if x in tops else "先去看一眼"} for x in all_]


def test_comparing_two_lists():
    r = compare_lists(lists("a", "b", "c", "d", "e"), lists("a", "b", "c", "d", "f"))
    assert (r["stayed"], r["stayed_share"], r["left"], r["joined"], r["pass"]) == (4, 0.8, ["e"], ["f"], True)
    assert r["by_luck"] == pytest.approx(5 / 6, abs=1e-4)
    assert not compare_lists(lists("a", "b", "c", "d", "e"), lists("a", "b", "c"))["pass"]
    # 后来没法判的区，两边都不算
    after = lists("a", "b") + []
    after[2]["advice"] = "读数太少，不判"
    assert compare_lists(lists("a", "b", "c"), after)["stayed_share"] == 1.0


def test_night_units(con):
    con.execute("""UPDATE unit_minute SET kw = 6 WHERE area = '3楼1区' AND unit = 'AC1'
                   AND ts >= TIMESTAMP '2019-07-08 23:30' AND ts < TIMESTAMP '2019-07-09 00:30'""")     # 跨半夜 60 分钟
    con.execute("""UPDATE unit_minute SET kw = 6 WHERE area = '3楼1区' AND unit = 'AC1'
                   AND ts::DATE IN (DATE '2019-07-10', DATE '2019-07-12') AND ts::TIME < TIME '01:00'""")
    con.execute("""UPDATE unit_minute SET kw = 6 WHERE area = '4楼5区'
                   AND ts::DATE IN (DATE '2019-07-09', DATE '2019-07-10') AND ts::TIME < TIME '04:00'""")   # 只有 2 晚
    got = rows(con, "09_night_units", last_night=date(2019, 7, 12))
    assert [(r["area"], r["unit"], r["nights_on"], r["nights_seen"], r["usual_hours"], r["kwh_per_night"]) for r in got] \
        == [("3楼1区", "AC1", 3, 28, 1.0, 6.0)]
    assert got[0]["advice"] == "先问再关"


def test_electricity_by_reading(con):
    r = rows(con, "10_kwh_by_reading", first_day=date(2019, 6, 3), last_day=date(2019, 6, 3))[0]
    a = con.execute("""SELECT sum(ac_kw) FILTER (temp < 24) / sum(ac_kw), sum(ac_kw) FILTER (temp < 22) / sum(ac_kw)
                       FROM area_minute WHERE ts::DATE = DATE '2019-06-03'""").fetchone()
    assert r["areas"] == 2 and r["share_below_24"] == pytest.approx(float(a[0]), abs=1e-3)
    con.execute("UPDATE area_minute SET area = '5楼1区' WHERE area = '3楼1区'")
    assert rows(con, "10_kwh_by_reading", first_day=date(2019, 6, 3), last_day=date(2019, 6, 3))[0]["share_below_22"] is None


def test_before_opening_and_lunch_rise(ready):
    got = {r["area"]: r for r in rows(ready, "11_before_opening", first_day=FIRST, last_day=LAST)}
    assert got["3楼1区"]["usual"] == 27.0 and got["3楼1区"]["mornings"] == 30
    r = rows(ready, "12_after_lunch_stop", first_day=FIRST)[0]
    # 3楼1区停机 30 分钟后 20 + 0.08 × 30 = 22.4 度；4楼5区一直 23 度
    assert r["stops"] == 60 and r["still_26"] == 1.0 and r["lights_on"] == 1.0


def test_weekly_electricity_needs_three_full_days(ready):
    full = rows(ready, "13_weekly_kwh", first_day=FIRST, last_day=LAST)
    assert len(full) == 12 and {r["days"] for r in full} == {5}
    # 每天开 238 + 210 = 448 分钟，20 千瓦；其余 992 分钟待机 0.07 千瓦
    assert full[0]["kwh_per_day"] == pytest.approx(448 * 20 / 60 + 992 * 0.07 / 60, abs=0.02)
    ready.execute("DELETE FROM area_minute WHERE ts::DATE IN (DATE '2019-06-03', DATE '2019-06-04', DATE '2019-06-05')")
    assert len(rows(ready, "13_weekly_kwh", first_day=FIRST, last_day=LAST)) == 10
