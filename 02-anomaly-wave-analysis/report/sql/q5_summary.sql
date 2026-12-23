-- 表F: 事業 × シーズン × 部門のサマリー（集約単位）。事業×シーズン全体は Python で部門を合算する。
WITH per_sls_sum AS (
  SELECT
    bu_cd,
    bu_name,
    yrssn,
    dept_cd_name,
    sls_sum_id,
    COUNT(*) AS week_cnt,
    COUNTIF(is_intent_candidate) AS candidate_week_cnt,
    COUNTIF(is_intent_candidate AND index_direction = '上方') AS candidate_up_week_cnt,
    COUNTIF(is_intent_candidate AND index_direction = '下方') AS candidate_down_week_cnt,
    SUM(sls_qty) AS total_sls_qty,
    ANY_VALUE(candidate_near_adjusted_peak) AS candidate_near_peak,
    ANY_VALUE(peak_week_count) AS peak_week_count,
    AVG(IF(is_intent_candidate, index_deviation, NULL)) AS mean_candidate_deviation
  FROM `{table}`
  GROUP BY bu_cd, bu_name, yrssn, dept_cd_name, sls_sum_id
)
SELECT
  bu_cd,
  bu_name,
  yrssn,
  dept_cd_name,
  COUNT(*) AS sls_sum_cnt,
  COUNTIF(candidate_week_cnt > 0) AS candidate_sls_sum_cnt,
  COUNTIF(candidate_near_peak) AS candidate_near_peak_sls_sum_cnt,
  COUNTIF(candidate_up_week_cnt > 0) AS up_sls_sum_cnt,
  COUNTIF(candidate_down_week_cnt > 0) AS down_sls_sum_cnt,
  COUNTIF(candidate_up_week_cnt > 0 AND candidate_down_week_cnt > 0) AS both_sls_sum_cnt,
  COUNTIF(peak_week_count > 1) AS multi_peak_sls_sum_cnt,
  SUM(candidate_week_cnt) AS candidate_week_cnt,
  SUM(week_cnt) AS total_week_cnt,
  SUM(total_sls_qty) AS total_sls_qty,
  SUM(IF(candidate_week_cnt > 0, total_sls_qty, 0)) AS candidate_sls_qty,
  APPROX_QUANTILES(IF(candidate_week_cnt > 0, mean_candidate_deviation, NULL), 100 IGNORE NULLS)[SAFE_OFFSET(50)]
    AS median_candidate_deviation
FROM per_sls_sum
GROUP BY bu_cd, bu_name, yrssn, dept_cd_name
ORDER BY bu_cd, yrssn, dept_cd_name
