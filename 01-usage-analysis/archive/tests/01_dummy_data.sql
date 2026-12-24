-- 同一BigQueryセッションで実行する。永続テーブルを変更しない。
-- 01_create_usage_panel.sql の入力テーブルと同じカラム構成のダミーデータ。
-- 販売集約A〜E（E=2025年シーズンで対象外）。A,B=26Sp/D1、C,D=26Su/D2。

-- w1_skus_in_sls_sku_20261208
CREATE TEMP TABLE fixture_w1_skus AS
SELECT
    '01' AS bu_cd,
    x AS sls_sum_id,
    x AS itm_cd,
    'C' AS dsply_clr_cd,
    'S' AS dsply_sz_cd,
    'L' AS dsply_le_cd
FROM UNNEST(['A', 'B', 'C', 'D', 'E']) AS x;

-- master_sku
CREATE TEMP TABLE fixture_master_sku AS
SELECT
    '01' AS bu_cd,
    'BR' AS brand_cd,
    'CN' AS cntry_cd,
    x AS itm_cd,
    'C' AS dsply_clr_cd,
    'S' AS dsply_sz_cd,
    'L' AS dsply_le_cd,
    IF(x = 'E', 2025, 2026) AS yr_cd,
    IF(x IN ('C', 'D'), '2', '1') AS ssn_cd
FROM UNNEST(['A', 'B', 'C', 'D', 'E']) AS x;

-- master_attributes_item
CREATE TEMP TABLE fixture_master_attributes_item AS
SELECT
    'BR' AS brand_cd,
    x AS itm_cd,
    IF(x IN ('C', 'D'), 'D2', 'D1') AS display_department_cd,
    IF(x IN ('C', 'D'), 'Dept2', 'Dept1') AS display_department_name
FROM UNNEST(['A', 'B', 'C', 'D', 'E']) AS x;

CREATE TEMP TABLE plan_snapshot AS
SELECT
    '01' AS bu_cd,
    x AS sls_sum_id,
    DATE '2026-06-01' AS if_mt_oprn_date,
    week AS frst_dy_of_wk,
    CASE
        WHEN x = 'A' THEN 1.0
        WHEN x = 'B' AND week = DATE '2026-06-01' THEN 1.2
        WHEN x = 'B' THEN 1.3
        ELSE 1.2
    END AS adjst_val,
    CASE x
        WHEN 'A' THEN 10
        WHEN 'B' THEN 20
        WHEN 'C' THEN 30
        ELSE 40
    END AS sls_qty,
    IF(x = 'D', 1, 0) AS prom_perd,
    0 AS mkdn_rtio
FROM UNNEST(['A', 'B', 'C', 'D', 'E']) AS x
CROSS JOIN
    UNNEST(GENERATE_DATE_ARRAY(DATE '2026-06-01', DATE '2026-06-15', INTERVAL 7 DAY)) AS week;

-- t_sme_ord_hdr：Cは無効ステータス（'0001'）のため除外される
CREATE TEMP TABLE fixture_ord_hdr AS
SELECT
    'BR' AS itm_brnd_cd,
    '01' AS bu_cd,
    x AS ord_num,
    x AS itm_cd,
    DATE '2026-06-02' AS ord_create_date,
    '0' AS del_flg_src_tbl,
    '0005' AS ord_prcs_cd,
    IF(x = 'C', '0001', '0003') AS ord_sts_cd
FROM UNNEST(['A', 'B', 'C', 'D']) AS x;

-- t_sme_ord_dtlc：Dは数量0のため除外される
CREATE TEMP TABLE fixture_ord_dtlc AS
SELECT
    x AS ord_num,
    n AS ord_dtl_num,
    '0' AS del_flg_src_tbl,
    'cl' AS cl_cd,
    'sz' AS sz_cd,
    'lg' AS lgth_cd,
    CASE x
        WHEN 'A' THEN 5
        WHEN 'B' THEN 20
        WHEN 'C' THEN 7
        ELSE 0
    END AS ord_qty_pcs
FROM UNNEST(['A', 'B', 'C', 'D']) AS x
CROSS JOIN UNNEST(IF(x = 'A', [1, 2], [1])) AS n;

CREATE TEMP TABLE fixture_m_cl AS SELECT
    'BR' AS itm_brnd_cd,
    'cl' AS cl_cd,
    'C' AS cl_shrt_cd;
CREATE TEMP TABLE fixture_m_sz AS SELECT
    'BR' AS itm_brnd_cd,
    'sz' AS sz_cd,
    'S' AS sz_shrt_cd;
CREATE TEMP TABLE fixture_m_lgth AS
SELECT
    'BR' AS itm_brnd_cd,
    'lg' AS lgth_cd,
    'L' AS lgth_shrt_cd;
