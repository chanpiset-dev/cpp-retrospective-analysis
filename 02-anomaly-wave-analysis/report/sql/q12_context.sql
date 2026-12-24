-- 図9・11。現行判定を保持。限定・売変は判定順によらず元の条件で判別する。
WITH lagged AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sales_week,
        sls_qty,
        adjst_val,
        index_band,
        weeks_from_peak,
        is_adjusted,
        reason,
        IF(COALESCE(prom_perd, 0) > 0 OR COALESCE(mkdn_rtio, 0) > 0, 1, 0) AS promo,
        LAG(sls_qty) OVER w AS prev_qty,
        LAG(sales_week) OVER w AS prev_week
    FROM `{table}`
    WINDOW w AS (
        PARTITION BY bu_cd, yrssn, snapshot_week, sls_sum_id
        ORDER BY sales_week
    )
),

labeled AS (
    SELECT
        *,
        -- 限定・売変は現行の除外条件の最後。先行3条件を通過したものだけを追加する。
        is_adjusted OR reason = '限定・売変' AS supplementary,
        CASE
            WHEN prev_week IS NULL OR DATE_DIFF(sales_week, prev_week, DAY) != 7 THEN 7
            WHEN prev_qty <= 0 THEN 6
            WHEN sls_qty <= 0 THEN 5
            WHEN sls_qty <= prev_qty * 0.70 THEN 0
            WHEN sls_qty < prev_qty * 0.95 THEN 1
            WHEN sls_qty <= prev_qty * 1.05 THEN 2
            WHEN sls_qty < prev_qty * 1.30 THEN 3
            ELSE 4
        END AS phase
    FROM lagged
),

expanded AS (
    SELECT
        IF(combined, '99', bu_cd) AS bu_cd,
        IF(combined, '全事業', bu_name) AS bu_name,
        yrssn,
        view_id,
        CASE
            WHEN view_id = 3 THEN phase
            WHEN view_id = 2 THEN weeks_from_peak
            ELSE 0
        END AS pos,
        IF(view_id = 3, -1, promo) AS flag,
        IF(view_id IN (0, 3), index_band, 'all') AS band,
        is_adjusted,
        supplementary,
        adjst_val
    FROM labeled
    CROSS JOIN UNNEST([FALSE, TRUE]) AS combined
    CROSS JOIN UNNEST([0, 1, 2, 3]) AS view_id
    WHERE (view_id IN (0, 1) AND sls_qty > 0)
        OR (view_id = 2 AND ABS(weeks_from_peak) <= 8)
        OR view_id = 3
),

measured AS (
    SELECT
        *,
        IF(view_id = 3, is_adjusted, supplementary) AS hit,
        PERCENTILE_CONT(IF(view_id = 1 AND supplementary, CAST(adjst_val AS FLOAT64), NULL), 0.5)
            OVER (PARTITION BY bu_cd, yrssn, view_id, flag) AS med
    FROM expanded
)

SELECT
    bu_cd,
    bu_name,
    yrssn,
    view_id,
    pos,
    flag,
    band,
    COUNT(*) AS n,
    COUNTIF(is_adjusted) AS current_n,
    COUNTIF(adjst_val <= 0.9 OR adjst_val >= 1.1) AS outside_n,
    COUNTIF(hit) AS hits,
    COUNTIF(hit AND adjst_val >= 1.1) AS up_n,
    COUNTIF(hit AND adjst_val <= 0.9) AS down_n,
    COUNTIF(hit AND adjst_val >= 5) AS high_n,
    COUNTIF(hit AND adjst_val >= 100) AS extreme_n,
    MAX(med) AS median_idx
FROM measured
GROUP BY bu_cd, bu_name, yrssn, view_id, pos, flag, band
