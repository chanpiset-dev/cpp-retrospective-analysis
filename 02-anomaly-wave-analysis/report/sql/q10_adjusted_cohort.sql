-- 図1k・1l。事業×シーズン×販売集約で対象を決め、意思入れなしの週も含める。
WITH flagged AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sls_sum_id,
        sales_week,
        adjst_val,
        sls_qty,
        is_adjusted,
        DATE_DIFF(sales_week, eligible_min_sale_st_date, WEEK(MONDAY)) AS offset_week,
        LOGICAL_OR(is_adjusted) OVER (PARTITION BY bu_cd, yrssn, sls_sum_id) AS in_cohort
    FROM `{table}`
),

aligned AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sls_sum_id,
        is_adjusted,
        IF(by_launch, NULL, sales_week) AS sales_week,
        IF(by_launch, offset_week, NULL) AS weeks_from_start,
        IF(in_cohort, sls_qty, NULL) AS qty,
        IF(in_cohort, CAST(adjst_val AS FLOAT64), NULL) AS idx,
        in_cohort
    FROM flagged
    CROSS JOIN UNNEST([FALSE, TRUE]) AS by_launch
),

measured AS (
    SELECT
        *,
        PERCENTILE_CONT(idx, 0.5) OVER (
            PARTITION BY bu_cd, yrssn, sales_week, weeks_from_start
        ) AS p50
    FROM aligned
)

SELECT
    bu_cd,
    bu_name,
    yrssn,
    sales_week,
    weeks_from_start,
    COUNT(DISTINCT IF(in_cohort, sls_sum_id, NULL)) AS cohort_count,
    COUNT(DISTINCT IF(is_adjusted, sls_sum_id, NULL)) AS adjusted_count,
    SUM(qty) AS cohort_plan_qty_sum,
    AVG(idx) AS cohort_mean,
    SAFE_DIVIDE(SUM(qty * idx), SUM(qty)) AS cohort_weighted,
    MAX(p50) AS cohort_median
FROM measured
GROUP BY bu_cd, bu_name, yrssn, sales_week, weeks_from_start
ORDER BY bu_cd, yrssn, sales_week, weeks_from_start
