-- 午休重开：工作日 12 点半到 1 点半之间从关到开，开机前连着关了 20 到 150 分钟，开机后至少开了 10 分钟。
-- 9 到 12 月是考题，日期由调用的程序给，平时只准给到 8 月 31 日。
SELECT s.area, s.first_ts AS start_ts, s.off_minutes,
       (SELECT min(date_diff('minute', s.first_ts, u.ts)) FROM unit_minute u JOIN main_unit m USING (area, unit)
        WHERE u.area = s.area AND u.kw >= m.comp_kw
          AND u.ts BETWEEN s.first_ts AND s.first_ts + INTERVAL 180 MINUTE) AS comp_after
FROM (
    SELECT *, lag(minutes) OVER w AS off_minutes, lag(is_on) OVER w AS was_on, lag(last_ts) OVER w AS off_until
    FROM run WINDOW w AS (PARTITION BY area ORDER BY run_id)
) s
WHERE is_on AND NOT was_on AND off_until = first_ts - INTERVAL 1 MINUTE
  AND off_minutes BETWEEN 20 AND 150 AND minutes >= 10
  AND isodow(first_ts) <= 5 AND first_ts::TIME BETWEEN TIME '12:30' AND TIME '13:30'
  AND first_ts >= $first_day::DATE AND first_ts < $last_day::DATE + INTERVAL 1 DAY
ORDER BY area, start_ts;
