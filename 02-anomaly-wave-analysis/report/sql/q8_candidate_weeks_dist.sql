-- 図8: 意思入れ候補のある集約の、候補週数の分布。候補が1週だけの集約と、長く続く集約を区別する。
-- 全事業の行(bu_name='全事業')を含む。
WITH per_sls_sum AS (
  SELECT
    bu_cd,
    bu_name,
    yrssn,
    sls_sum_id,
    COUNTIF(is_intent_candidate) AS candidate_week_cnt
  FROM `{table}`
  GROUP BY bu_cd, bu_name, yrssn, sls_sum_id
  HAVING candidate_week_cnt > 0
),
bucketed AS (
  SELECT
    *,
    CASE
      WHEN candidate_week_cnt = 1 THEN '1週'
      WHEN candidate_week_cnt = 2 THEN '2週'
      WHEN candidate_week_cnt <= 4 THEN '3-4週'
      ELSE '5週以上'
    END AS candidate_weeks_bucket
  FROM per_sls_sum
),
all_bu AS (
  SELECT * FROM bucketed
  UNION ALL
  SELECT '99' AS bu_cd, '全事業' AS bu_name, * EXCEPT (bu_cd, bu_name) FROM bucketed
)
SELECT
  bu_cd,
  bu_name,
  yrssn,
  candidate_weeks_bucket,
  COUNT(*) AS candidate_sls_sum_cnt
FROM all_bu
GROUP BY bu_cd, bu_name, yrssn, candidate_weeks_bucket
ORDER BY bu_cd, yrssn, candidate_weeks_bucket
