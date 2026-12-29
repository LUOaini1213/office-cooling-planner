-- 每个区的空调用了多少电，占全楼几成；其中晚上 10 点到早上 5 点用了多少。每一天都算，包括周末。
-- night_kw 和 office_kw：夜里和工作日上班时间（8 点到 17 点）平均每分钟的功率，用来看是不是反着开。
SELECT area, round(sum(ac_kw)::DOUBLE / 60, 0) AS kwh,
       round((sum(sum(ac_kw)) OVER ())::DOUBLE / 60, 0) AS building_kwh,
       round((sum(ac_kw) / sum(sum(ac_kw)) OVER ())::DOUBLE, 4) AS share,
       round(coalesce(sum(ac_kw) FILTER (ts::TIME >= TIME '22:00' OR ts::TIME < TIME '05:00'), 0)::DOUBLE / 60, 0) AS night_kwh,
       round((avg(ac_kw) FILTER (ts::TIME >= TIME '22:00' OR ts::TIME < TIME '05:00'))::DOUBLE, 1) AS night_kw,
       round((avg(ac_kw) FILTER (isodow(ts) <= 5 AND ts::TIME >= TIME '08:00' AND ts::TIME < TIME '17:00'))::DOUBLE, 1) AS office_kw
FROM area_minute
WHERE ac_kw IS NOT NULL AND ts >= $first_day::DATE AND ts < $last_day::DATE + INTERVAL 1 DAY
GROUP BY area ORDER BY kwh DESC, area;
