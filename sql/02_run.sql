-- 把主机每分钟的开和关，连成一段一段：哪分钟开始，哪分钟结束，多长。中间缺数的地方断开。
CREATE OR REPLACE TABLE run AS
WITH state AS (
    SELECT area, ts, kw >= off_kw AS is_on FROM unit_minute JOIN main_unit USING (area, unit)
), mark AS (
    SELECT *, CASE WHEN is_on = lag(is_on) OVER w AND ts = lag(ts) OVER w + INTERVAL 1 MINUTE THEN 0 ELSE 1 END AS is_new
    FROM state WINDOW w AS (PARTITION BY area ORDER BY ts)
), numbered AS (
    SELECT *, sum(is_new) OVER (PARTITION BY area ORDER BY ts ROWS UNBOUNDED PRECEDING) AS run_id FROM mark
)
SELECT area, run_id, any_value(is_on) AS is_on, min(ts) AS first_ts, max(ts) AS last_ts, count(*) AS minutes
FROM numbered GROUP BY area, run_id ORDER BY area, run_id;
