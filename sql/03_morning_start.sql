-- 早上开机：工作日 5 点到 10 点之间从关到开，开机前连着关了至少 180 分钟，开机后至少开了 10 分钟。
-- comp_after：开机后几分钟压缩机才转起来。有的区先吹半小时到一小时的风才制冷，那不算制冷开始，后面会去掉。
SELECT s.area, s.first_ts AS start_ts, s.off_minutes,
       (SELECT min(date_diff('minute', s.first_ts, u.ts)) FROM unit_minute u JOIN main_unit m USING (area, unit)
        WHERE u.area = s.area AND u.kw >= m.comp_kw
          AND u.ts BETWEEN s.first_ts AND s.first_ts + INTERVAL 180 MINUTE) AS comp_after
FROM (
    SELECT *, lag(minutes) OVER w AS off_minutes, lag(is_on) OVER w AS was_on, lag(last_ts) OVER w AS off_until
    FROM run WINDOW w AS (PARTITION BY area ORDER BY run_id)
) s
WHERE is_on AND NOT was_on AND off_until = first_ts - INTERVAL 1 MINUTE
  AND off_minutes >= 180 AND minutes >= 10
  AND isodow(first_ts) <= 5 AND first_ts::TIME BETWEEN TIME '05:00' AND TIME '10:00'
  AND first_ts >= $first_day::DATE AND first_ts < $last_day::DATE + INTERVAL 1 DAY
ORDER BY area, start_ts;
