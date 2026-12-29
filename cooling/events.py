"""找出每一次开机，量出降到目标温度要几分钟。"""
import csv

from .config import (BAD_SENSOR, EXAM, FIRST_DAY, LAST_DAY, LEARN_END, MAX_COMP_AFTER, MAX_LEAD, MIN_READINGS, RECENT,
                     TARGET)
from .db import SQL, connect, run

COLUMNS = ["kind", "area", "start_ts", "off_minutes", "comp_after", "temp_known", "rh_known", "lux_known",
           "temp_start", "temp_15", "minutes_25", "minutes_26", "readings", "dropped"]
KINDS = ("早上", "午休")


def sql_text(name):
    return (SQL / f"{name}.sql").read_text(encoding="utf-8").strip().rstrip(";")


def prepare(con):
    """挑主机，把开和关连成段。"""
    run(con, "01_main_unit", learn_end=LEARN_END)
    run(con, "02_run")


def find(con, kind, first_day=FIRST_DAY, last_day=LAST_DAY, exam=False):
    """kind 是“早上”或“午休”。午休不许碰到考题那一段，除非 exam=True。返回字典的列表。"""
    if kind == "午休" and not exam and last_day >= EXAM[0]:
        raise PermissionError("9 月以后的午休重开是考题，平时不能算")
    name = {"早上": "03_morning_start", "午休": "04_lunch_restart"}[kind]
    info = {"早上": "date_trunc('day', start_ts) + INTERVAL 390 MINUTE",      # 6 点半
            "午休": "start_ts - INTERVAL 15 MINUTE"}[kind]
    con.execute(f"CREATE OR REPLACE TEMP TABLE start_event AS SELECT '{kind}' AS kind, *, {info} AS info_ts "
                f"FROM ({sql_text(name)}) WHERE start_ts > {info}", {"first_day": first_day, "last_day": last_day})
    found = [dict(zip(COLUMNS, r)) for r in run(con, "05_cooldown").fetchall()]
    for e in found:
        e["dropped"] = why_dropped(e)
    return found


def why_dropped(e):
    """这次开机能不能用。能用返回 None，不能用返回原因。"""
    if e["area"] in BAD_SENSOR:
        return "温度计不可信"
    if e["comp_after"] is None or e["comp_after"] > MAX_COMP_AFTER:
        return "先吹风后制冷"
    if e["temp_known"] is None or e["temp_start"] is None or e["readings"] < MIN_READINGS:
        return "温度读数缺了"
    return None


def write_csv(path, rows, columns=COLUMNS):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, columns, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def read(paths, target=TARGET):
    """读存好的开机记录，去掉不能用的，配上“当时就能知道的东西”。

    need 是降到目标温度要的分钟数，60 分钟没降到的是 999。
    """
    con = connect()
    con.execute(f"""CREATE TABLE usable AS SELECT *, minutes_{target} AS need, start_ts::DATE AS day
        FROM read_csv($paths, header = true, nullstr = '', types = {{'temp_known': 'DOUBLE', 'rh_known': 'DOUBLE',
            'lux_known': 'DOUBLE', 'start_ts': 'TIMESTAMP', 'dropped': 'VARCHAR'}}) WHERE dropped IS NULL""",
                {"paths": [str(p) for p in paths]})
    con.execute(f"CREATE TABLE past AS {sql_text('06_recent_pace')}", {"target": target, "recent": RECENT})
    cur = con.execute("SELECT * FROM usable JOIN past USING (kind, area, start_ts) ORDER BY kind, area, start_ts")
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def cooled(e):
    """60 分钟内降到了。降不到的不是早几分钟开能解决的，单独列。"""
    return e["need"] <= MAX_LEAD
