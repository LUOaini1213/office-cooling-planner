"""出一天的清单：每个区提前几分钟开、是不是开得太冷、夜里哪些机器在转。

    python scripts/make_plan.py 2019-08-30     # 打印这一天的清单
    python scripts/make_plan.py page           # 给网页准备 5 天的例子，存成 results/page_data.json

网页的例子是 2019 年 8 月 26 到 30 日。余量只用 5 到 6 月定，所以这几天对它是没见过的。
"""
import json
import sys
from datetime import date, timedelta

from _path import DATA, ROOT
from cooling import events
from cooling.config import ASK_FIRST, BAD_SENSOR, EXAM, REHEARSALS, SENSORS_BACK
from cooling.db import connect, rows
from cooling.events import sql_text
from cooling.plan import morning_plan

DAYS = [date(2019, 8, d) for d in (26, 27, 28, 29, 30)]


def workday_before(day):
    day -= timedelta(days=1)
    while day.isoweekday() > 5:
        day -= timedelta(days=1)
    return day


def one_day(con, all_events, day):
    if day >= EXAM[0]:
        sys.exit("9 月以后的日子留给考试，例子只看 8 月 31 日以前")
    before = workday_before(day)
    leads = morning_plan(all_events, REHEARSALS["7到8月"][:2], day)
    con.execute(f"CREATE OR REPLACE TEMP TABLE area_day AS {sql_text('07_area_day')}",
                {"first_day": SENSORS_BACK, "last_day": before})
    areas = []
    for c in rows(con, "08_cold_list", first_day=SENSORS_BACK, last_day=before):
        area, plan = c["area"], leads.get(c["area"])
        bad = area in BAD_SENSOR
        row = {"area": area, "advice": "温度计不可信，不判" if bad else c["advice"],
               "reading": None if bad or c["usual_reading"] is None else c["usual_reading"],
               "cold": bool(c["sign_reading"]) and not bad, "nonstop_share": c["nonstop_share"], "days": c["days"], "plan": plan}
        if area in ASK_FIRST:
            row["ask"] = "可能是设备间，先问清楚再调"
        if plan is None:
            row["no_plan"] = "温度计不可信，照现在的时间开" if bad else "这个区没有温度计，照现在的时间开"
        areas.append(row)
    curves = {}
    for r in rows(con, "14_day_curve", day=before):
        c = curves.setdefault(r["area"], {"kw": [None] * 144, "temp": [None] * 144})
        c["kw"][r["slot"]], c["temp"][r["slot"]] = r["kw"], r["temp"]
    return {"day": str(day), "before": str(before), "areas": sorted(areas, key=lambda r: r["area"]),
            "night": rows(con, "09_night_units", last_night=before - timedelta(days=1)), "curves": curves}


def main():
    con = connect(DATA / "cooling.duckdb", read_only=True)
    con.execute(f"SET temp_directory = '{(DATA / 'tmp').as_posix()}'")
    all_events = events.read([ROOT / "results/events.csv"])
    if sys.argv[1] == "page":
        days = [one_day(con, all_events, d) for d in DAYS]
        (ROOT / "results/page_data.json").write_text(
            json.dumps(days, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
        return
    d = one_day(con, all_events, date.fromisoformat(sys.argv[1]))
    for r in d["areas"]:
        p = r["plan"]
        print(r["area"], r["advice"], "|", f"提前 {p['fixed']['lead']} 分钟。{p['fixed']['why']}" if p else r["no_plan"], r.get("ask", ""))
    for n in d["night"]:
        print("夜里", n["area"], n["unit"], f"28 晚里 {n['nights_on']} 晚，每晚 {n['kwh_per_night']} 千瓦时。", n["advice"])


if __name__ == "__main__":
    main()
