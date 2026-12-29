"""把一层楼一年的原始表（一列一个测点）拆成两张竖表，写进数据库。

unit_minute：每台空调每分钟的功率。
area_minute：每个区每分钟的空调合计、照明、插座功率，还有温度、湿度、亮度。
只收有空调的区。写坏的行（时间读不出来）丢掉，丢了几行记在 load_log 里。
"""
import csv
import re

COLUMN = re.compile(r"z(\d+)_(AC\d+|Light|Plug|S1)\((kW|degC|RH%|lux)\)")

TABLES = """
CREATE TABLE IF NOT EXISTS unit_minute (area VARCHAR, unit VARCHAR, ts TIMESTAMP, kw DECIMAL(6,2));
CREATE TABLE IF NOT EXISTS area_minute (area VARCHAR, ts TIMESTAMP, ac_kw DECIMAL(6,2), light_kw DECIMAL(6,2),
    plug_kw DECIMAL(6,2), temp DECIMAL(5,2), rh DECIMAL(5,2), lux DECIMAL(7,1));
CREATE TABLE IF NOT EXISTS load_log (file VARCHAR PRIMARY KEY, rows_kept INTEGER, rows_dropped INTEGER,
    first_ts TIMESTAMP, last_ts TIMESTAMP);
"""


def area_name(floor, zone):
    return f"{floor}楼{zone}区"


def read_header(path):
    """返回 {区号: {测点名: 列名}}，只留有空调的区。"""
    with open(path, encoding="utf-8-sig", newline="") as f:
        names = next(csv.reader(f))
    zones = {}
    for name in names[1:]:
        m = COLUMN.fullmatch(name)
        if not m:
            raise ValueError(f"{path} 有不认识的列：{name}")
        zone, kind, what = int(m[1]), m[2], m[3]
        zones.setdefault(zone, {})[kind if kind != "S1" else what] = name
    return {z: c for z, c in zones.items() if any(k.startswith("AC") for k in c)}


def num(column, kind):
    return f'TRY_CAST("{column}" AS {kind})' if column else f"CAST(NULL AS {kind})"


def load_file(con, path, floor):
    """装一个文件。同一个文件再装一次，不会重复。"""
    con.execute(TABLES)
    if con.execute("SELECT 1 FROM load_log WHERE file = ?", [path.name]).fetchone():
        return False
    zones = read_header(path)
    con.execute("BEGIN")
    # 先原样存成文字，再转时间。直接在读文件时转，DuckDB 碰到写坏的最后一行会整个报错
    con.execute(f"""CREATE TEMP TABLE raw_text AS SELECT * FROM read_csv('{path.as_posix()}',
        header = true, all_varchar = true, null_padding = true, strict_mode = false)""")
    con.execute("""CREATE TEMP TABLE raw_rows AS SELECT TRY_CAST("Date" AS TIMESTAMP) AS ts, * EXCLUDE ("Date")
        FROM raw_text""")
    con.execute("DROP TABLE raw_text")
    for zone, cols in zones.items():
        area = area_name(floor, zone)
        units = sorted((k for k in cols if k.startswith("AC")), key=lambda k: int(k[2:]))
        for unit in units:
            con.execute(f"""INSERT INTO unit_minute SELECT ?, ?, ts, {num(cols[unit], 'DECIMAL(6,2)')} AS kw
                FROM raw_rows WHERE ts IS NOT NULL AND kw IS NOT NULL ORDER BY ts""", [area, unit])
        # 一个区里只要有一台空调有读数就相加，都没有读数才算没数
        parts = [num(cols[u], "DECIMAL(6,2)") for u in units]
        total = f"CASE WHEN coalesce({', '.join(parts)}) IS NOT NULL THEN " \
                + " + ".join(f"coalesce({p}, 0)" for p in parts) + " END" if len(parts) > 1 else parts[0]
        con.execute(f"""INSERT INTO area_minute SELECT ?, ts, {total}, {num(cols.get('Light'), 'DECIMAL(6,2)')},
            {num(cols.get('Plug'), 'DECIMAL(6,2)')}, {num(cols.get('degC'), 'DECIMAL(5,2)')},
            {num(cols.get('RH%'), 'DECIMAL(5,2)')}, {num(cols.get('lux'), 'DECIMAL(7,1)')}
            FROM raw_rows WHERE ts IS NOT NULL ORDER BY ts""", [area])
    con.execute("""INSERT INTO load_log SELECT ?, count(ts), count(*) - count(ts), min(ts), max(ts) FROM raw_rows""",
                [path.name])
    con.execute("DROP TABLE raw_rows")
    con.execute("COMMIT")
    return True
