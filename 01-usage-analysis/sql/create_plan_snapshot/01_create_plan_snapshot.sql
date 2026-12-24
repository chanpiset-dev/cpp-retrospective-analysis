-- plan_snapshot : `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot` -> 想定
CREATE TABLE IF NOT EXISTS `{{plan_snapshot}}` (
    if_mt_oprn_date DATE NOT NULL,
    bu_cd STRING NOT NULL,
    sls_sum_id STRING NOT NULL,
    frst_dy_of_wk DATE NOT NULL,
    adjst_val NUMERIC,
    sls_qty NUMERIC,
    prom_perd NUMERIC,
    mkdn_rtio NUMERIC
)
PARTITION BY if_mt_oprn_date
CLUSTER BY bu_cd, sls_sum_id;
