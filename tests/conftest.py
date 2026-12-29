"""测试不用原始数据：用公式造一栋两个区的小楼，自己知道正确答案。"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from cooling import db  # noqa: E402
from cooling.load import TABLES  # noqa: E402

# 3楼1区：每个工作日 7:47 开、11:45 关、13:00 开、16:30 关。6 点半 27 度，开机后每分钟降 0.1 度，关机后每分钟升 0.05 度，
#         最低 20 度最高 27 度。开着时压缩机一直转（20 千瓦）。
# 4楼5区：同样的钟点，10 千瓦。压缩机每小时头 15 分钟停着，只剩风扇 1 千瓦。读数一直 23 度。
BUILD = """
CREATE TABLE clock AS SELECT ts, ts::TIME AS t, isodow(ts) <= 5 AS workday
FROM generate_series(TIMESTAMP '2019-06-03 00:00', TIMESTAMP '2019-07-14 23:59', INTERVAL 1 MINUTE) g(ts);
CREATE TABLE state AS SELECT ts, t, workday AND (t >= TIME '07:47' AND t < TIME '11:45' OR t >= TIME '13:00' AND t < TIME '16:30') AS on_
FROM clock;
CREATE TABLE warm AS SELECT ts, CASE
    WHEN NOT isodow(ts) <= 5 OR t < TIME '07:47' THEN 27.0
    WHEN t < TIME '11:45' THEN greatest(20, 27 - 0.1 * (date_diff('minute', ts::DATE + TIME '07:47', ts)))
    WHEN t < TIME '13:00' THEN least(27, 20 + 0.08 * (date_diff('minute', ts::DATE + TIME '11:45', ts)))
    WHEN t < TIME '16:30' THEN greatest(20, 26 - 0.1 * (date_diff('minute', ts::DATE + TIME '13:00', ts)))
    ELSE 27.0 END AS temp FROM clock;
INSERT INTO unit_minute SELECT '3楼1区', 'AC4', ts, CASE WHEN on_ THEN 20 ELSE 0.07 END FROM state;
INSERT INTO unit_minute SELECT '3楼1区', 'AC1', ts, 0.0 FROM state;
INSERT INTO unit_minute SELECT '4楼5区', 'AC1', ts,
    CASE WHEN on_ THEN CASE WHEN minute(ts) < 15 THEN 1 ELSE 10 END ELSE 0 END FROM state;
INSERT INTO area_minute SELECT '3楼1区', ts, CASE WHEN on_ THEN 20 ELSE 0.07 END, 5, 1, temp, 60, 50 FROM state JOIN warm USING (ts);
INSERT INTO area_minute SELECT '4楼5区', ts, CASE WHEN on_ THEN 10 ELSE 0 END, 5, 1, 23, 60, 50 FROM state;
"""


@pytest.fixture
def con():
    c = db.connect()
    c.execute(TABLES)
    c.execute(BUILD)
    return c


def event(area="3楼1区", day="2019-05-06", need=20, temp_known=27.0, pace=10.0, kind="早上", **more):
    """一条已经配好 pace 的开机记录，测办法和打分用。"""
    from datetime import datetime
    ts = datetime.fromisoformat(f"{day} 07:47")
    return {"kind": kind, "area": area, "start_ts": ts, "day": ts.date(), "need": need, "temp_known": temp_known,
            "pace": pace, "usual_known": temp_known, "longest": need, "last_need": need, "mean_need": need,
            "rh_known": 60.0, "lux_known": 50.0, "days_since": 1, "off_minutes": 900, **more}
