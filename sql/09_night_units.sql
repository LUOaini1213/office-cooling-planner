-- 夜里还在转的机器。晚上 10 点到早上 5 点，功率不低于 0.5 千瓦的分钟满 60 个，算这一晚在转。
-- 看 $last_night 为止的 28 晚，转了 3 晚以上的列出来。这里只列事实，为什么转要去问。
WITH night AS (
    SELECT area, unit, (ts - INTERVAL 5 HOUR)::DATE AS night, count(*) FILTER (kw >= 0.5) AS on_minutes,
           sum(kw) FILTER (kw >= 0.5) / 60 AS kwh
    FROM unit_minute
    WHERE (ts::TIME >= TIME '22:00' OR ts::TIME < TIME '05:00')
      AND ts >= $last_night::DATE - INTERVAL 27 DAY + INTERVAL 22 HOUR AND ts < $last_night::DATE + INTERVAL 29 HOUR
    GROUP BY area, unit, night
)
SELECT area, unit, (count(*) FILTER (on_minutes >= 60))::INTEGER AS nights_on, count(*)::INTEGER AS nights_seen,
       round((median(on_minutes) FILTER (on_minutes >= 60) / 60)::DOUBLE, 1) AS usual_hours,
       round((avg(kwh) FILTER (on_minutes >= 60))::DOUBLE, 1) AS kwh_per_night,
       CASE WHEN area = '2楼2区' THEN '先问再关：可能是设备间' ELSE '先问再关' END AS advice
FROM night GROUP BY area, unit HAVING count(*) FILTER (on_minutes >= 60) >= 3
ORDER BY kwh_per_night * nights_on DESC, area, unit;
