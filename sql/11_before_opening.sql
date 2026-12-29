-- 温度计之间对不对得上：工作日早上 5 点到 5 点半，空调关着，各区的读数应该差不多。
SELECT area, count(*)::INTEGER AS mornings, round(median(reading), 1) AS usual,
       round(quantile_cont(reading, 0.1), 1) AS low, round(quantile_cont(reading, 0.9), 1) AS high
FROM (
    SELECT a.area, a.ts::DATE AS day, median(a.temp)::DOUBLE AS reading
    FROM area_minute a JOIN main_unit m USING (area) JOIN unit_minute u ON u.area = a.area AND u.unit = m.unit AND u.ts = a.ts
    WHERE a.ts::TIME BETWEEN TIME '05:00' AND TIME '05:29' AND isodow(a.ts) <= 5 AND a.temp IS NOT NULL
      AND a.ts >= $first_day::DATE AND a.ts < $last_day::DATE + INTERVAL 1 DAY
    GROUP BY a.area, day HAVING max(u.kw - m.off_kw) < 0
)
GROUP BY area ORDER BY area;
