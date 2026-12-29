-- 每个区每周工作日的空调用电（千瓦时每天）。算试点要多大才看得出来时用。
-- 一天要有 1,400 分钟以上的读数、而且主机转过 200 分钟以上才算工作日；一周至少 3 天。
SELECT area, date_trunc('week', day)::DATE AS week, count(*)::INTEGER AS days, round(avg(kwh)::DOUBLE, 2) AS kwh_per_day
FROM (
    SELECT area, ts::DATE AS day, sum(ac_kw) / 60 AS kwh FROM area_minute
    WHERE ac_kw IS NOT NULL AND isodow(ts) <= 5 AND ts >= $first_day::DATE AND ts < $last_day::DATE + INTERVAL 1 DAY
    GROUP BY area, day HAVING count(*) >= 1400
)
SEMI JOIN (SELECT area, first_ts::DATE AS day FROM run WHERE is_on GROUP BY area, day HAVING sum(minutes) >= 200) USING (area, day)
GROUP BY area, week HAVING count(*) >= 3 ORDER BY area, week;
