"""除了“几点开”以外的全部指标：太冷名单、夜间机器、读数分布、午休停机后回升。

    python scripts/measure.py august    # 只用 8 月 31 日以前的数据：定名单、看夜间机器，结果进 results/measures_august.json
    python scripts/measure.py check     # 名单提交以后才跑：9 到 12 月用同一套界线再算一遍，结果进 results/cold_check.json
"""
import json
import sys
from datetime import date

from _path import DATA, ROOT
from cooling.config import ADJUST, BAD_SENSOR, EXAM, LAST_DAY, SENSORS_BACK
from cooling.db import connect, rows
from cooling.events import sql_text, write_csv

RESULTS = ROOT / "results"
TOP = "建议调高"


def save(name, data):
    (RESULTS / name).write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str) + "\n",
                                encoding="utf-8", newline="\n")


def area_days(con, first, last, path):
    """每个区每天一行，存成 CSV，名单只用这张小表就能重算。"""
    con.execute(f"CREATE OR REPLACE TEMP TABLE area_day AS {sql_text('07_area_day')}",
                {"first_day": first, "last_day": last})
    cur = con.execute("SELECT * FROM area_day ORDER BY area, day")
    columns = [d[0] for d in cur.description]
    write_csv(path, [dict(zip(columns, r)) for r in cur.fetchall()], columns)


def cold_list(con, first, last):
    """温度计不可信的区不给建议，只留压缩机那一条。"""
    out = rows(con, "08_cold_list", first_day=first, last_day=last)
    for r in out:
        if r["area"] in BAD_SENSOR:
            r.update(cold_share=None, usual_reading=None, sign_reading=None, advice="温度计不可信，不判")
    return out


def august(con):
    first, last = SENSORS_BACK, ADJUST[1]
    area_days(con, first, last, RESULTS / "area_day_to_august.csv")
    nonstop = con.execute("""SELECT count(*), round(avg((paused_minutes <= 0.05 * on_minutes)::INTEGER), 4)
                             FROM area_day WHERE area <> '1楼2区'""").fetchone()
    save("measures_august.json", {
        "first_day": first, "last_day": last,
        "cold_list": cold_list(con, first, last),
        "night_units": rows(con, "09_night_units", last_night=date(2019, 8, 29)),
        "kwh_by_reading": rows(con, "10_kwh_by_reading", first_day=first, last_day=last)[0],
        "kwh_by_area": rows(con, "15_kwh_by_area", first_day=first, last_day=last),
        "nonstop": {"area_days": nonstop[0], "share": nonstop[1]},
        "before_opening": rows(con, "11_before_opening", first_day=first, last_day=last),
        "after_lunch_stop_2019": rows(con, "12_after_lunch_stop", first_day=first)[0],
        "after_lunch_stop_all": rows(con, "12_after_lunch_stop", first_day=date(2018, 7, 1))[0]})
    cur = con.execute(sql_text("13_weekly_kwh"), {"first_day": date(2018, 7, 2), "last_day": date(2019, 9, 1)})
    columns = [d[0] for d in cur.description]
    write_csv(RESULTS / "weekly_kwh_to_august.csv", [dict(zip(columns, r)) for r in cur.fetchall()], columns)


def compare_lists(before, after):
    """8 月的“建议调高”，9 到 12 月还有几个在。碰运气能有多少：随便抽同样多个区，平均能对上的比例。"""
    judged = {r["area"] for r in before if r["advice"] in (TOP, "先去看一眼", "不动")} \
        & {r["area"] for r in after if r["advice"] in (TOP, "先去看一眼", "不动")}
    a = {r["area"] for r in before if r["advice"] == TOP} & judged
    b = {r["area"] for r in after if r["advice"] == TOP} & judged
    return {"judged": len(judged), "august": sorted(a), "autumn": sorted(b), "stayed": len(a & b),
            "stayed_share": round(len(a & b) / len(a), 4), "by_luck": round(len(b) / len(judged), 4),
            "left": sorted(a - b), "joined": sorted(b - a), "others_stayed_out": len(judged - a - b),
            "others": len(judged - a), "pass": len(a & b) >= 0.8 * len(a)}


def check(con):
    before = json.loads((RESULTS / "measures_august.json").read_text(encoding="utf-8"))["cold_list"]
    area_days(con, EXAM[0], EXAM[1], RESULTS / "area_day_autumn.csv")
    after = cold_list(con, EXAM[0], EXAM[1])
    nonstop = con.execute("""SELECT count(*), round(avg((paused_minutes <= 0.05 * on_minutes)::INTEGER), 4)
                             FROM area_day WHERE area <> '1楼2区'""").fetchone()
    save("cold_check.json", {
        "first_day": EXAM[0], "last_day": EXAM[1], **compare_lists(before, after), "autumn_list": after,
        "nonstop": {"area_days": nonstop[0], "share": nonstop[1]},
        "kwh_by_reading_2019": rows(con, "10_kwh_by_reading", first_day=SENSORS_BACK, last_day=LAST_DAY)[0]})


if __name__ == "__main__":
    con = connect(DATA / "cooling.duckdb", read_only=True)
    con.execute(f"SET temp_directory = '{(DATA / 'tmp').as_posix()}'")
    {"august": august, "check": check}[sys.argv[1]](con)
