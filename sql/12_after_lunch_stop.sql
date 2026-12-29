-- 中午关掉以后，读数回升多快。只看 8 月 31 日以前（9 月以后的午休是考题）。
-- stop：工作日 11 点到 12 点半之间关掉，之前开了至少 60 分钟，之后至少关了 45 分钟。
WITH stop AS (
    SELECT area, first_ts AS stop_ts FROM (
        SELECT *, lag(minutes) OVER w AS on_before, lag(is_on) OVER w AS was_on
        FROM run WINDOW w AS (PARTITION BY area ORDER BY run_id))
    WHERE NOT is_on AND was_on AND on_before >= 60 AND minutes >= 45 AND isodow(first_ts) <= 5
      AND first_ts::TIME BETWEEN TIME '11:00' AND TIME '12:30' AND area <> '5楼1区'
      AND first_ts >= $first_day::DATE AND first_ts < DATE '2019-09-01'
), reading AS (
    SELECT area, stop_ts,
           median(temp) FILTER (date_diff('minute', stop_ts, ts) BETWEEN -5 AND -1)::DOUBLE AS at_stop,
           median(temp) FILTER (date_diff('minute', stop_ts, ts) BETWEEN 28 AND 32)::DOUBLE AS after_30,
           median(light_kw) FILTER (date_diff('minute', stop_ts, ts) BETWEEN 28 AND 32)::DOUBLE AS light_30,
           median(light_kw) FILTER (date_diff('minute', stop_ts, ts) BETWEEN -5 AND -1)::DOUBLE AS light_at_stop
    FROM stop JOIN area_minute USING (area)
    WHERE ts BETWEEN stop_ts - INTERVAL 5 MINUTE AND stop_ts + INTERVAL 32 MINUTE GROUP BY area, stop_ts
)
SELECT count(*)::INTEGER AS stops, count(DISTINCT area)::INTEGER AS areas, count(DISTINCT stop_ts::DATE)::INTEGER AS days,
       round(avg((after_30 <= 26)::INTEGER), 4) AS still_26, round(median(after_30 - at_stop), 2) AS rise_30,
       round(avg((light_30 >= 0.5 * light_at_stop)::INTEGER), 4) AS lights_on
FROM reading WHERE after_30 IS NOT NULL AND at_stop IS NOT NULL;
