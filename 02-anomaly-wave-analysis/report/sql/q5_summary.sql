-- 表F: 事業 × シーズン × 部門のサマリー（集約単位）。事業×シーズン全体は Python で部門を合算する。
WITH per_sls_sum AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        dept_cd_name,
        sls_sum_id,
        COUNT(*) AS week_cnt,
        COUNTIF(is_adjusted) AS adjusted_week_count,
        COUNTIF(is_adjusted AND index_direction = '上方') AS adjusted_up_week_cnt,
        COUNTIF(is_adjusted AND index_direction = '下方') AS adjusted_down_week_cnt,
        SUM(sls_qty) AS total_plan_qty,
        ANY_VALUE(is_adjusted_near_peak) AS adjusted_near_peak,
        ANY_VALUE(peak_week_count) AS peak_week_count,
        AVG(IF(is_adjusted, index_deviation, NULL)) AS mean_adjusted_deviation
    FROM `{table}`
    GROUP BY bu_cd, bu_name, yrssn, dept_cd_name, sls_sum_id
)

SELECT
    bu_cd,
    bu_name,
    yrssn,
    dept_cd_name,
    COUNT(*) AS sls_sum_cnt,
    COUNTIF(adjusted_week_count > 0) AS adjusted_count,
    COUNTIF(adjusted_near_peak) AS adjusted_near_peak_sls_sum_cnt,
    COUNTIF(adjusted_up_week_cnt > 0) AS up_sls_sum_cnt,
    COUNTIF(adjusted_down_week_cnt > 0) AS down_sls_sum_cnt,
    COUNTIF(adjusted_up_week_cnt > 0 AND adjusted_down_week_cnt > 0) AS both_sls_sum_cnt,
    COUNTIF(peak_week_count > 1) AS multi_peak_sls_sum_cnt,
    SUM(adjusted_week_count) AS adjusted_week_count,
    SUM(week_cnt) AS plan_week_count,
    SUM(total_plan_qty) AS total_plan_qty,
    SUM(IF(adjusted_week_count > 0, total_plan_qty, 0)) AS adjusted_plan_qty,
    APPROX_QUANTILES(IF(adjusted_week_count > 0, mean_adjusted_deviation, NULL), 100 IGNORE NULLS)[
        SAFE_OFFSET(50)
    ]
        AS median_adjusted_deviation
FROM per_sls_sum
GROUP BY bu_cd, bu_name, yrssn, dept_cd_name
ORDER BY bu_cd, yrssn, dept_cd_name
