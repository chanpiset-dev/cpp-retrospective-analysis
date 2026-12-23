-- 02_calculate_usage_rate.sql の集計ロジック検証（BigQuery、TEMP TABLEのみ）。
-- 01_dummy_data.sql → 02_test_usage_panel.sql の後に実行し、usage_panel に02と同一ロジックを適用する。
-- 02のCTE変更時は本ファイルも更新する。
-- 期待値（usage_panelの内容）：
--   26Sp/D1 : A(意思入れなし・発注あり,30) B(意思入れあり・発注あり,60)
--   26Su/D2 : C(意思入れなし・発注なし,90) D(意思入れなし・発注なし,120)

CREATE TEMP TABLE usage_base AS
SELECT
        bu_cd,
        bu_name,
        sls_sum_id,
        yrssn,
        dept_cd_name,
        if_mt_oprn_date,
        is_adjusted,
        has_order,
        plan_qty
    FROM
        usage_panel;

SELECT 'usage_base' AS stage, COUNT(*) AS row_count FROM usage_base;

CREATE TEMP TABLE usage_agg AS
SELECT
        bu_cd,
        bu_name,
        yrssn,
        dept_cd_name,
        if_mt_oprn_date,

        COUNT(*)                                  AS total_count,
        COUNTIF(NOT is_adjusted)                  AS unadjusted_count,
        COUNTIF(has_order)                        AS ordered_count,
        COUNTIF(has_order AND NOT is_adjusted)    AS ordered_unadjusted_count,

        SUM(plan_qty)                            AS total_plan_qty,
        SUM(IF(NOT is_adjusted, plan_qty, 0))    AS unadjusted_plan_qty,
        SUM(IF(has_order, plan_qty, 0))          AS ordered_plan_qty,
        SUM(IF(has_order AND NOT is_adjusted, plan_qty, 0))
                                                 AS ordered_unadjusted_plan_qty,

        COUNTIF(NOT is_adjusted AND has_order)     AS unadjusted_ordered_count,
        COUNTIF(NOT is_adjusted AND NOT has_order) AS unadjusted_unordered_count,
        COUNTIF(is_adjusted AND has_order)         AS adjusted_ordered_count,
        COUNTIF(is_adjusted AND NOT has_order)     AS adjusted_unordered_count,

        SUM(IF(NOT is_adjusted AND has_order, plan_qty, 0))     AS unadjusted_ordered_plan_qty,
        SUM(IF(NOT is_adjusted AND NOT has_order, plan_qty, 0)) AS unadjusted_unordered_plan_qty,
        SUM(IF(is_adjusted AND has_order, plan_qty, 0))         AS adjusted_ordered_plan_qty,
        SUM(IF(is_adjusted AND NOT has_order, plan_qty, 0))     AS adjusted_unordered_plan_qty
    FROM
        usage_base
    GROUP BY
        bu_cd,
        bu_name,
        yrssn,
        dept_cd_name,
        if_mt_oprn_date;

SELECT 'usage_agg' AS stage, COUNT(*) AS row_count FROM usage_agg;

CREATE TEMP TABLE usage_summary AS
SELECT
        *,
        SAFE_DIVIDE(ordered_unadjusted_count, ordered_count)       AS ordered_count_usage_rate,
        SAFE_DIVIDE(ordered_unadjusted_plan_qty, ordered_plan_qty) AS ordered_qty_usage_rate,
        SAFE_DIVIDE(unadjusted_count, total_count)                 AS overall_count_usage_rate,
        SAFE_DIVIDE(unadjusted_plan_qty, total_plan_qty)           AS overall_qty_usage_rate
    FROM
        usage_agg;

SELECT * FROM usage_summary ORDER BY yrssn, dept_cd_name;

-- 粒度：年シーズン・部門ごとに分かれ、重複しない
ASSERT (SELECT COUNT(*) FROM usage_summary) = 2 AS 'grain: 2 groups';
ASSERT NOT EXISTS (SELECT 1 FROM usage_summary GROUP BY bu_cd, bu_name, yrssn, dept_cd_name, if_mt_oprn_date HAVING COUNT(*) > 1) AS 'grain: duplicate';

-- 26Sp/D1：全件発注あり。4指標の期待値 0.5, 1/3, 0.5, 1/3
ASSERT (SELECT ABS(ordered_count_usage_rate - 0.5) < 1e-9
            AND ABS(ordered_qty_usage_rate - 1.0/3) < 1e-9
            AND ABS(overall_count_usage_rate - 0.5) < 1e-9
            AND ABS(overall_qty_usage_rate - 1.0/3) < 1e-9
        FROM usage_summary WHERE yrssn = '26Sp') AS 'metrics 26Sp/D1';

-- 26Su/D2：発注なしのため発注あり系は分母0でNULL。全体系はともに1
ASSERT (SELECT ordered_count_usage_rate IS NULL AND ordered_qty_usage_rate IS NULL
            AND overall_count_usage_rate = 1
            AND overall_qty_usage_rate = 1
        FROM usage_summary WHERE yrssn = '26Su') AS 'metrics 26Su/D2 (zero denominators)';

-- 4分類の合計が全体・発注あり集計と一致し、入力の件数・数量が保存される
ASSERT NOT EXISTS (
    SELECT 1 FROM usage_summary
    WHERE unadjusted_ordered_count + unadjusted_unordered_count + adjusted_ordered_count + adjusted_unordered_count != total_count
       OR unadjusted_ordered_plan_qty + unadjusted_unordered_plan_qty + adjusted_ordered_plan_qty + adjusted_unordered_plan_qty != total_plan_qty
       OR unadjusted_ordered_count != ordered_unadjusted_count
       OR unadjusted_ordered_plan_qty != ordered_unadjusted_plan_qty
) AS 'category sums';
ASSERT (SELECT SUM(total_plan_qty) FROM usage_summary) = (SELECT SUM(plan_qty) FROM usage_panel) AS 'plan quantity preserved';
ASSERT (SELECT SUM(total_count) FROM usage_summary) = (SELECT COUNT(*) FROM usage_panel) AS 'count preserved';
