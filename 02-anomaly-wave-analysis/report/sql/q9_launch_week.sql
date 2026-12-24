-- 図1i・1j。評価期間内で観測された販売集約×週のみ。販売開始前は負の週。
WITH dated AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sls_sum_id,
        sls_qty,
        adjst_val,
        is_adjusted,
        reason,
        DATE_DIFF(
            sales_week,
            IFNULL(eligible_min_sale_st_date, ERROR('対象単品の販売開始日が欠損しています')),
            WEEK(MONDAY)
        ) AS weeks_from_start
    FROM `{table}`
),

measured AS (
    SELECT
        *,
        PERCENTILE_CONT(IF(is_adjusted, CAST(adjst_val AS FLOAT64), NULL), 0.5)
            OVER (PARTITION BY bu_cd, yrssn, weeks_from_start) AS adjusted_median
    FROM dated
)

SELECT
    bu_cd,
    bu_name,
    yrssn,
    weeks_from_start,
    COUNTIF(reason = '限定・売変') AS promo_week_cnt,
    COUNTIF(reason = '通常範囲') AS normal_week_cnt,
    COUNTIF(reason = '同値3週以上連続') AS flat_week_cnt,
    COUNTIF(reason = '計画数量ゼロ') AS zero_week_cnt,
    COUNT(*) AS sls_sum_cnt,
    COUNTIF(is_adjusted) AS adjusted_count,
    COUNTIF(is_adjusted AND adjst_val >= 1.1) AS up_count,
    COUNTIF(is_adjusted AND adjst_val <= 0.9) AS down_count,
    SUM(IF(is_adjusted, sls_qty, 0)) AS adjusted_plan_qty_sum,
    AVG(IF(is_adjusted, adjst_val, NULL)) AS adjusted_mean,
    SAFE_DIVIDE(
        SUM(IF(is_adjusted, adjst_val * sls_qty, 0)),
        SUM(IF(is_adjusted, sls_qty, 0))
    ) AS adjusted_weighted,
    MAX(adjusted_median) AS adjusted_median
FROM measured
GROUP BY bu_cd, bu_name, yrssn, weeks_from_start
ORDER BY bu_cd, yrssn, weeks_from_start
