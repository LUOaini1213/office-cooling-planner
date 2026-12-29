"""找出全部早上开机，和 8 月 31 日以前的午休重开，存成 results/events.csv。

    python scripts/make_events.py [--fresh]     # --fresh：连“主机”和“开关段”也重算
"""
import sys
import time

from _path import DATA, ROOT
from cooling import events
from cooling.config import ADJUST, LAST_DAY
from cooling.db import connect


def main():
    t = time.time()
    con = connect(DATA / "cooling.duckdb")
    con.execute(f"SET temp_directory = '{(DATA / 'tmp').as_posix()}'")
    ready = con.execute("SELECT count(*) FROM duckdb_tables() WHERE table_name = 'run'").fetchone()[0]
    if not ready or "--fresh" in sys.argv:
        events.prepare(con)
        print("主机和开关段", f"{time.time() - t:.0f} 秒", flush=True)
    found = []
    for kind, last in (("早上", LAST_DAY), ("午休", ADJUST[1])):
        found += events.find(con, kind, last_day=last)
        print(kind, "累计", len(found), "次", f"{time.time() - t:.0f} 秒", flush=True)
    events.write_csv(ROOT / "results/events.csv", found)


if __name__ == "__main__":
    main()
