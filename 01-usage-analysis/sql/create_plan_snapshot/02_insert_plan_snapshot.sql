DECLARE start_date DATE DEFAULT DATE_TRUNC(DATE '2025-05-01', WEEK(MONDAY));
DECLARE end_date DATE DEFAULT DATE_TRUNC(DATE '2026-10-01', WEEK(MONDAY));

-- 再実行時の重複防止
DELETE FROM `{{plan_snapshot}}`
WHERE if_mt_oprn_date BETWEEN start_date AND end_date;

-- 月曜断面を生成
FOR s IN (
    SELECT d
    FROM UNNEST(
            GENERATE_DATE_ARRAY(start_date, end_date, INTERVAL 7 DAY)
        ) AS d
    ORDER BY d
) DO

    -- TVFから取得し、断面日を付与して直接保存
    INSERT INTO
        `{{plan_snapshot}}` (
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
    -- 08事業のみ地域別行(1, 2)が混在するため、999の行に限定する
    WHERE CAST(t.pln_rgn_cd AS STRING) = '999';

END FOR;
