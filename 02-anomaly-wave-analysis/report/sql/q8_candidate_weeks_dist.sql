-- 図8: 意思入れあり集約の累計意思入れ週数分布（1週刻み）。連続性は問わない。
-- 全事業の行(bu_name='全事業')を含む。
WITH per_sls_sum AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sls_sum_id,
        COUNTIF(is_adjusted) AS adjusted_week_count
    FROM `{table}`
    GROUP BY bu_cd, bu_name, yrssn, sls_sum_id
    HAVING adjusted_week_count > 0
),

all_bu AS (
    SELECT *
    FROM per_sls_sum

    UNION ALL

    SELECT
        '99' AS bu_cd,
        '全事業' AS bu_name,
        * EXCEPT (bu_cd, bu_name)
    FROM per_sls_sum
)

SELECT
    bu_cd,
    bu_name,
    yrssn,
    adjusted_week_count,
    COUNT(*) AS adjusted_count
FROM all_bu
GROUP BY bu_cd, bu_name, yrssn, adjusted_week_count
ORDER BY bu_cd, yrssn, adjusted_week_count
