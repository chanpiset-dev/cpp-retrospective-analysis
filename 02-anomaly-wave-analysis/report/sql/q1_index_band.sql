-- 指数区分は中間テーブルで統一。欠損時は誤った区分や方向を表示せず再確認する。
-- 図1a〜1h: 事業 × シーズン × 週 × adjst_val区分の販売集約数（0件のセルも出力）
-- adjusted_count: 判定区分が「意思入れあり」の集約数（図1d用）
-- *_sls_qty_sum: 補正後計画数量(sls_qty)の合計。数量ベースの割合（図1b/1e）用。
WITH base AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sales_week,
        sls_sum_id,
        is_adjusted,
        sls_qty,
        adjst_val,
        -- 図1h。指数帯に分ける前に、その週の意思入れあり集約の中央値を求める。
        PERCENTILE_CONT(IF(is_adjusted, CAST(adjst_val AS FLOAT64), NULL), 0.5)
            OVER (PARTITION BY bu_cd, yrssn, sales_week) AS adjusted_median,
        IFNULL(index_band, ERROR('adjst_val が欠損しています。対象週を確認してください')) AS index_band
    FROM `{table}`
),

total_per_group AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sales_week,
        MAX(adjusted_median) AS adjusted_median,
        COUNT(DISTINCT sls_sum_id) AS total_sls_sum_cnt,
        COUNT(DISTINCT IF(is_adjusted, sls_sum_id, NULL)) AS total_adjusted_count,
        SUM(sls_qty) AS total_plan_qty_sum,
        SUM(IF(is_adjusted, sls_qty, 0)) AS total_adjusted_plan_qty_sum
    FROM base
    GROUP BY bu_cd, bu_name, yrssn, sales_week
),

bands AS (
    SELECT *
    FROM UNNEST([
            STRUCT('<0.5' AS index_band, 1 AS band_order),
            ('0.5-0.7', 2), ('[0.7,0.9]', 3), ('(0.9,1.1)', 4),
            ('1.1-1.3', 5), ('1.3-1.5', 6), ('1.5-2', 7), ('2-3', 8), ('3-5', 9), ('>=5', 10)
        ])
),

grid AS (
    SELECT
        t.*,
        b.index_band,
        b.band_order
    FROM total_per_group AS t CROSS JOIN bands AS b
)

SELECT
    g.bu_cd,
    g.bu_name,
    g.yrssn,
    g.sales_week,
    g.index_band,
    g.band_order,
    MAX(g.adjusted_median) AS adjusted_median,
    COUNT(DISTINCT x.sls_sum_id) AS sls_sum_cnt,
    COUNT(DISTINCT IF(x.is_adjusted, x.sls_sum_id, NULL)) AS adjusted_count,
    IFNULL(SUM(x.sls_qty), 0) AS sls_qty_sum,
    IFNULL(SUM(IF(x.is_adjusted, x.sls_qty, 0)), 0) AS adjusted_plan_qty_sum,
    -- 図1g・1hの分子。区分代表値を使わず、元の指数から計算する。
    COALESCE(SUM(x.adjst_val), 0) AS index_sum,
    COALESCE(SUM(IF(x.is_adjusted, x.adjst_val, 0)), 0) AS adjusted_index_sum,
    COALESCE(SUM(x.sls_qty * x.adjst_val), 0) AS qty_index_sum,
    COALESCE(SUM(IF(x.is_adjusted, x.sls_qty * x.adjst_val, 0)), 0) AS adjusted_qty_index_sum,
    g.total_sls_sum_cnt,
    g.total_adjusted_count,
    g.total_plan_qty_sum,
    g.total_adjusted_plan_qty_sum
FROM grid AS g
LEFT JOIN base AS x
    ON x.bu_cd = g.bu_cd
        AND x.yrssn = g.yrssn
        AND x.sales_week = g.sales_week
        AND x.index_band = g.index_band
GROUP BY
    g.bu_cd,
    g.bu_name,
    g.yrssn,
    g.sales_week,
    g.index_band,
    g.band_order,
    g.total_sls_sum_cnt,
    g.total_adjusted_count,
    g.total_plan_qty_sum,
    g.total_adjusted_plan_qty_sum
ORDER BY g.bu_cd, g.yrssn, g.sales_week, g.band_order
