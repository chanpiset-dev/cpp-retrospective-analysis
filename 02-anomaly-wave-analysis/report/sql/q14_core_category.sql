-- 図12。図3aと同じ3期間。事業・部門別に集計し、UT以外も全て残す。
WITH base AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        dept_cd_name,
        COALESCE(NULLIF(TRIM(core_category), ''), '未設定') AS core_category,
        sls_sum_id,
        sls_qty,
        is_adjusted,
        adjst_val,
        DATE_DIFF(sales_week, eligible_min_sale_st_date, WEEK(MONDAY)) AS start_w,
        weeks_from_peak
    FROM `{table}`
),

periods AS (
    SELECT
        *,
        0 AS period_id
    FROM base

    UNION ALL

    SELECT
        *,
        1
    FROM base
    WHERE start_w BETWEEN 0 AND 3

    UNION ALL

    SELECT
        *,
        2
    FROM base
    WHERE ABS(weeks_from_peak) <= 2
)

SELECT
    bu_cd,
    bu_name,
    yrssn,
    dept_cd_name,
    core_category,
    period_id,
    COUNT(DISTINCT sls_sum_id) AS items,
    COUNT(DISTINCT IF(is_adjusted, sls_sum_id, NULL)) AS adjusted_items,
    COUNT(*) AS weeks,
    COUNTIF(is_adjusted) AS adjusted,
    COUNTIF(is_adjusted AND adjst_val >= 1.1) AS up_n,
    COUNTIF(is_adjusted AND adjst_val <= 0.9) AS down_n,
    SUM(COALESCE(sls_qty, 0)) AS plan_qty
FROM periods
GROUP BY bu_cd, bu_name, yrssn, dept_cd_name, core_category, period_id
