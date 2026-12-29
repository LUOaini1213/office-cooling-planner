-- 每次开机以前就能知道的几样东西，只看这一次以前的记录，早上和午休分开算。
--   pace：这个区最近降 1 度要几分钟。最近 $recent 次开机里，用掉的分钟加起来，除以要降的度数加起来；
--         只用当时读数高于目标、而且 60 分钟内降到了的那些次，不满 5 次就空着。
--   longest：最近 $recent 次里最长的一次用了几分钟（最多算 60）。
--   last_need、mean_need：上一次、最近 5 次平均用了几分钟。usual_known：最近 5 次开机前的读数，取中间那个。
WITH e AS (
    SELECT kind, area, start_ts, temp_known, least(need, 60) AS used, need <= 60 AND temp_known > $target AS ok
    FROM usable
)
SELECT kind, area, start_ts,
       CASE WHEN count(*) FILTER (ok) OVER w >= 5 THEN
           round((sum(used) FILTER (ok) OVER w / sum(temp_known - $target) FILTER (ok) OVER w)::DOUBLE, 3) END AS pace,
       max(used) OVER w AS longest,
       lag(used) OVER o AS last_need,
       round(avg(used) OVER last5, 2) AS mean_need,
       round((median(temp_known) OVER last5)::DOUBLE, 2) AS usual_known,
       coalesce(date_diff('day', lag(start_ts) OVER o, start_ts), 30)::INTEGER AS days_since
FROM e
WINDOW o AS (PARTITION BY kind, area ORDER BY start_ts),
       w AS (PARTITION BY kind, area ORDER BY start_ts ROWS BETWEEN $recent PRECEDING AND 1 PRECEDING),
       last5 AS (PARTITION BY kind, area ORDER BY start_ts ROWS BETWEEN 5 PRECEDING AND 1 PRECEDING)
ORDER BY kind, area, start_ts;
