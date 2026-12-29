-- 每个区挑一台主机，并给它定两条线。只用学的那一段数据（$learn_end 之前）。
-- 主机：这个区里用电最多的那台。
-- 关机线 off_kw：低于它算关着。一般 0.5 千瓦；2 楼 2 区的主机关着时还有 1 千瓦出头的待机，单独定 1.5。
-- 压缩机线 comp_kw：高功率（第 99 百分位）的四分之一。低于它、高于关机线，就是只有风扇在转，压缩机停着。
CREATE OR REPLACE TABLE main_unit AS
WITH unit_total AS (
    SELECT area, unit, sum(kw) / 60 AS kwh, quantile_disc(kw, 0.99) FILTER (kw >= 0.5) AS high_kw
    FROM unit_minute WHERE ts < $learn_end GROUP BY area, unit
)
SELECT area, unit, round(kwh / sum(kwh) OVER (PARTITION BY area), 4) AS share_of_area, high_kw,
       CASE WHEN area = '2楼2区' THEN 1.5 ELSE 0.5 END::DECIMAL(4,2) AS off_kw,
       (high_kw / 4)::DECIMAL(6,2) AS comp_kw
FROM unit_total
QUALIFY row_number() OVER (PARTITION BY area ORDER BY kwh DESC) = 1
ORDER BY area;
