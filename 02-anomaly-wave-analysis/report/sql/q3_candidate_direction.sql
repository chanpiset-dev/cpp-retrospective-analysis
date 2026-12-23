-- 図3: 意思入れ候補週のadjst_val区分別の件数（週単位）とadjst_valの分位
-- 件数の単位は「集約×週」。同じ集約が複数週で候補になれば複数回数える。
-- 全事業の行(bu_name='全事業')は、事業別の中央値を合算せず全事業の候補週から直接分位を計算する。
WITH cand AS (
  SELECT
    bu_cd,
    bu_name,
    yrssn,
    sls_sum_id,
    adjst_val,
    index_direction,
    CASE
      WHEN adjst_val < 0.5 THEN '<0.5'
      WHEN adjst_val < 0.7 THEN '0.5-0.7'
      WHEN adjst_val < 0.9 THEN '0.7-0.9'
      WHEN adjst_val < 1.1 THEN '0.9-1.1'
      WHEN adjst_val < 1.3 THEN '1.1-1.3'
      WHEN adjst_val < 1.5 THEN '1.3-1.5'
      WHEN adjst_val < 2 THEN '1.5-2'
      WHEN adjst_val < 3 THEN '2-3'
      WHEN adjst_val < 5 THEN '3-5'
      ELSE '>=5'
    END AS adjst_band
  FROM `{table}`
  WHERE is_intent_candidate
),
all_bu AS (
  SELECT * FROM cand
  UNION ALL
  SELECT '99' AS bu_cd, '全事業' AS bu_name, * EXCEPT (bu_cd, bu_name) FROM cand
)
SELECT
  bu_cd,
  bu_name,
  yrssn,
  index_direction,
  adjst_band,
  COUNT(*) AS candidate_week_cnt,
  COUNT(DISTINCT sls_sum_id) AS candidate_sls_sum_cnt,
  APPROX_QUANTILES(adjst_val, 100)[SAFE_OFFSET(25)] AS adjst_p25,
  APPROX_QUANTILES(adjst_val, 100)[SAFE_OFFSET(50)] AS adjst_p50,
  APPROX_QUANTILES(adjst_val, 100)[SAFE_OFFSET(75)] AS adjst_p75
FROM all_bu
GROUP BY bu_cd, bu_name, yrssn, index_direction, adjst_band
ORDER BY bu_cd, yrssn, index_direction, adjst_band
