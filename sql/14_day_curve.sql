-- 一个区一天的曲线，10 分钟一个点：空调功率取平均，温度读数取中位数。网页点开一个区时看的就是它。
SELECT area, (date_diff('minute', $day::DATE::TIMESTAMP, ts) // 10)::INTEGER AS slot,
       round(avg(ac_kw)::DOUBLE, 1) AS kw, round(median(temp)::DOUBLE, 1) AS temp
FROM area_minute WHERE ts >= $day::DATE AND ts < $day::DATE + INTERVAL 1 DAY
GROUP BY area, slot ORDER BY area, slot;
