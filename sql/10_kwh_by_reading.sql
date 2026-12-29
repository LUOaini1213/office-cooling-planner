-- 空调用的电，有多少是在读数已经低于 24 度、22 度的时候用的。只算有读数的分钟，不算 5 楼 1 区。
SELECT count(DISTINCT area)::INTEGER AS areas, round(sum(ac_kw)::DOUBLE / 60, 0) AS kwh,
       round((sum(ac_kw) FILTER (temp < 24) / sum(ac_kw))::DOUBLE, 4) AS share_below_24,
       round((sum(ac_kw) FILTER (temp < 22) / sum(ac_kw))::DOUBLE, 4) AS share_below_22
FROM area_minute
WHERE temp IS NOT NULL AND ac_kw IS NOT NULL AND area <> '5楼1区'
  AND ts >= $first_day::DATE AND ts < $last_day::DATE + INTERVAL 1 DAY;
