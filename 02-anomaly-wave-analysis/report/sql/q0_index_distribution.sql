-- 図0a〜0c。母集団は期間計画数量が正の販売集約。明細は転送しない。
WITH dated AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sls_sum_id,
        sales_week,
        adjst_val,
        sls_qty,
        is_adjusted,
        DATE_TRUNC(eligible_min_sale_st_date, WEEK(MONDAY)) AS start_week
    FROM `{table}`
),

binned AS (
    SELECT
        *,
        CASE
            WHEN adjst_val IS NULL THEN ERROR('指数欠損を確認してください')
            WHEN adjst_val < 0 THEN 0
            WHEN adjst_val < 0.5 THEN 1
            WHEN adjst_val <= 0.9 THEN 2
            WHEN adjst_val < 1 THEN 3
            WHEN adjst_val = 1 THEN 4
            WHEN adjst_val < 1.1 THEN 5
            WHEN adjst_val < 2 THEN 6
            WHEN adjst_val < 5 THEN 7
            WHEN adjst_val < 10 THEN 8
            WHEN adjst_val < 50 THEN 9
            WHEN adjst_val < 100 THEN 10
            WHEN adjst_val < 500 THEN 11
            WHEN adjst_val < 1000 THEN 12
            WHEN adjst_val < 2000 THEN 13
            WHEN adjst_val < 5000 THEN 14
            WHEN adjst_val < 10000 THEN 15
            ELSE 16
        END AS bin_id,
        DATE_DIFF(sales_week, start_week, DAY) AS days_from_start
    FROM dated
)

SELECT
    bu_cd,
    bu_name,
    yrssn,
    bin_id,
    COUNT(*) AS plan_week_count,
    COUNT(DISTINCT sls_sum_id) AS total_count,
    COUNTIF(is_adjusted) AS adjusted_week_count,
    COUNT(DISTINCT IF(is_adjusted, sls_sum_id, NULL)) AS adjusted_count,
    MAX(adjst_val) AS max_index,
    MAX(IF(is_adjusted, adjst_val, NULL)) AS adjusted_max,
    COUNTIF(sls_qty = 0) AS zero_count,
    COUNTIF(is_adjusted AND days_from_start < 0) AS pre_count,
    COUNTIF(is_adjusted AND days_from_start BETWEEN 0 AND 27) AS early_count,
    COUNTIF(is_adjusted AND days_from_start >= 28) AS later_count,
    SUM(sls_qty) AS plan_qty,
    SUM(IF(is_adjusted, sls_qty, 0)) AS adjusted_week_qty
FROM binned
GROUP BY bu_cd, bu_name, yrssn, bin_id
ORDER BY bu_cd, yrssn, bin_id
