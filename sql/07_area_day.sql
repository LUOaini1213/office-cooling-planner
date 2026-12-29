-- 每个区每个工作日一行：核心钟点里（9:00 到 11:29、13:30 到 16:29，避开开机和午休）空调开着的分钟，
-- 有多少压缩机停着，有多少读数低于 24 度。开着不到 200 分钟的日子不算。
SELECT a.area, a.ts::DATE AS day, count(*)::INTEGER AS on_minutes,
       (count(*) FILTER (u.kw < m.comp_kw))::INTEGER AS paused_minutes,
       count(a.temp)::INTEGER AS readings,
       (count(*) FILTER (a.temp < 24))::INTEGER AS below_24,
       (count(*) FILTER (a.temp < 22))::INTEGER AS below_22,
       round(median(a.temp)::DOUBLE, 2) AS median_temp
FROM unit_minute u JOIN main_unit m USING (area, unit) JOIN area_minute a ON a.area = u.area AND a.ts = u.ts
WHERE u.kw >= m.off_kw AND isodow(u.ts) <= 5
  AND u.ts >= $first_day::DATE AND u.ts < $last_day::DATE + INTERVAL 1 DAY
  AND (u.ts::TIME BETWEEN TIME '09:00' AND TIME '11:29' OR u.ts::TIME BETWEEN TIME '13:30' AND TIME '16:29')
GROUP BY a.area, day HAVING count(*) >= 200 ORDER BY a.area, day;
