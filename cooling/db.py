"""连数据库、跑 sql/ 里的文件。"""
from pathlib import Path

import duckdb

SQL = Path(__file__).resolve().parents[1] / "sql"


def connect(path=":memory:", read_only=False):
    con = duckdb.connect(str(path), read_only=read_only, config={"memory_limit": "1.2GB", "threads": 2})
    return con


def run(con, name, **params):
    """跑 sql/<name>.sql。文件里用 $名字 写参数。返回查询结果。"""
    return con.execute((SQL / f"{name}.sql").read_text(encoding="utf-8"), params or None)


def rows(con, name, **params):
    """同上，每行变成一个字典。"""
    cur = run(con, name, **params)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]
