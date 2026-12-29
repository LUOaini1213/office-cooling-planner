-- 每个区的空调用了多少电，其中晚上 10 点到早上 5 点用了多少，各占全楼空调用电的几成。每一天都算，包括周末。
SELECT area, round(sum(ac_kw)::DOUBLE / 60, 0) AS kwh,
       round((sum(sum(ac_kw)) OVER ())::DOUBLE / 60, 0) AS building_kwh,
       round((sum(ac_kw) / sum(sum(ac_kw)) OVER ())::DOUBLE, 4) AS share,
       round(coalesce(sum(ac_kw) FILTER (ts::TIME >= TIME '22:00' OR ts::TIME < TIME '05:00'), 0)::DOUBLE / 60, 0) AS night_kwh
FROM area_minute
WHERE ac_kw IS NOT NULL AND ts >= $first_day::DATE AND ts < $last_day::DATE + INTERVAL 1 DAY
GROUP BY area ORDER BY kwh DESC, area;
