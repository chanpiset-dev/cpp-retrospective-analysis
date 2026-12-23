-- 01_create_usage_panel.sql の各CTEを TEMP TABLE として段階実行する。
-- 入力は 01_dummy_data.sql のフィクスチャ。01のCTE変更時は本ファイルも更新する。

CREATE TEMP TABLE sku_bridge AS
SELECT DISTINCT
        bu_cd,
        CAST(sls_sum_id AS STRING) AS sls_sum_id,
        itm_cd,
        dsply_clr_cd,
        dsply_sz_cd,
        dsply_le_cd
    FROM
        fixture_w1_skus;

SELECT 'sku_bridge' AS stage, COUNT(*) AS row_count FROM sku_bridge;

CREATE TEMP TABLE item_master AS
SELECT
    bu_cd,
    brand_cd,
    cntry_cd,
    itm_cd,
    dsply_clr_cd,
    dsply_sz_cd,
    dsply_le_cd,
    ms.yr_cd,
    ms.ssn_cd,
    CONCAT(ma.display_department_cd,': ',ma.display_department_name) AS dept_cd_name
  FROM fixture_master_sku AS ms
  INNER JOIN fixture_master_attributes_item AS ma
  USING (brand_cd,itm_cd)
  WHERE
        ms.yr_cd = 2026
        AND ms.ssn_cd IN ('1', '2');

SELECT 'item_master' AS stage, COUNT(*) AS row_count FROM item_master;

CREATE TEMP TABLE target_sls_sum AS
SELECT
        br.bu_cd,
        br.sls_sum_id,
        CONCAT(
          RIGHT(CAST(itm.yr_cd AS STRING),2),
          CASE
            WHEN itm.ssn_cd='1' THEN 'Sp'
            WHEN itm.ssn_cd='2' THEN 'Su'
            WHEN itm.ssn_cd='3' THEN 'Fa'
            WHEN itm.ssn_cd='4' THEN 'Wi'
          END
        ) AS yrssn,
        itm.dept_cd_name,
        COUNT(DISTINCT CONCAT(
            br.bu_cd, '|', br.itm_cd, '|', br.dsply_clr_cd, '|',
            br.dsply_sz_cd, '|', br.dsply_le_cd
        )) AS sku_count
    FROM
        sku_bridge AS br
    INNER JOIN
        item_master AS itm
        USING (bu_cd, itm_cd, dsply_clr_cd, dsply_sz_cd, dsply_le_cd)
    GROUP BY
        br.bu_cd,
        br.sls_sum_id,
        yrssn,
        itm.dept_cd_name
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY br.bu_cd, br.sls_sum_id
        ORDER BY sku_count DESC, yrssn DESC, itm.dept_cd_name
    ) = 1;

SELECT 'target_sls_sum' AS stage, COUNT(*) AS row_count FROM target_sls_sum;

CREATE TEMP TABLE plan_filtered AS
SELECT
        plan.bu_cd,
        plan.sls_sum_id,
        plan.if_mt_oprn_date,
        plan.frst_dy_of_wk,
        plan.adjst_val,
        plan.sls_qty,
        plan.prom_perd,
        plan.mkdn_rtio,
        trgt.yrssn,
        trgt.dept_cd_name
    FROM
        plan_snapshot AS plan
    INNER JOIN
        target_sls_sum AS trgt
        USING (bu_cd, sls_sum_id)
    WHERE frst_dy_of_wk >= if_mt_oprn_date;

SELECT 'plan_filtered' AS stage, COUNT(*) AS row_count FROM plan_filtered;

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
        LAG(adjst_val) OVER w     AS prev_adjst_val,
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

SELECT 'plan_lag' AS stage, COUNT(*) AS row_count FROM plan_lag;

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

SELECT 'plan_run_id' AS stage, COUNT(*) AS row_count FROM plan_run_id;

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

SELECT 'plan_run_length' AS stage, COUNT(*) AS row_count FROM plan_run_length;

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

SELECT 'plan_weekly' AS stage, COUNT(*) AS row_count FROM plan_weekly;

CREATE TEMP TABLE plan_agg AS
SELECT
        bu_cd,
        sls_sum_id,
        if_mt_oprn_date,

        COUNT(*)                      AS plan_week_count,
        COUNTIF(is_adjusted)          AS adjusted_week_count,
        COUNTIF(NOT is_adjusted)      AS unadjusted_week_count,
        SAFE_DIVIDE(
            COUNTIF(is_adjusted),
            COUNT(*)
        )                             AS adjustment_rate,
        LOGICAL_OR(is_adjusted)       AS is_adjusted,
        SUM(sls_qty)                  AS plan_qty,
        MAX(yrssn)                    AS yrssn,
        MAX(dept_cd_name)             AS dept_cd_name
    FROM
        plan_weekly
    GROUP BY
        bu_cd,
        sls_sum_id,
        if_mt_oprn_date;

SELECT 'plan_agg' AS stage, COUNT(*) AS row_count FROM plan_agg;

CREATE TEMP TABLE order_lines AS
SELECT
        oh.itm_brnd_cd AS brand_cd,
        oh.bu_cd,
        DATE(oh.ord_create_date) AS ord_create_date,
        DATE_TRUNC(
            DATE(oh.ord_create_date),
            WEEK(MONDAY)
        ) AS order_week,
        oh.itm_cd,
        oh.ord_num,
        oc.ord_dtl_num,
        cl.cl_shrt_cd AS dsply_clr_cd,
        sz.sz_shrt_cd AS dsply_sz_cd,
        le.lgth_shrt_cd AS dsply_le_cd,
        oc.ord_qty_pcs
    FROM
        fixture_ord_hdr oh
    INNER JOIN
        fixture_ord_dtlc oc
        USING (ord_num)
    LEFT JOIN
        fixture_m_cl cl
        USING (cl_cd, itm_brnd_cd)
    LEFT JOIN
        fixture_m_sz sz
        USING (sz_cd, itm_brnd_cd)
    LEFT JOIN
        fixture_m_lgth le
        USING (lgth_cd, itm_brnd_cd)
    INNER JOIN
      item_master AS item
      ON
        oh.itm_brnd_cd = item.brand_cd
        AND oh.bu_cd = item.bu_cd
        AND oh.itm_cd = item.itm_cd
        AND cl.cl_shrt_cd = item.dsply_clr_cd
        AND sz.sz_shrt_cd = item.dsply_sz_cd
        AND le.lgth_shrt_cd = item.dsply_le_cd
    WHERE
        oh.del_flg_src_tbl = '0'
        AND oc.del_flg_src_tbl = '0'
        AND oh.ord_prcs_cd = '0005'
        AND oh.ord_sts_cd IN (
            '0003','0005','0006','0009','0011','0012',
            '0018','0019','0020','0021','0022'
        )
        AND oc.ord_qty_pcs > 0;

SELECT 'order_lines' AS stage, COUNT(*) AS row_count FROM order_lines;

CREATE TEMP TABLE order_mapped AS
SELECT
        orders.brand_cd,
        orders.bu_cd,
        orders.ord_create_date,
        orders.order_week,
        orders.itm_cd,
        orders.ord_num,
        orders.ord_dtl_num,
        orders.dsply_clr_cd,
        orders.dsply_sz_cd,
        orders.dsply_le_cd,
        orders.ord_qty_pcs,
        bridge.sls_sum_id
    FROM
        order_lines AS orders
    INNER JOIN
        sku_bridge AS bridge
        ON  orders.bu_cd = bridge.bu_cd
        AND orders.itm_cd = bridge.itm_cd
        AND orders.dsply_clr_cd = bridge.dsply_clr_cd
        AND orders.dsply_sz_cd = bridge.dsply_sz_cd
        AND orders.dsply_le_cd = bridge.dsply_le_cd;

SELECT 'order_mapped' AS stage, COUNT(*) AS row_count FROM order_mapped;

CREATE TEMP TABLE order_sku_agg AS
SELECT
        bu_cd,
        sls_sum_id,
        order_week,
        itm_cd,
        dsply_clr_cd,
        dsply_sz_cd,
        dsply_le_cd,
        SUM(ord_qty_pcs) AS sku_order_qty
    FROM
        order_mapped
    GROUP BY
        bu_cd,
        sls_sum_id,
        order_week,
        itm_cd,
        dsply_clr_cd,
        dsply_sz_cd,
        dsply_le_cd;

SELECT 'order_sku_agg' AS stage, COUNT(*) AS row_count FROM order_sku_agg;

CREATE TEMP TABLE order_agg AS
SELECT
        bu_cd,
        sls_sum_id,
        order_week,

        SUM(sku_order_qty)          AS order_qty,
        -- COUNTIF(sku_order_qty > 0)  AS ordered_sku_count,
        COUNTIF(sku_order_qty > 0) > 0 AS has_order
    FROM
        order_sku_agg
    GROUP BY
        bu_cd,
        sls_sum_id,
        order_week;

SELECT 'order_agg' AS stage, COUNT(*) AS row_count FROM order_agg;

CREATE TEMP TABLE usage_panel AS
SELECT
        plan.bu_cd,
        CASE LPAD(CAST(plan.bu_cd AS STRING), 2, '0')
            WHEN '01' THEN 'UQJP'
        END AS bu_name,
        plan.sls_sum_id,
        plan.yrssn,
        plan.dept_cd_name,
        DATE_TRUNC(
            plan.if_mt_oprn_date,
            WEEK(MONDAY)
        ) AS if_mt_oprn_date,

        plan.plan_week_count,
        plan.adjusted_week_count,
        plan.unadjusted_week_count,
        plan.adjustment_rate,
        plan.is_adjusted,
        plan.plan_qty,

        COALESCE(orders.order_qty, 0)         AS order_qty,
        -- COALESCE(orders.ordered_sku_count, 0) AS ordered_sku_count,
        COALESCE(orders.has_order, FALSE)     AS has_order
    FROM
        plan_agg AS plan
    LEFT JOIN
        order_agg AS orders
        ON  plan.bu_cd      = orders.bu_cd
        AND plan.sls_sum_id = orders.sls_sum_id
        AND DATE_TRUNC(plan.if_mt_oprn_date, WEEK(MONDAY)) = orders.order_week
    WHERE plan_qty > 0;

SELECT 'usage_panel' AS stage, COUNT(*) AS row_count FROM usage_panel;
SELECT * FROM usage_panel;
