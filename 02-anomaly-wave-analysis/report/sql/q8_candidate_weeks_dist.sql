-- 図8: 意思入れあり集約の調整週数分布。連続性は問わない。
-- 全事業の行(bu_name='全事業')を含む。
WITH per_sls_sum AS (
  SELECT
    bu_cd,
    bu_name,
    yrssn,
    sls_sum_id,
    COUNTIF(is_adjusted) AS adjusted_week_count
  FROM `{table}`
  GROUP BY bu_cd, bu_name, yrssn, sls_sum_id
  HAVING adjusted_week_count > 0
),
bucketed AS (
  SELECT
    *,
    CASE
      WHEN adjusted_week_count = 1 THEN '1週'
      WHEN adjusted_week_count = 2 THEN '2週'
      WHEN adjusted_week_count <= 4 THEN '3-4週'
      ELSE '5週以上'
    END AS adjusted_weeks_bucket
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
  adjusted_weeks_bucket,
  COUNT(*) AS adjusted_count
FROM all_bu
GROUP BY bu_cd, bu_name, yrssn, adjusted_weeks_bucket
ORDER BY bu_cd, yrssn, adjusted_weeks_bucket
