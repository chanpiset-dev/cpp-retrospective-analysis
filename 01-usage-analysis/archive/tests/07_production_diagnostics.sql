-- 本番・ダミー共通の診断。02の後に実行。異常は明細で確認する。
-- 合計数量だけでは未紐付けと多重紐付けが相殺されるため、明細ごとに検査。
SELECT
    d.bu_cd,
    d.ord_num,
    d.ord_dtlc_num,
    COUNT(h.ord_num) AS header_matches
FROM order_detail d
LEFT JOIN order_header h USING (bu_cd, ord_num)
GROUP BY 1, 2, 3
HAVING header_matches != 1;
SELECT
    o.bu_cd,
    o.ord_num,
    o.ord_dtlc_num,
    COUNT(m.sls_sum_id) AS mapping_matches
FROM order_lines o
LEFT JOIN order_mapped m USING (bu_cd, ord_num, ord_dtlc_num)
GROUP BY 1, 2, 3
HAVING mapping_matches != 1;
SELECT *
FROM plan_filtered
WHERE adjst_val IS NULL
    OR sls_qty IS NULL
    OR sls_qty < 0
    OR prom_perd IS NULL
    OR mkdn_rtio IS NULL
    OR EXTRACT(DAYOFWEEK FROM frst_dy_of_wk) != 2;
SELECT *
FROM order_lines
WHERE ord_qty_pcs IS NULL OR ord_qty_pcs < 0;
SELECT
    snapshot_date,
    bu_cd,
    itm_cd,
    cl_cd,
    sz_cd,
    le_cd,
    COUNT(DISTINCT sls_sum_id) AS n
FROM sku_bridge
GROUP BY 1, 2, 3, 4, 5, 6
HAVING n > 1;
SELECT
    bu_cd,
    sls_sum_id,
    snapshot_week,
    COUNT(*) AS snapshots
FROM usage_panel
GROUP BY 1, 2, 3
HAVING snapshots > 1;
