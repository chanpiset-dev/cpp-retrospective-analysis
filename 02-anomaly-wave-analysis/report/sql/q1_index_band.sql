-- adjst_val区分は中間テーブルのindex_bandを使わず、ここで adjst_val から再計算する（>=1.5を細分、中間テーブルの作り直しは不要）。
-- 図1/図1b: 事業 × シーズン × 週 × adjst_val区分の販売集約数（0件のセルも出力）
-- candidate_sls_sum_cnt: 判定区分が「意思入れ候補」の集約数（図1b用）
-- *_sls_qty_sum: 補正後計画数量(sls_qty)の合計。数量ベースの割合（図1q/1bq）用。
WITH base AS (
  SELECT
    bu_cd, bu_name, yrssn, sales_week, sls_sum_id, reason, sls_qty,
    CASE
      WHEN adjst_val IS NULL THEN '欠損'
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
    END AS index_band
  FROM `{table}`
),
total_per_group AS (
  SELECT
    bu_cd, bu_name, yrssn, sales_week,
    COUNT(DISTINCT sls_sum_id) AS total_sls_sum_cnt,
    COUNT(DISTINCT IF(reason = '意思入れ候補', sls_sum_id, NULL)) AS total_candidate_sls_sum_cnt,
    SUM(sls_qty) AS total_sls_qty_sum,
    SUM(IF(reason = '意思入れ候補', sls_qty, 0)) AS total_candidate_sls_qty_sum
  FROM base
  GROUP BY bu_cd, bu_name, yrssn, sales_week
),
bands AS (
  SELECT * FROM UNNEST([
    STRUCT('<0.5' AS index_band, 1 AS band_order),
    ('0.5-0.7', 2), ('0.7-0.9', 3), ('0.9-1.1', 4),
    ('1.1-1.3', 5), ('1.3-1.5', 6), ('1.5-2', 7), ('2-3', 8), ('3-5', 9), ('>=5', 10), ('欠損', 11)
  ])
),
grid AS (
  SELECT t.*, b.index_band, b.band_order
  FROM total_per_group AS t CROSS JOIN bands AS b
)
SELECT
  g.bu_cd,
  g.bu_name,
  g.yrssn,
  g.sales_week,
  g.index_band,
  g.band_order,
  COUNT(DISTINCT x.sls_sum_id) AS sls_sum_cnt,
  COUNT(DISTINCT IF(x.reason = '意思入れ候補', x.sls_sum_id, NULL)) AS candidate_sls_sum_cnt,
  IFNULL(SUM(x.sls_qty), 0) AS sls_qty_sum,
  IFNULL(SUM(IF(x.reason = '意思入れ候補', x.sls_qty, 0)), 0) AS candidate_sls_qty_sum,
  g.total_sls_sum_cnt,
  g.total_candidate_sls_sum_cnt,
  g.total_sls_qty_sum,
  g.total_candidate_sls_qty_sum
FROM grid AS g
LEFT JOIN base AS x
  ON x.bu_cd = g.bu_cd
 AND x.yrssn = g.yrssn
 AND x.sales_week = g.sales_week
 AND x.index_band = g.index_band
GROUP BY g.bu_cd, g.bu_name, g.yrssn, g.sales_week, g.index_band, g.band_order, g.total_sls_sum_cnt, g.total_candidate_sls_sum_cnt, g.total_sls_qty_sum, g.total_candidate_sls_qty_sum
ORDER BY g.bu_cd, g.yrssn, g.sales_week, g.band_order
