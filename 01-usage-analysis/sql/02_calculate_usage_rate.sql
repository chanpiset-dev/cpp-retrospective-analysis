-- BigQuery GoogleSQL
-- 目的：事業・年シーズン・部門・断面別に元資料3-2の4種類の活用率を算出する。
-- 入力：01_create_usage_panel.sql の出力（usage_panel）
-- 出力粒度：事業コード・事業名 × 年シーズン × 部門 × 断面
-- 注意：数量ベースの重みはすべてplan_qty。分母0の活用率はNULL。
--       出力列名はStreamlit側の契約に合わせ、yrssn→yr_ssn、dept_cd_name→department_cdとする。

CREATE OR REPLACE TABLE `fr-dev-age.dev_tdse_cpp_retrospective.usage_rate` AS

WITH
-- ============================================================
-- 01. 活用率集計用入力（usage_base）
-- 目的：指標計算に必要なカラムを抽出する。
-- 入力：usage_panel
-- 粒度：事業コード・事業名 × 販売集約 × 断面（年シーズン・部門は販売集約ごとに一意）
-- ============================================================
usage_base AS (
    SELECT
        bu_cd,            -- 事業コード
        bu_name,          -- 事業名（01で付与）
        sls_sum_id,       -- 販売集約ID
        yrssn,            -- 年シーズン
        dept_cd_name,     -- 部門
        if_mt_oprn_date,  -- 計画断面日
        is_adjusted,      -- 意思入れありフラグ
        has_order,        -- 発注ありフラグ
        plan_qty          -- 計画数量（数量指標の共通重み）
    FROM
        `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel`
),

-- ============================================================
-- 02. 分子・分母の集計（usage_agg）
-- 目的：全体・発注ありの分子分母と4分類の内訳を集計する。
-- 入力：usage_base
-- 粒度：事業コード・事業名 × 年シーズン × 部門 × 断面
-- ============================================================
usage_agg AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        dept_cd_name,
        if_mt_oprn_date,

        -- 個数ベース
        COUNT(*)                                  AS total_count,                -- 全対象集約数
        COUNTIF(NOT is_adjusted)                  AS unadjusted_count,           -- 意思入れなし集約数
        COUNTIF(has_order)                        AS ordered_count,              -- 発注あり集約数
        COUNTIF(has_order AND NOT is_adjusted)    AS ordered_unadjusted_count,   -- 発注あり・意思入れなし集約数

        -- 数量ベース（全体・発注ありとも計画数量を使用）
        SUM(plan_qty)                            AS total_plan_qty,             -- 全計画数量
        SUM(IF(NOT is_adjusted, plan_qty, 0))    AS unadjusted_plan_qty,        -- 意思入れなし計画数量
        SUM(IF(has_order, plan_qty, 0))          AS ordered_plan_qty,           -- 発注あり計画数量
        SUM(IF(has_order AND NOT is_adjusted, plan_qty, 0))
                                                 AS ordered_unadjusted_plan_qty, -- 発注あり・意思入れなし計画数量

        -- 4分類の個数（積み上げグラフ用）
        COUNTIF(NOT is_adjusted AND has_order)     AS unadjusted_ordered_count,    -- 意思入れなし・発注あり
        COUNTIF(NOT is_adjusted AND NOT has_order) AS unadjusted_unordered_count,  -- 意思入れなし・発注なし
        COUNTIF(is_adjusted AND has_order)         AS adjusted_ordered_count,      -- 意思入れあり・発注あり
        COUNTIF(is_adjusted AND NOT has_order)     AS adjusted_unordered_count,    -- 意思入れあり・発注なし

        -- 4分類の計画数量（積み上げグラフ用）
        SUM(IF(NOT is_adjusted AND has_order, plan_qty, 0))
            AS unadjusted_ordered_plan_qty,    -- 意思入れなし・発注あり
        SUM(IF(NOT is_adjusted AND NOT has_order, plan_qty, 0))
            AS unadjusted_unordered_plan_qty,  -- 意思入れなし・発注なし
        SUM(IF(is_adjusted AND has_order, plan_qty, 0))
            AS adjusted_ordered_plan_qty,      -- 意思入れあり・発注あり
        SUM(IF(is_adjusted AND NOT has_order, plan_qty, 0))
            AS adjusted_unordered_plan_qty     -- 意思入れあり・発注なし
    FROM
        usage_base
    GROUP BY
        bu_cd,
        bu_name,
        yrssn,
        dept_cd_name,
        if_mt_oprn_date
),

-- ============================================================
-- 03. 活用率集計結果（usage_summary）
-- 目的：4種類の活用率を算出する。分母0の場合はNULL。
-- 入力：usage_agg
-- 粒度：事業コード・事業名 × 年シーズン × 部門 × 断面
-- ============================================================
usage_summary AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        dept_cd_name,
        if_mt_oprn_date,
        total_count,
        unadjusted_count,
        ordered_count,
        ordered_unadjusted_count,
        total_plan_qty,
        unadjusted_plan_qty,
        ordered_plan_qty,
        ordered_unadjusted_plan_qty,
        unadjusted_ordered_count,
        unadjusted_unordered_count,
        adjusted_ordered_count,
        adjusted_unordered_count,
        unadjusted_ordered_plan_qty,
        unadjusted_unordered_plan_qty,
        adjusted_ordered_plan_qty,
        adjusted_unordered_plan_qty,

        -- ① 発注あり・個数
        SAFE_DIVIDE(
            ordered_unadjusted_count,  -- 発注あり・意思入れなし集約数
            ordered_count              -- 発注あり集約数
        ) AS ordered_count_usage_rate,

        -- ② 発注あり・数量
        SAFE_DIVIDE(
            ordered_unadjusted_plan_qty,  -- 発注あり・意思入れなし計画数量
            ordered_plan_qty              -- 発注あり計画数量
        ) AS ordered_qty_usage_rate,

        -- ③ 全体・個数
        SAFE_DIVIDE(
            unadjusted_count,  -- 意思入れなし集約数
            total_count        -- 全対象集約数
        ) AS overall_count_usage_rate,

        -- ④ 全体・数量
        SAFE_DIVIDE(
            unadjusted_plan_qty,  -- 意思入れなし計画数量
            total_plan_qty        -- 全計画数量
        ) AS overall_qty_usage_rate
    FROM
        usage_agg
)

SELECT
    bu_cd,
    bu_name,
    yrssn AS yr_ssn,
    dept_cd_name AS department_cd,
    if_mt_oprn_date,
    total_count,
    unadjusted_count,
    ordered_count,
    ordered_unadjusted_count,
    total_plan_qty,
    unadjusted_plan_qty,
    ordered_plan_qty,
    ordered_unadjusted_plan_qty,
    unadjusted_ordered_count,
    unadjusted_unordered_count,
    adjusted_ordered_count,
    adjusted_unordered_count,
    unadjusted_ordered_plan_qty,
    unadjusted_unordered_plan_qty,
    adjusted_ordered_plan_qty,
    adjusted_unordered_plan_qty,
    ordered_count_usage_rate,
    ordered_qty_usage_rate,
    overall_count_usage_rate,
    overall_qty_usage_rate
FROM
    usage_summary;
