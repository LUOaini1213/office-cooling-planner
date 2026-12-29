-- 开得太冷的名单，两个互相独立的迹象：
--   读数低：一天里八成以上的时间读数低于 24 度，算这天冷；八成以上的日子都冷，算有这个迹象。
--   几乎不停：一天里压缩机停着的时间不到 5%，算这天没停；三分之二以上的日子没停，算有这个迹象。
WITH day_sign AS (
    SELECT area, day, median_temp,
           CASE WHEN readings >= 150 THEN below_24 >= 0.8 * readings END AS cold_day,
           paused_minutes <= 0.05 * on_minutes AS nonstop_day
    FROM area_day WHERE day BETWEEN $first_day::DATE AND $last_day::DATE
), share AS (
    SELECT area, count(*)::INTEGER AS days, count(cold_day)::INTEGER AS days_with_reading,
           round(avg(cold_day::INTEGER), 3) AS cold_share, round(avg(nonstop_day::INTEGER), 3) AS nonstop_share,
           round(median(median_temp), 1) AS usual_reading
    FROM day_sign GROUP BY area
)
SELECT *, cold_share >= 0.8 AS sign_reading, nonstop_share >= 2.0 / 3 AS sign_nonstop,
       CASE WHEN days_with_reading < 20 THEN '读数太少，不判'
            WHEN cold_share >= 0.8 AND nonstop_share >= 2.0 / 3 THEN '建议调高'
            WHEN cold_share >= 0.8 OR nonstop_share >= 2.0 / 3 THEN '先去看一眼'
            ELSE '不动' END AS advice
FROM share ORDER BY advice, usual_reading, area;
