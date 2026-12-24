-- 部門別: 事業 × シーズン × 部門 × 判定区分の週数と、部門別の週別意思入れ率（立ち上がり期との関係を見る）
-- 週別の意思入れ率は部門 × 月曜始まりの週で出す。
SELECT
    bu_cd,
    bu_name,
    yrssn,
    dept_cd_name,
    sales_week,
    COUNT(DISTINCT sls_sum_id) AS sls_sum_cnt,
    COUNT(DISTINCT IF(is_adjusted, sls_sum_id, NULL)) AS adjusted_count,
    COUNT(DISTINCT IF(reason = '限定・売変', sls_sum_id, NULL)) AS promo_sls_sum_cnt,
    COUNT(DISTINCT IF(reason = '同値3週以上連続', sls_sum_id, NULL)) AS flat_sls_sum_cnt,
    COUNT(DISTINCT IF(reason = '計画数量ゼロ', sls_sum_id, NULL)) AS zero_sls_sum_cnt,
    COUNT(DISTINCT IF(reason = '通常範囲', sls_sum_id, NULL)) AS normal_sls_sum_cnt
FROM `{table}`
GROUP BY bu_cd, bu_name, yrssn, dept_cd_name, sales_week
ORDER BY bu_cd, yrssn, dept_cd_name, sales_week
