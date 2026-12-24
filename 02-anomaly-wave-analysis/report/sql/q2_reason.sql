-- 図2: 事業 × シーズン × 週 × 判定区分の販売集約数（0件のセルも出力）
WITH base AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sales_week,
        sls_sum_id,
        reason
    FROM `{table}`
),

total_per_group AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sales_week,
        COUNT(DISTINCT sls_sum_id) AS total_sls_sum_cnt
    FROM base
    GROUP BY bu_cd, bu_name, yrssn, sales_week
),

reasons AS (
    SELECT *
    FROM UNNEST([
            STRUCT('通常範囲' AS reason, 1 AS reason_order),
            ('同値3週以上連続', 2), ('限定・売変', 3), ('意思入れあり', 4), ('計画数量ゼロ', 5)
        ])
),

grid AS (
    SELECT
        t.*,
        r.reason,
        r.reason_order
    FROM total_per_group AS t CROSS JOIN reasons AS r
)

SELECT
    g.bu_cd,
    g.bu_name,
    g.yrssn,
    g.sales_week,
    g.reason,
    g.reason_order,
    COUNT(DISTINCT x.sls_sum_id) AS sls_sum_cnt,
    g.total_sls_sum_cnt
FROM grid AS g
LEFT JOIN base AS x
    ON x.bu_cd = g.bu_cd
        AND x.yrssn = g.yrssn
        AND x.sales_week = g.sales_week
        AND x.reason = g.reason
GROUP BY g.bu_cd, g.bu_name, g.yrssn, g.sales_week, g.reason, g.reason_order, g.total_sls_sum_cnt
ORDER BY g.bu_cd, g.yrssn, g.sales_week, g.reason_order
