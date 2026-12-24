-- 週を削らず、既存中間テーブルの評価断面を一括取得する。
SELECT
    snapshot_week, bu_cd, bu_name, yrssn, dept_cd_name, core_category,
    sls_sum_id, sales_week, eligible_min_sale_st_date,
    sls_qty, adjst_val, prom_perd, mkdn_rtio, index_band,
    reason, is_adjusted, weeks_from_peak, is_near_peak, is_peak_week,
    peak_week_count,
    DATE_DIFF(sales_week, eligible_min_sale_st_date, WEEK(MONDAY)) AS weeks_from_start
FROM `{table}`
WHERE snapshot_week = @snapshot_week
