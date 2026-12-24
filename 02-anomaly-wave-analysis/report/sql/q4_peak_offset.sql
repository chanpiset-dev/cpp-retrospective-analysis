-- 図4a・4bとも距離別の全対象集約×週が分母。計画数量ゼロの週も含む。
WITH members AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        weeks_from_peak,
        is_adjusted,
        index_direction,
        reason,
        sls_qty,
        CAST(adjst_val AS FLOAT64) AS idx,
        LOGICAL_OR(is_adjusted) OVER (PARTITION BY bu_cd, yrssn, sls_sum_id) AS member_flag
    FROM `{table}`
),

measured AS (
    SELECT
        *,
        PERCENTILE_CONT(IF(is_adjusted, idx, NULL), 0.5) OVER w AS adjusted_med,
        PERCENTILE_CONT(IF(member_flag, idx, NULL), 0.5) OVER w AS cohort_med
    FROM members
    WINDOW w AS (PARTITION BY bu_cd, yrssn, weeks_from_peak)
)

SELECT
    COUNTIF(member_flag) AS cohort_count,
    SUM(IF(member_flag, sls_qty, NULL)) AS cohort_plan_qty_sum,
    AVG(IF(member_flag, idx, NULL)) AS cohort_mean,
    SAFE_DIVIDE(SUM(IF(member_flag, idx * sls_qty, NULL)), SUM(IF(member_flag, sls_qty, NULL)))
        AS cohort_weighted,
    MAX(cohort_med) AS cohort_median,
    SUM(IF(is_adjusted, sls_qty, 0)) AS adjusted_plan_qty_sum,
    AVG(IF(is_adjusted, idx, NULL)) AS adjusted_mean,
    SAFE_DIVIDE(SUM(IF(is_adjusted, idx * sls_qty, NULL)), SUM(IF(is_adjusted, sls_qty, NULL)))
        AS adjusted_weighted,
    MAX(adjusted_med) AS adjusted_median,
    bu_cd,
    bu_name,
    yrssn,
    weeks_from_peak,
    COUNTIF(is_adjusted AND index_direction = '上方') AS adjusted_up_cnt,
    COUNTIF(is_adjusted AND index_direction = '下方') AS adjusted_down_cnt,
    COUNTIF(is_adjusted) AS adjusted_week_count,
    COUNTIF(NOT is_adjusted) AS unadjusted_week_count,
    COUNTIF(reason = '限定・売変') AS promo_week_cnt,
    COUNTIF(reason = '通常範囲') AS normal_week_cnt,
    COUNTIF(reason = '同値3週以上連続') AS flat_week_cnt,
    COUNTIF(reason = '計画数量ゼロ') AS zero_week_cnt,
    COUNT(*) AS plan_week_count
FROM measured
WHERE weeks_from_peak IS NOT NULL
GROUP BY bu_cd, bu_name, yrssn, weeks_from_peak
ORDER BY bu_cd, yrssn, weeks_from_peak
