"""把原始文件装进一个 DuckDB 数据库。一个文件一个文件地装，断了能接着装。

    python scripts/build_db.py
"""
import re
import time

from _path import DATA, RAW
from cooling.db import connect
from cooling.load import load_file


def main():
    con = connect(DATA / "cooling.duckdb")
    con.execute(f"SET temp_directory = '{(DATA / 'tmp').as_posix()}'")
    for path in sorted(RAW.glob("*.csv")):
        floor = int(re.search(r"Floor(\d)", path.name)[1])
        t = time.time()
        print(path.name, "装好" if load_file(con, path, floor) else "已有", f"{time.time() - t:.0f} 秒", flush=True)
    for row in con.execute("SELECT * FROM load_log ORDER BY file").fetchall():
        print(*row)


if __name__ == "__main__":
    main()
