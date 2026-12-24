-- BigQuery GoogleSQL | 26SS 評価対象の減少数チェック（参照のみ）
-- 本体の変更前に使用。既存の代表シーズン・部門を固定し、再分類の影響を混ぜない。
-- 単位は事業×販売集約。ALLは事業をまたいで延べ集計する。
-- M=MD 1/2/3、S=開始日、E=終了日。複数条件は必ず同じ配下単品で満たす。
-- 日付はDATE型を想定。NULLはその日付条件を満たさない。
WITH
-- 01. 販売集約とSKUの対応。タスク①の属性付与ロジックを再利用する。
sku_bridge AS (
    SELECT DISTINCT
        bu_cd,
        CAST(sls_sum_id AS STRING) AS sls_sum_id,
        itm_cd,
        dsply_clr_cd,
        dsply_sz_cd,
        dsply_le_cd
    FROM `fr-prd-age-cmn.wk_prep_ingr_master.w1_skus_in_sls_sku_20261208`
),

-- 02. 26SSのSKU属性。MDカテゴリは現行タスク①SQLで取得していない。
item_master AS (
    SELECT
        ms.bu_cd,
        ms.itm_cd,
        ms.dsply_clr_cd,
        ms.dsply_sz_cd,
        ms.dsply_le_cd,
        ms.sale_st_date,
        ms.sale_ed_date,
        ms.yr_cd,
        ms.ssn_cd,
        CONCAT(ma.display_department_cd, ': ', ma.display_department_name) AS dept_cd_name
    FROM `fr-prd-age-cmn.ingr_master.master_sku` AS ms
    INNER JOIN `fr-prd-age-cmn.ingr_master.master_attributes_item` AS ma
        USING (brand_cd, itm_cd)
    WHERE ms.yr_cd = 2026
        AND ms.ssn_cd IN ('1', '2')
),

-- 03. タスク①と同様、販売集約ごとにSKU数最多の年シーズン・部門を採用。
target_sls_sum AS (
    SELECT
        br.bu_cd,
        br.sls_sum_id,
        CONCAT(
            RIGHT(CAST(itm.yr_cd AS STRING), 2),
            CASE itm.ssn_cd
                WHEN '1' THEN 'Sp'
                WHEN '2' THEN 'Su'
            END
        ) AS yrssn,
        itm.dept_cd_name,
        COUNT(DISTINCT CONCAT(
            br.bu_cd, '|', br.itm_cd, '|', br.dsply_clr_cd, '|',
            br.dsply_sz_cd, '|', br.dsply_le_cd
        )) AS sku_count
    FROM sku_bridge AS br
    INNER JOIN item_master AS itm
        USING (bu_cd, itm_cd, dsply_clr_cd, dsply_sz_cd, dsply_le_cd)
    WHERE br.bu_cd IN ('01', '03', '04', '05', '07', '10')
    GROUP BY br.bu_cd, br.sls_sum_id, yrssn, itm.dept_cd_name
    QUALIFY ROW_NUMBER() OVER (
            PARTITION BY br.bu_cd, br.sls_sum_id
            ORDER BY sku_count DESC, yrssn DESC, itm.dept_cd_name
        ) = 1
),

get_md_ctgry AS (
    SELECT DISTINCT
        sku.bu_cd,
        sku.itm_cd,
        pln.md_ctgry
    FROM `fr-prd-datalake.prd_dlk_serving_AGE.t_sme_ofcl_pln_ssn_pln_area_pln_sum` AS pln
    INNER JOIN
        (
            SELECT DISTINCT
                pln_area_cd,
                bu_cd
            FROM `fr-stg-age-cmn.prdrpl_udd.m_age_pln_ptn_pln_area_bu`
        ) AS area
        ON pln.pln_area_cd = area.pln_area_cd
    INNER JOIN
        (
            SELECT DISTINCT
                bu_cd,
                itm_cd,
                pln_sum_id
            FROM `fr-prd-age-cmn.ingr_master.master_sku`
        )
            AS sku
        ON area.bu_cd = sku.bu_cd
            AND pln.pln_sum_id = sku.pln_sum_id
),

-- 添付版と同じ事業×単品キー。対象MDが一つでもあれば1行にする。
md_ok AS (
    SELECT DISTINCT
        bu_cd,
        itm_cd
    FROM get_md_ctgry
    WHERE md_ctgry IN ('1', '2', '3')
),

-- 既存の評価期間内で数量合計が正の集約。月初・月末にかかる週も含む。
base AS (
    SELECT
        p.bu_cd,
        p.sls_sum_id,
        t.yrssn
    FROM `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot` AS p
    JOIN target_sls_sum AS t USING (bu_cd, sls_sum_id)
    WHERE p.if_mt_oprn_date = DATE '2025-08-25'
        AND NOT STARTS_WITH(COALESCE(REGEXP_EXTRACT(t.dept_cd_name, r'^(\d+)'), ''), '8')
        AND (
            (t.yrssn = '26Sp' AND p.frst_dy_of_wk BETWEEN DATE '2025-10-27' AND DATE '2026-04-27')
            OR (
                t.yrssn = '26Su' AND p.frst_dy_of_wk BETWEEN DATE '2025-12-01' AND DATE '2026-05-25'
            )
        )
    GROUP BY p.bu_cd, p.sls_sum_id, t.yrssn
    HAVING SUM(p.sls_qty) > 0
),

-- 代表シーズンと同じ配下単品を判定。MD未取得の単品も比較元には残す。
item_flags AS (
    SELECT
        b.bu_cd,
        b.sls_sum_id,
        b.yrssn,
        m.itm_cd IS NOT NULL AS md_pass,
        CASE b.yrssn
            WHEN '26Sp' THEN i.sale_st_date BETWEEN DATE '2025-11-01' AND DATE '2025-12-31'
            WHEN '26Su' THEN i.sale_st_date BETWEEN DATE '2025-12-01' AND DATE '2026-02-28'
        END AS start_pass,
        CASE b.yrssn
            WHEN '26Sp' THEN i.sale_ed_date >= DATE '2026-07-31'
            WHEN '26Su' THEN i.sale_ed_date >= DATE '2026-08-31'
        END AS end_pass
    FROM base AS b
    JOIN sku_bridge AS br USING (bu_cd, sls_sum_id)
    JOIN item_master AS i USING (bu_cd, itm_cd, dsply_clr_cd, dsply_sz_cd, dsply_le_cd)
    LEFT JOIN md_ok AS m USING (bu_cd, itm_cd)
    WHERE (b.yrssn = '26Sp' AND i.ssn_cd = '1')
        OR (b.yrssn = '26Su' AND i.ssn_cd = '2')
),

-- 条件別に存在判定。開始OKの単品Aと終了OKの単品Bを合成しない。
flags AS (
    SELECT
        bu_cd,
        sls_sum_id,
        yrssn,
        COUNTIF(md_pass) > 0 AS m_ok,
        COUNTIF(start_pass) > 0 AS s_ok,
        COUNTIF(end_pass) > 0 AS e_ok,
        COUNTIF(md_pass AND start_pass) > 0 AS ms_ok,
        COUNTIF(md_pass AND end_pass) > 0 AS me_ok,
        COUNTIF(start_pass AND end_pass) > 0 AS se_ok,
        COUNTIF(md_pass AND start_pass AND end_pass) > 0 AS mse_ok
    FROM item_flags
    GROUP BY bu_cd, sls_sum_id, yrssn
),

counts AS (
    SELECT
        COALESCE(bu_cd, 'ALL') AS business,
        COALESCE(yrssn, 'ALL') AS season,
        COUNT(*) AS base_n,
        COUNTIF(m_ok) AS md_n,
        COUNTIF(s_ok) AS start_n,
        COUNTIF(e_ok) AS end_n,
        COUNTIF(ms_ok) AS md_start_n,
        COUNTIF(me_ok) AS md_end_n,
        COUNTIF(se_ok) AS dates_n,
        COUNTIF(mse_ok) AS final_n
    FROM flags
    GROUP BY GROUPING SETS ((bu_cd, yrssn), (bu_cd), (yrssn), ())
)

SELECT
    CASE business
        WHEN '01' THEN 'UQJP'
        WHEN '03' THEN 'FRCN'
        WHEN '04' THEN 'UQUS'
        WHEN '05' THEN 'FRLK'
        WHEN '07' THEN 'UQEU'
        WHEN '10' THEN 'UQTW'
        ELSE business
    END AS bu_name,
    season AS yrssn,
    base_n,
    md_n,
    md_start_n,
    final_n,
    -- 適用順 M → S → E。下記3件の合計が全体の減少数。
    base_n - md_n AS removed_md,
    md_n - md_start_n AS removed_start_after_md,
    md_start_n - final_n AS removed_end_after_md_start,
    base_n - final_n AS removed_total,
    ROUND(100 * SAFE_DIVIDE(base_n - final_n, base_n), 2) AS removed_pct,
    ROUND(100 * SAFE_DIVIDE(final_n, base_n), 2) AS retained_pct,
    -- 独立比較用。各列は指定した条件だけを適用した残存集約数。
    start_n,
    end_n,
    dates_n,
    md_end_n,
    base_n - dates_n AS removed_dates_only,
    md_n - final_n AS removed_dates_after_md,
    dates_n - final_n AS removed_md_after_dates
FROM counts
ORDER BY business != 'ALL', business, season != 'ALL', season
