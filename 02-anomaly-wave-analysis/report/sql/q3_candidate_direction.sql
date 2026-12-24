-- 図3: 意思入れあり週のadjst_val区分別の件数（週単位）とadjst_valの分位
-- 件数の単位は「集約×週」。同じ集約が複数週で意思入れありになれば複数回数える。
-- 全事業の行(bu_name='全事業')は、事業別の中央値を合算せず全事業の意思入れあり週から直接分位を計算する。
WITH cand AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sls_sum_id,
        adjst_val,
        index_direction,
        index_band AS adjst_band
    FROM `{table}`
    WHERE is_adjusted
),

all_bu AS (
    SELECT *
    FROM cand

    UNION ALL

    SELECT
        '99' AS bu_cd,
        '全事業' AS bu_name,
        * EXCEPT (bu_cd, bu_name)
    FROM cand
)

SELECT
    bu_cd,
    bu_name,
    yrssn,
    index_direction,
    adjst_band,
    COUNT(*) AS adjusted_week_count,
    COUNT(DISTINCT sls_sum_id) AS adjusted_count,
    APPROX_QUANTILES(adjst_val, 100)[SAFE_OFFSET(25)] AS adjst_p25,
    APPROX_QUANTILES(adjst_val, 100)[SAFE_OFFSET(50)] AS adjst_p50,
    APPROX_QUANTILES(adjst_val, 100)[SAFE_OFFSET(75)] AS adjst_p75
FROM all_bu
GROUP BY bu_cd, bu_name, yrssn, index_direction, adjst_band
ORDER BY bu_cd, yrssn, index_direction, adjst_band
