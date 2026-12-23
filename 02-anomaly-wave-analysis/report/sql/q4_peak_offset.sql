-- 図4a・4bとも距離別の全対象集約×週が分母。計画数量ゼロの週も含む。
SELECT
  bu_cd,
  bu_name,
  yrssn,
  weeks_from_peak,
  COUNTIF(is_adjusted AND index_direction = '上方') AS adjusted_up_cnt,
  COUNTIF(is_adjusted AND index_direction = '下方') AS adjusted_down_cnt,
  COUNTIF(is_adjusted) AS adjusted_week_count,
  COUNTIF(NOT is_adjusted) AS unadjusted_week_count,
  COUNTIF(reason = '限定・売変') AS promo_week_cnt,
  COUNTIF(reason = '通常範囲') AS normal_week_cnt,
  COUNTIF(reason = '同値3週以上連続') AS flat_week_cnt,
  COUNTIF(reason = '計画数量ゼロ') AS zero_week_cnt,
  COUNT(*) AS plan_week_count
FROM `{table}`
WHERE weeks_from_peak IS NOT NULL
GROUP BY bu_cd, bu_name, yrssn, weeks_from_peak
ORDER BY bu_cd, yrssn, weeks_from_peak
