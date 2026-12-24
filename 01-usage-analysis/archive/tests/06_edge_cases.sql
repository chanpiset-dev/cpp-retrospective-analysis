-- 独立した新規セッションで実行。実装CTEの本体を再利用した単体テスト。
CREATE TEMP TABLE plan_filtered AS
SELECT
    bu AS bu_cd,
    id AS sls_sum_id,
    snap AS if_mt_oprn_date,
    DATE_ADD(DATE '2026-06-01', INTERVAL day DAY) AS frst_dy_of_wk,
    val AS adjst_val,
    IF(id = 'ZEROQ', 0, 10) AS sls_qty,
    promo AS prom_perd,
    markdown AS mkdn_rtio,
    '26Sp' AS yrssn,
    'D1' AS dept_cd_name
FROM UNNEST([
        STRUCT(
            'BU' AS bu,
            'LOW' AS id,
            DATE '2026-06-01' AS snap,
            0 AS day,
            0.9 AS val,
            0 AS promo,
            0 AS markdown
        ),
        ('BU', 'HIGH', DATE '2026-06-01', 0, 1.1, 0, 0),
        ('BU', 'INSIDE', DATE '2026-06-01', 0, 0.9001, 0, 0),
        ('BU', 'PROMO', DATE '2026-06-01', 0, 1.2, 1, 0),
        ('BU', 'MARKDOWN', DATE '2026-06-01', 0, 1.2, 0, 1),
        ('BU', 'GAP', DATE '2026-06-01', 0, 1.2, 0, 0),
        ('BU', 'GAP', DATE '2026-06-01', 7, 1.2, 0, 0),
        ('BU', 'GAP', DATE '2026-06-01', 21, 1.2, 0, 0),
        ('BU', 'MIX', DATE '2026-06-01', 0, 1.0, 0, 0),
        ('BU', 'MIX', DATE '2026-06-01', 7, 1.2, 0, 0),
        ('BU', 'MIX', DATE '2026-06-08', 0, 1.0, 0, 0),
        ('OTHER', 'MIX', DATE '2026-06-01', 0, 1.0, 0, 0),
        ('BU', 'NULLVAL', DATE '2026-06-01', 0, CAST(NULL AS FLOAT64), 0, 0),
        ('BU', 'ZEROQ', DATE '2026-06-01', 0, 1.2, 0, 0)
    ]);
CREATE TEMP TABLE plan_lag AS
SELECT
    bu_cd,
    sls_sum_id,
    if_mt_oprn_date,
    frst_dy_of_wk,
    adjst_val,
    sls_qty,
    prom_perd,
    mkdn_rtio,
    yrssn,
    dept_cd_name,
    LAG(adjst_val) OVER w AS prev_adjst_val,
    LAG(frst_dy_of_wk) OVER w AS prev_week
FROM
    plan_filtered
WINDOW w AS (
    PARTITION BY
        bu_cd,
        sls_sum_id,
        if_mt_oprn_date
    ORDER BY
        frst_dy_of_wk
);

CREATE TEMP TABLE plan_run_id AS
SELECT
    bu_cd,
    sls_sum_id,
    if_mt_oprn_date,
    frst_dy_of_wk,
    adjst_val,
    sls_qty,
    prom_perd,
    mkdn_rtio,
    yrssn,
    dept_cd_name,
    prev_adjst_val,
    prev_week,
    SUM(
        CASE
            WHEN adjst_val = prev_adjst_val
                AND DATE_DIFF(frst_dy_of_wk, prev_week, DAY) = 7
                THEN 0
            ELSE 1
        END
    ) OVER (
        PARTITION BY
            bu_cd,
            sls_sum_id,
            if_mt_oprn_date
        ORDER BY
            frst_dy_of_wk
        ROWS UNBOUNDED PRECEDING
    ) AS run_id
FROM
    plan_lag;

CREATE TEMP TABLE plan_run_length AS
SELECT
    bu_cd,
    sls_sum_id,
    if_mt_oprn_date,
    frst_dy_of_wk,
    adjst_val,
    sls_qty,
    prom_perd,
    mkdn_rtio,
    yrssn,
    dept_cd_name,
    run_id,
    COUNT(*) OVER (
        PARTITION BY
            bu_cd,
            sls_sum_id,
            if_mt_oprn_date,
            run_id
    ) AS run_length
FROM
    plan_run_id;

CREATE TEMP TABLE plan_weekly AS
SELECT
    bu_cd,
    sls_sum_id,
    if_mt_oprn_date,
    frst_dy_of_wk,
    sls_qty,
    yrssn,
    dept_cd_name,

    CASE
        -- 条件0：計画数量が0の週は意思入れなしとする
        WHEN sls_qty = 0
            THEN FALSE

            -- 条件1：指数が許容範囲内（境界を除く）
        WHEN adjst_val > 0.9
            AND adjst_val < 1.1
            THEN FALSE

            -- 条件2：同一指数が3週以上連続
        WHEN run_length >= 3
            THEN FALSE

            -- 条件3：限定または売変
        WHEN prom_perd > 0
            OR mkdn_rtio > 0
            THEN FALSE

        ELSE TRUE
    END AS is_adjusted
FROM
    plan_run_length;

CREATE TEMP TABLE plan_agg AS
SELECT
    bu_cd,
    sls_sum_id,
    if_mt_oprn_date,

    COUNT(*) AS plan_week_count,
    COUNTIF(is_adjusted) AS adjusted_week_count,
    COUNTIF(NOT is_adjusted) AS unadjusted_week_count,
    SAFE_DIVIDE(
        COUNTIF(is_adjusted),
        COUNT(*)
    ) AS adjustment_rate,
    LOGICAL_OR(is_adjusted) AS is_adjusted,
    SUM(sls_qty) AS plan_qty,
    MAX(yrssn) AS yrssn,
    MAX(dept_cd_name) AS dept_cd_name
FROM
    plan_weekly
GROUP BY
    bu_cd,
    sls_sum_id,
    if_mt_oprn_date;

ASSERT (SELECT COUNT(*) FROM plan_weekly) = 14 AS 'edge count';
ASSERT NOT EXISTS (
    SELECT 1 FROM plan_weekly
    WHERE is_adjusted IS DISTINCT FROM
        (
            sls_sum_id IN ('LOW', 'HIGH', 'GAP', 'NULLVAL')
            OR (
                sls_sum_id = 'MIX'
                AND bu_cd = 'BU'
                AND if_mt_oprn_date = DATE '2026-06-01'
                AND frst_dy_of_wk = DATE '2026-06-08'
            )
        )
) AS 'edge flags';
ASSERT NOT EXISTS (
    SELECT 1 FROM plan_run_length
    WHERE sls_sum_id = 'GAP' AND run_length != IF(frst_dy_of_wk = DATE '2026-06-22', 1, 2)
) AS 'gap';
ASSERT (
    SELECT COUNT(*) FROM plan_agg
    WHERE sls_sum_id = 'MIX'
) = 3 AS 'partition count';
ASSERT (
    SELECT adjustment_rate = 0.5 AND is_adjusted FROM plan_agg
    WHERE sls_sum_id = 'MIX' AND bu_cd = 'BU' AND if_mt_oprn_date = DATE '2026-06-01'
) AS 'mixed weeks';
SELECT *
FROM plan_weekly
ORDER BY bu_cd, sls_sum_id, if_mt_oprn_date, frst_dy_of_wk;

-- 負数量・NULL数量は現行挙動の確認であり、業務上の合格条件ではない。
CREATE TEMP TABLE order_sku_agg AS
SELECT
    'BU' AS bu_cd,
    id AS sls_sum_id,
    DATE '2026-06-01' AS order_week,
    sku_order_qty
FROM UNNEST(
        [
            STRUCT('NEG' AS id, 5 AS sku_order_qty),
            ('NEG', -8),
            ('ZERO', 0),
            ('NULLQ', CAST(NULL AS INT64))
        ]
    );
CREATE TEMP TABLE order_agg AS
SELECT
    bu_cd,
    sls_sum_id,
    order_week,

    SUM(sku_order_qty) AS order_qty,          -- 発注数量合計
    -- COUNTIF(sku_order_qty > 0)  AS ordered_sku_count,  -- 正数量のSKU数
    COUNTIF(sku_order_qty > 0) > 0 AS has_order         -- 発注ありフラグ
FROM
    order_sku_agg
GROUP BY
    bu_cd,
    sls_sum_id,
    order_week;
ASSERT (
    SELECT has_order AND order_qty = -3 FROM order_agg
    WHERE sls_sum_id = 'NEG'
) AS 'positive SKU despite negative total';
ASSERT (
    SELECT NOT has_order AND order_qty = 0 FROM order_agg
    WHERE sls_sum_id = 'ZERO'
) AS 'zero';
ASSERT (
    SELECT NOT has_order AND order_qty IS NULL FROM order_agg
    WHERE sls_sum_id = 'NULLQ'
) AS 'null quantity';
SELECT *
FROM order_agg;

-- 分母0：計画数量0・発注なし・意思入れなしの1断面のみ（02と同一の指標定義）
CREATE TEMP TABLE usage_zero AS
SELECT
    'BU' AS bu_cd,
    '26Sp' AS yrssn,
    'D1' AS dept_cd_name,
    DATE '2026-06-01' AS if_mt_oprn_date,
    FALSE AS is_adjusted,
    FALSE AS has_order,
    0 AS plan_qty;
CREATE TEMP TABLE usage_zero_summary AS
SELECT
    SAFE_DIVIDE(COUNTIF(has_order AND NOT is_adjusted), COUNTIF(has_order))
        AS ordered_count_usage_rate,
    SAFE_DIVIDE(
        SUM(IF(has_order AND NOT is_adjusted, plan_qty, 0)), SUM(IF(has_order, plan_qty, 0))
    ) AS ordered_qty_usage_rate,
    SAFE_DIVIDE(COUNTIF(NOT is_adjusted), COUNT(*)) AS overall_count_usage_rate,
    SAFE_DIVIDE(SUM(IF(NOT is_adjusted, plan_qty, 0)), SUM(plan_qty)) AS overall_qty_usage_rate
FROM
    usage_zero
GROUP BY
    bu_cd,
    yrssn,
    dept_cd_name,
    if_mt_oprn_date;
ASSERT (
    SELECT
        ordered_count_usage_rate IS NULL
        AND ordered_qty_usage_rate IS NULL
        AND overall_count_usage_rate = 1
        AND overall_qty_usage_rate IS NULL
    FROM usage_zero_summary
) AS 'zero denominators';
SELECT *
FROM usage_zero_summary;
