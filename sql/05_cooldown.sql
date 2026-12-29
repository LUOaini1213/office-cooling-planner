-- 每次开机，降到 25 度（和 26 度）要几分钟，以及做决定时能知道什么。
-- start_event 里的 info_ts：做决定时最晚能看到的那一分钟（早上是 6 点半，午休是重开前 15 分钟）。
-- 读数会跳，所以“某一刻的读数”取到那一刻为止 5 分钟的中位数。999 表示 60 分钟还没降到。
WITH around AS (
    SELECT e.kind, e.area, e.start_ts, e.off_minutes, e.comp_after, m.temp, m.rh, m.lux,
           date_diff('minute', e.start_ts, m.ts) AS k, date_diff('minute', e.info_ts, m.ts) AS j
    FROM start_event e LEFT JOIN area_minute m
      ON m.area = e.area AND m.temp IS NOT NULL
     AND m.ts BETWEEN least(e.info_ts, e.start_ts) - INTERVAL 4 MINUTE AND e.start_ts + INTERVAL 60 MINUTE
)
SELECT kind, area, start_ts, any_value(off_minutes)::INTEGER AS off_minutes,
       any_value(comp_after)::INTEGER AS comp_after,
       round(median(temp) FILTER (j BETWEEN -4 AND 0)::DOUBLE, 2) AS temp_known,
       round(median(rh)   FILTER (j BETWEEN -4 AND 0)::DOUBLE, 2) AS rh_known,
       round(median(lux)  FILTER (j BETWEEN -4 AND 0)::DOUBLE, 1) AS lux_known,
       round(median(temp) FILTER (k BETWEEN -4 AND 0)::DOUBLE, 2) AS temp_start,
       round(median(temp) FILTER (k BETWEEN 13 AND 17)::DOUBLE, 2) AS temp_15,
       coalesce(min(k) FILTER (k >= 0 AND temp <= 25), 999)::INTEGER AS minutes_25,
       coalesce(min(k) FILTER (k >= 0 AND temp <= 26), 999)::INTEGER AS minutes_26,
       (count(*) FILTER (k BETWEEN 0 AND 60))::INTEGER AS readings
FROM around GROUP BY kind, area, start_ts ORDER BY kind, area, start_ts;
