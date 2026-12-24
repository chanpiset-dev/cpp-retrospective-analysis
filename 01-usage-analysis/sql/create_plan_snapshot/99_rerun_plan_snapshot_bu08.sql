-- 08事業のみ、指定期間の断面蓄積を再実行する。
-- 断面ごとにTVF結果を一時テーブルに作成・検証してから置換する。
-- 取得または検証に失敗した断面は既存データを維持する。

DECLARE start_date DATE DEFAULT DATE_TRUNC(DATE '2025-05-01', WEEK(MONDAY));
DECLARE end_date DATE DEFAULT DATE_TRUNC(DATE '2026-10-01', WEEK(MONDAY));
DECLARE target_bu_cd STRING DEFAULT '08';

CREATE TEMP TABLE rerun_plan_snapshot (
    if_mt_oprn_date DATE NOT NULL,
    bu_cd STRING NOT NULL,
    sls_sum_id STRING NOT NULL,
    frst_dy_of_wk DATE NOT NULL,
    adjst_val NUMERIC,
    sls_qty NUMERIC,
    prom_perd NUMERIC,
    mkdn_rtio NUMERIC
);

FOR s IN (
    SELECT d
    FROM UNNEST(
            GENERATE_DATE_ARRAY(start_date, end_date, INTERVAL 7 DAY)
        ) AS d
    ORDER BY d
) DO
    TRUNCATE TABLE rerun_plan_snapshot;

    INSERT INTO
        rerun_plan_snapshot (
            if_mt_oprn_date,
            bu_cd,
            sls_sum_id,
            frst_dy_of_wk,
            adjst_val,
            sls_qty,
            prom_perd,
            mkdn_rtio
        )
    SELECT
        s.d AS if_mt_oprn_date,
        t.bu_cd,
        t.sls_sum_id,
        PARSE_DATE('%Y%m%d', CAST(t.frst_dy_of_wk AS STRING)) AS frst_dy_of_wk,
        t.adjst_val,
        t.sls_qty,
        t.prom_perd,
        t.mkdn_rtio
    FROM `fr-prd-datalake.prd_dlk_serving_AGE.t_sme_sls_inv_pln_hist_wk_sls_sum_cdi`(
            CAST(s.d AS STRING)
        ) AS t
    WHERE t.bu_cd = target_bu_cd
        -- 08事業は地域別行(1, 2)が混在するため、999の行に限定する
        AND CAST(t.pln_rgn_cd AS STRING) = '999';

    ASSERT (SELECT COUNT(*) FROM rerun_plan_snapshot) > 0
    AS 'No plan snapshot rows returned for BU 08';
    -- キーの重複があれば、この断面を置き換えず停止する。
    ASSERT NOT EXISTS (
        SELECT 1
        FROM rerun_plan_snapshot
        GROUP BY if_mt_oprn_date, bu_cd, sls_sum_id, frst_dy_of_wk
        HAVING COUNT(*) > 1
    ) AS 'Duplicate snapshot key for BU 08';

    BEGIN TRANSACTION;

    DELETE FROM `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot`
    WHERE bu_cd = target_bu_cd
        AND if_mt_oprn_date = s.d;

    INSERT INTO
        `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot` (
            if_mt_oprn_date,
            bu_cd,
            sls_sum_id,
            frst_dy_of_wk,
            adjst_val,
            sls_qty,
            prom_perd,
            mkdn_rtio
        )
    SELECT
        if_mt_oprn_date,
        bu_cd,
        sls_sum_id,
        frst_dy_of_wk,
        adjst_val,
        sls_qty,
        prom_perd,
        mkdn_rtio
    FROM rerun_plan_snapshot;

    COMMIT TRANSACTION;
END FOR;
