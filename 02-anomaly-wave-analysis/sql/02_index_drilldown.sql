-- 図0の追加確認（任意・参照専用）。最初は事業×シーズン。
-- 例：business='UQJP', season='26Su' で部門別、さらにdepartmentに部門名を指定するとコアカテゴリ別。
WITH settings AS (
    SELECT
        CAST(NULL AS STRING) AS business,
        CAST(NULL AS STRING) AS season,
        CAST(NULL AS STRING) AS department,
        1000 AS threshold
),

scoped AS (
    SELECT
        bu_name,
        yrssn,
        sls_sum_id,
        is_adjusted,
        adjst_val,
        threshold,
        IF(business IS NOT NULL AND season IS NOT NULL, dept_cd_name, NULL) AS dept,
        IF(department IS NOT NULL, core_category, NULL) AS core_category
    FROM `fr-dev-age.dev_tdse_cpp_retrospective.task_ii_i_sls_sum_weekly_adjustment`
    CROSS JOIN settings
    WHERE (business IS NULL OR bu_name = business)
        AND (season IS NULL OR yrssn = season)
        AND (
            department IS NULL
            OR (business IS NOT NULL AND season IS NOT NULL AND dept_cd_name = department)
        )
)

SELECT
    bu_name,
    yrssn,
    dept,
    core_category,
    threshold,
    COUNT(*) AS plan_week_count,
    COUNTIF(is_adjusted) AS adjusted_week_count,
    COUNTIF(adjst_val >= threshold) AS high_week_count,
    COUNTIF(is_adjusted AND adjst_val >= threshold) AS high_adjusted_week_count,
    COUNT(DISTINCT IF(is_adjusted AND adjst_val >= threshold, sls_sum_id, NULL))
        AS high_adjusted_item_groups,
    ROUND(
        100 * SAFE_DIVIDE(COUNTIF(is_adjusted AND adjst_val >= threshold), COUNTIF(is_adjusted)), 2
    ) AS high_pct_of_adjusted,
    MAX(adjst_val) AS max_index
FROM scoped
GROUP BY bu_name, yrssn, dept, core_category, threshold
ORDER BY bu_name, yrssn, high_adjusted_week_count DESC, dept, core_category
