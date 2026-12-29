"""考完以后补的测试。考官另外改坏了 45 处新的地方，原来的测试漏掉了一部分，漏掉的都在这里补上。"""
import csv
import json
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta

import pytest
from conftest import ROOT, event

import make_plan
from cooling import db, events, render, trial
from cooling.config import EXAM, SENSORS_BACK
from cooling.db import rows
from cooling.evaluate import compare, day_interval
from cooling.load import load_file
from cooling.methods import leads, overall_pace
from cooling.plan import morning_plan

FIRST, LAST = date(2019, 6, 3), date(2019, 7, 14)


def at(text):
    return f"TIMESTAMP '2019-06-{text}'"


def power(con, kw, start, end, area="3楼1区", unit="AC4"):
    con.execute(f"UPDATE unit_minute SET kw = {kw} WHERE area = '{area}' AND unit = '{unit}' AND ts BETWEEN {at(start)} AND {at(end)}")


def temperature(con, temp, start, end, area="3楼1区"):
    con.execute(f"UPDATE area_minute SET temp = {temp} WHERE area = '{area}' AND ts BETWEEN {at(start)} AND {at(end)}")


def find(con, kind, area="3楼1区"):
    return {str(e["start_ts"]): e for e in events.find(con, kind, FIRST, LAST) if e["area"] == area}


# ---------- 读数据 ----------
def test_power_keeps_two_decimals(tmp_path):
    path = tmp_path / "2019Floor6.csv"
    path.write_text("Date,z1_AC1(kW),z1_S1(degC)\n2019-01-01 00:00:00,1.47,25.18\n", encoding="utf-8")
    con = db.connect()
    load_file(con, path, 6)
    assert con.execute("SELECT kw::DOUBLE FROM unit_minute").fetchall() == [(1.47,)]
    assert con.execute("SELECT ac_kw::DOUBLE, temp::DOUBLE FROM area_minute").fetchall() == [(1.47, 25.18)]


# ---------- 找开机 ----------
def test_standby_of_floor_2_area_2_is_off(con):
    con.execute("UPDATE unit_minute SET area = '2楼2区', kw = CASE WHEN kw < 1 THEN 1.2 ELSE kw END WHERE area = '3楼1区' AND unit = 'AC4'")
    con.execute("UPDATE area_minute SET area = '2楼2区' WHERE area = '3楼1区'")
    events.prepare(con)
    assert con.execute("SELECT off_kw::DOUBLE FROM main_unit WHERE area = '2楼2区'").fetchone() == (1.5,)
    assert len(find(con, "早上", "2楼2区")) == 30                    # 待机 1.2 千瓦算关着，才找得到开机


def test_main_unit_is_chosen_before_july_only(con):
    con.execute("UPDATE unit_minute SET kw = 900 WHERE area = '3楼1区' AND unit = 'AC1' AND ts >= TIMESTAMP '2019-07-01'")
    events.prepare(con)
    assert con.execute("SELECT unit FROM main_unit WHERE area = '3楼1区'").fetchone() == ("AC4",)


def test_a_start_after_ten_is_not_a_morning_start(con):
    power(con, 0.07, "04 07:47", "04 10:59")                       # 这天 11 点才开
    events.prepare(con)
    got = find(con, "早上")
    assert len(got) == 29 and "2019-06-04 11:00:00" not in got


def test_weekends_and_blips_are_not_restarts(con):
    power(con, 20, "08 09:00", "08 11:44")                         # 星期六也开了，中午也停了
    power(con, 20, "08 13:00", "08 16:00")
    power(con, 0.07, "05 13:05", "05 13:59")                       # 星期三 13:00 只转了 5 分钟
    events.prepare(con)
    got = find(con, "午休")
    assert not any(t.startswith(("2019-06-08", "2019-06-05")) for t in got) and len(got) == 29


def test_fan_alone_is_not_cooling(con):
    power(con, 1, "05 07:47", "05 08:06")                          # 星期三早上先吹 20 分钟风
    events.prepare(con)                                            # 4楼5区每小时头 15 分钟只有风扇在转
    assert find(con, "早上")["2019-06-05 07:47:00"]["comp_after"] == 20
    assert {e["comp_after"] for e in find(con, "午休", "4楼5区").values()} == {15}


def test_cooling_is_followed_for_sixty_minutes_only(con):
    temperature(con, 27, "05 07:40", "05 08:57")                   # 70 分钟以后才凉下来
    temperature(con, 24, "05 08:58", "05 11:00")
    events.prepare(con)
    e = find(con, "早上")["2019-06-05 07:47:00"]
    assert e["minutes_25"] == 999 and e["readings"] == 61


def test_readings_are_taken_at_the_right_minute(con):
    temperature(con, 26.5, "05 06:26", "05 06:30")                 # 只有 6 点半前后 5 分钟是 26.5 度
    events.prepare(con)
    assert find(con, "早上")["2019-06-05 07:47:00"]["temp_known"] == 26.5
    # 13:00 重开。12:56 到 13:00 的中间值是 12:58：20 + 0.08 × 73 = 25.84 度
    assert find(con, "午休")["2019-06-05 13:00:00"]["temp_start"] == pytest.approx(25.84, abs=0.005)


def record(kind, area, day, known, need):
    return {"kind": kind, "area": area, "start_ts": f"2019-05-{day:02d} {'07:47' if kind == '早上' else '13:00'}:00", "off_minutes": 90,
            "comp_after": 2, "temp_known": known, "rh_known": 60, "lux_known": 50, "temp_start": known, "temp_15": 24,
            "minutes_25": need, "minutes_26": 0, "readings": 61, "dropped": None}


def test_history_is_kept_apart_by_area_and_by_time_of_day(tmp_path):
    data = [record(k, a, d, 27, n) for d in range(1, 9) for k, a, n in (("早上", "3楼1区", 10), ("午休", "3楼1区", 20), ("早上", "4楼5区", 40))]
    events.write_csv(tmp_path / "e.csv", data)
    last = {(e["kind"], e["area"]): e["pace"] for e in events.read([tmp_path / "e.csv"]) if e["day"] == date(2019, 5, 8)}
    assert last == {("早上", "3楼1区"): 5.0, ("午休", "3楼1区"): 10.0, ("早上", "4楼5区"): 20.0}


def test_usual_reading_leaves_out_the_day_itself(tmp_path):
    data = [record("早上", "3楼1区", d, t, 10) for d, t in enumerate([26, 26, 27, 27, 27, 30], 1)]
    events.write_csv(tmp_path / "e.csv", data)
    got = events.read([tmp_path / "e.csv"])
    assert got[2]["usual_known"] == 26 and got[3]["usual_known"] == 26 and got[5]["usual_known"] == 27


# ---------- 办法和打分 ----------
def test_building_speed_leaves_out_starts_that_never_cooled():
    assert overall_pace([event(need=20, temp_known=27), event(need=999, temp_known=27)], 25) == 10


def test_interval_covers_the_middle_95_percent():
    test = [event(day=f"2019-09-{d:02d}") for d in range(1, 31)]
    i = day_interval(test, [d % 2 * 10 for d in range(30)], [0] * 30)
    # 一天不是 0 就是 10：平均 5，标准误 5 ÷ √30 = 0.913，95% 区间宽约 3.92 × 0.913 = 3.6
    assert 3.2 <= i["high"] - i["low"] <= 4.0


def test_judging_uses_the_right_pair_of_methods():
    ev = []
    for month in (4, 5, 6, 7, 8):
        for d in range(1, 29):
            for area, base in (("3楼1区", 30), ("4楼5区", 4)):       # 一个区慢，一个区快：全楼一个数会很长
                late = month > 6 and d % 4 == 0                      # 考的那一段，四次里一次比平时慢很多
                ev.append(event(area=area, day=f"2019-{month:02d}-{d:02d}", temp_known=25.0 + base / 10, pace=5.0,
                                need=base // 2 + (20 if late else 0)))
    r = compare(ev, "早上", date(2019, 5, 1), (date(2019, 5, 1), date(2019, 6, 30)), (date(2019, 7, 1), date(2019, 8, 31)))
    m = {k: v["mean_lead"] for k, v in r["methods"].items()}
    rule, trees = r["judge"]["速度规则换掉每个区一个数"], r["judge"]["提升树换掉速度规则"]
    assert rule["interval"]["diff"] == pytest.approx(m["每个区一个数"] - m["速度规则"], abs=0.02)
    assert trees["interval"]["diff"] == pytest.approx(m["速度规则"] - m["提升树"], abs=0.02)
    assert m["全楼一个数"] > m["每个区一个数"] + 3


def test_readiness_is_checked_on_the_new_method():
    """规则在考的那一段迟到四成，写死的数从不迟到。换不换，要看规则自己准不准时。"""
    ev = []
    for month in (4, 5, 6, 7, 8):
        for d in range(1, 29):
            hot = month <= 6 and d % 7 == 0
            ev.append(event(day=f"2019-{month:02d}-{d:02d}", temp_known=29.0 if hot else 25.0, pace=10.0,
                            need=40 if hot else 10 if month > 6 and d % 5 < 2 else 0))
    r = compare(ev, "早上", date(2019, 5, 1), (date(2019, 5, 1), date(2019, 6, 30)), (date(2019, 7, 1), date(2019, 8, 31)),
                names=["每个区一个数", "速度规则"])
    j = r["judge"]["速度规则换掉每个区一个数"]
    assert r["methods"]["每个区一个数"]["ready"] == 1 and r["methods"]["速度规则"]["ready"] < 0.95
    assert not j["checks"]["全体准时不低于 95%"] and r["chosen"] == "每个区一个数"


# ---------- 太冷名单、夜间机器、用电 ----------
def area_day(con):
    con.execute(f"CREATE OR REPLACE TABLE area_day AS {events.sql_text('07_area_day')}", {"first_day": FIRST, "last_day": LAST})
    return {(r[0], str(r[1])) for r in con.execute("SELECT area, day FROM area_day").fetchall()}


def test_area_days_need_a_workday_with_enough_minutes(con):
    power(con, 20, "08 09:00", "08 16:30")                         # 星期六开了一整天
    power(con, 0.07, "05 10:00", "05 16:30")                       # 星期三只开到 10 点
    events.prepare(con)
    got = area_day(con)
    assert ("3楼1区", "2019-06-04") in got and not {("3楼1区", "2019-06-08"), ("3楼1区", "2019-06-05")} & got


def test_cold_list_uses_only_readings_since_the_sensors_came_back():
    stored = json.loads((ROOT / "results/measures_august.json").read_text(encoding="utf-8"))
    assert stored["first_day"] == str(SENSORS_BACK) == "2019-03-07"
    with open(ROOT / "results/area_day_to_august.csv", encoding="utf-8", newline="") as f:
        days = [r["day"] for r in csv.DictReader(f)]
    assert min(days) >= "2019-03-07" and max(days) <= "2019-08-31"


def test_night_ends_at_five_and_floor_2_area_2_is_ask_first(con):
    con.execute("UPDATE unit_minute SET kw = 6 WHERE area = '3楼1区' AND unit = 'AC1' AND ts::TIME BETWEEN TIME '05:00' AND TIME '07:30'")
    con.execute("UPDATE unit_minute SET area = '2楼2区', kw = CASE WHEN ts::TIME < TIME '02:00' THEN 6 ELSE 0 END WHERE area = '4楼5区'")
    got = rows(con, "09_night_units", last_night=date(2019, 7, 12))
    assert [(r["area"], r["advice"]) for r in got] == [("2楼2区", "先问再关：可能是设备间")]


def test_electricity_below_22_degrees(con):
    con.execute("UPDATE area_minute SET temp = CASE WHEN minute(ts) < 15 THEN 21.5 WHEN minute(ts) < 45 THEN 22.5 ELSE 25 END, ac_kw = 10")
    r = rows(con, "10_kwh_by_reading", first_day=FIRST, last_day=FIRST)[0]
    assert (r["share_below_22"], r["share_below_24"], r["kwh"]) == (0.25, 0.75, 480)      # 2 个区 × 10 千瓦 × 24 小时


def test_before_opening_leaves_out_mornings_with_cooling_on(con):
    for d in ("03", "04", "05"):
        power(con, 20, f"{d} 05:00", f"{d} 05:10")
    events.prepare(con)
    got = {r["area"]: r for r in rows(con, "11_before_opening", first_day=FIRST, last_day=LAST)}
    assert got["3楼1区"]["mornings"] == 27 and got["4楼5区"]["mornings"] == 30


def test_lunch_rise_stops_before_the_exam_period(con):
    events.prepare(con)                                            # 主机先按 6 月的数据挑好，再把日子挪后
    for table in ("unit_minute", "area_minute"):                   # 6 月 3 日挪到 8 月 19 日，星期不变
        con.execute(f"UPDATE {table} SET ts = ts + INTERVAL 77 DAY")
    db.run(con, "02_run")
    r = rows(con, "12_after_lunch_stop", first_day=date(2019, 8, 19))[0]
    assert r["days"] == 10 and r["stops"] == 20                    # 8 月 19 到 30 日的 10 个工作日，9 月的一次也不数


def test_day_curve_has_ten_minute_points(con):
    got = [r for r in rows(con, "14_day_curve", day=FIRST) if r["area"] == "3楼1区"]
    assert [r["slot"] for r in got] == list(range(144)) and got[78]["kw"] == 20.0         # 13:00 是第 78 格
    assert got[46]["kw"] == pytest.approx((3 * 20 + 7 * 0.07) / 10, abs=0.05)             # 7:40 那一格里开了 3 分钟


def test_electricity_by_area_in_kwh_and_night_hours(con):
    con.execute("UPDATE area_minute SET ac_kw = CASE WHEN area = '4楼5区' THEN 0 WHEN ts::TIME >= TIME '22:00' OR ts::TIME < TIME '05:00' THEN 6 ELSE 2 END")
    r = rows(con, "15_kwh_by_area", first_day=FIRST, last_day=FIRST)[0]
    assert (r["area"], r["kwh"], r["night_kwh"], r["night_kw"], r["office_kw"], r["share"]) == ("3楼1区", 76, 42, 6.0, 2.0, 1.0)


# ---------- 每天的单子 ----------
def test_workday_before_skips_the_weekend():
    assert make_plan.workday_before(date(2019, 8, 26)) == date(2019, 8, 23)
    assert make_plan.workday_before(date(2019, 8, 27)) == date(2019, 8, 26)


def test_a_day_list_uses_nothing_from_that_day_on(con):
    events.prepare(con)
    day = date(2019, 6, 20)
    before = make_plan.one_day(con, [event(day="2019-04-10"), event(day="2019-05-10")], day)
    con.execute("UPDATE unit_minute SET kw = 0.07 WHERE ts >= TIMESTAMP '2019-06-20'")
    con.execute("UPDATE area_minute SET temp = 30, ac_kw = 0 WHERE ts >= TIMESTAMP '2019-06-20'")
    after = make_plan.one_day(con, [event(day="2019-04-10"), event(day="2019-05-10")], day)
    assert before == after and before["before"] == "2019-06-19"
    assert {a["area"]: a["days"] for a in before["areas"]} == {"3楼1区": 13, "4楼5区": 13}


def test_exam_days_are_never_an_example(con):
    with pytest.raises(SystemExit):
        make_plan.one_day(con, [], EXAM[0])


def test_the_list_learns_only_from_the_days_it_was_given():
    split = (date(2019, 5, 1), (date(2019, 5, 1), date(2019, 6, 30)))
    ev = [event(day=f"2019-04-{d:02d}", pace=None) for d in range(1, 11)] + [event(day=f"2019-05-{d:02d}", pace=None) for d in range(1, 21)]
    ev += [event(day="2019-08-30", pace=None)]
    later = [event(day=f"2019-08-{d:02d}", need=59, pace=None) for d in range(1, 29)]
    assert morning_plan(ev, split, date(2019, 8, 30)) == morning_plan(ev + later, split, date(2019, 8, 30))


# ---------- 考完以后的单子和网页 ----------
def test_the_list_uses_the_method_the_exam_chose():
    exam = json.loads((ROOT / "results/exam.json").read_text(encoding="utf-8"))["target25"]
    assert exam["chosen"] == "每个区一个数"
    for d in json.loads((ROOT / "results/page_data.json").read_text(encoding="utf-8")):
        plans = {a["area"]: a["plan"] for a in d["areas"] if a["plan"]}
        assert len(plans) == 22 and all("天天一样" in p["fixed"]["why"] for p in plans.values())
        assert [a["area"] for a in d["areas"] if a.get("ask")] == ["2楼2区"]
    assert "a.plan.fixed.lead" in (ROOT / "templates/page.html").read_text(encoding="utf-8")


def test_page_uses_the_model_only_after_it_passed(monkeypatch):
    real = render.load
    for passed, reader in ((True, "本机小模型"), (False, "关键词规则")):
        monkeypatch.setattr(render, "load", lambda name: {"verdict": {"pass": passed}} if name == "comments_exam.json" else real(name))
        assert reader in render.examples()["intro"]


@pytest.mark.skipif(not shutil.which("node"), reason="没有 node")
def test_page_arithmetic(tmp_path):
    """把网页里算钟点、听谁的那几句拿出来，用 node 跑一遍。"""
    text = (ROOT / "templates/page.html").read_text(encoding="utf-8")
    lines = [re.search(rf"^const {name} = .*;$", text, re.M)[0] for name in ("minutes", "clock", "lead", "startAt")]
    lines.append(re.search(r"^function decision\(a\) \{.*?^\}", text, re.M | re.S)[0])
    data = {"decide": render.tables()["decide"], "comments": {"examples": [{"read": {"area": "3楼1区", "direction": "warmer", "needs_engineer": False}}]}}
    script = f"""const $ = () => ({{ value: "08:30" }}); const D = {json.dumps(data)}; let said = [0];
{chr(10).join(lines)}
const a = {{ area: "3楼1区", advice: "先去看一眼", cold: true, plan: {{ fixed: {{ lead: 17 }}, reading: {{ lead: 9 }} }} }};
console.log(JSON.stringify([startAt(a), startAt({{ plan: null }}), decision(a).direction, decision({{ ...a, area: "4楼5区" }}).direction]));"""
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert json.loads(r.stdout) == ["08:13", None, "warmer", "none"]


# ---------- 试点 ----------
def test_critical_values_and_coin():
    # 完全没变的时候，误认的比例应该在 5% 上下
    weeks = {date(2019, 1, 7) + timedelta(weeks=w): {f"{i}区": 100 * (1 + ((w * 7 + i * 13) % 11 - 5) / 100) for i in range(12)} for w in range(20)}
    assert 0.02 <= trial.seen_share(trial.windows(weeks, [f"{i}区" for i in range(12)]), 6, 0.0) <= 0.09
    g = json.loads((ROOT / "results/trial.json").read_text(encoding="utf-8"))["groups"]
    assert sorted(p.index(next(a for a in p if a in g["raise"])) for p in g["pairs"]) == [0, 0, 0, 1, 1, 1]   # 三对调高大的，三对调高小的
    assert trial.groups({f"{i}区": 100.0 - i for i in range(12)}, seed=1) != trial.groups({f"{i}区": 100.0 - i for i in range(12)}, seed=2)


def test_events_are_real_dates():
    assert isinstance(event()["start_ts"], datetime) and leads("每个区一个数", [event()], [event()] * 5, [event()])[0] == [22]


def test_the_possible_equipment_room_is_marked_in_the_list(con):
    con.execute("UPDATE unit_minute SET area = '2楼2区' WHERE area = '3楼1区'")
    con.execute("UPDATE area_minute SET area = '2楼2区' WHERE area = '3楼1区'")
    events.prepare(con)
    got = make_plan.one_day(con, [event(day="2019-04-10"), event(day="2019-05-10")], date(2019, 6, 20))
    assert {a["area"]: a.get("ask") for a in got["areas"]} == {"2楼2区": "可能是设备间，先问清楚再调", "4楼5区": None}
    assert (ROOT / "templates/page.html").read_text(encoding="utf-8").count("a.ask") >= 2      # 单子上和导出的文件里都要有
