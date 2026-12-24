-- 期間は独立に選択。全期間は販売開始前を含む。事業をまたぐ同一IDは別集約。
WITH dated AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sls_sum_id,
        sls_qty,
        adjst_val,
        is_adjusted,
        COALESCE(prom_perd, 0) > 0 OR COALESCE(mkdn_rtio, 0) > 0 AS promo,
        DATE_DIFF(sales_week, eligible_min_sale_st_date, WEEK(MONDAY)) AS start_w,
        weeks_from_peak
    FROM `{table}`
),

expanded AS (
    SELECT
        IF(combined, '99', bu_cd) AS bu_cd,
        IF(combined, '全事業', bu_name) AS bu_name,
        yrssn,
        TO_JSON_STRING(STRUCT(bu_cd, sls_sum_id)) AS item_key,
        period_id,
        is_adjusted,
        promo,
        sls_qty,
        IF(is_adjusted, CAST(adjst_val AS FLOAT64), NULL) AS idx
    FROM dated
    CROSS JOIN UNNEST([FALSE, TRUE]) AS combined
    CROSS JOIN UNNEST([0, 1, 2]) AS period_id
    WHERE period_id = 0
        OR (period_id = 1 AND start_w BETWEEN 0 AND 3)
        OR (period_id = 2 AND ABS(weeks_from_peak) <= 2)
),

measured AS (
    SELECT
        *,
        PERCENTILE_CONT(idx, 0.5) OVER (PARTITION BY bu_cd, yrssn, period_id) AS med
    FROM expanded
)

SELECT
    bu_cd,
    bu_name,
    yrssn,
    period_id,
    COUNT(DISTINCT item_key) AS items,
    COUNT(DISTINCT IF(is_adjusted, item_key, NULL)) AS adjusted_items,
    COUNT(*) AS weeks,
    COUNTIF(is_adjusted) AS adjusted,
    COUNTIF(COALESCE(idx >= 1.1, FALSE)) AS up_n,
    COUNTIF(COALESCE(idx <= 0.9, FALSE)) AS down_n,
    COUNTIF(COALESCE(idx >= 5, FALSE)) AS high_n,
    COUNTIF(COALESCE(idx >= 100, FALSE)) AS extreme_n,
    MAX(med) AS median_idx,
    COUNTIF(promo) AS promo_n,
    COUNTIF(NOT promo AND sls_qty != 0) AS eligible_n,
    COUNTIF(NOT promo AND sls_qty != 0 AND is_adjusted) AS eligible_adjusted
FROM measured
GROUP BY bu_cd, bu_name, yrssn, period_id
ORDER BY yrssn, bu_cd, period_id
