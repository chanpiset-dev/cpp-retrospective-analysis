-- BigQuery GoogleSQL
-- ②-i: 2025-08-25断面の週別 adjst_val 分布と補正後計画ピーク周辺（±2週・複数ピーク対応）を出力する。
-- 出力粒度: 事業 × 年シーズン × 部門 × 販売集約 × 販売週
-- 入力: タスク①の sls_sum_weekly_sales_plan_snapshot と同じ中間テーブル。
--
-- 適用する対象条件:
--   * 対象事業: 01/03/04/05/07/10（UQJP/FRCN/UQUS/FRLK/UQEU/UQTW）
--   * 26Sp・26Su
--   * 80番台部門を除外（タスク①と同じSKU属性の代表部門）
--   * 2025-08-25断面に週次レコードが存在する販売集約
--
--   * 代表シーズン内で同一単品がMD 1〜3と販売開始・終了条件を満たすこと
-- カバー率7割は未適用。補正前数量の逆算は行わない。

CREATE OR REPLACE TABLE
`fr-dev-age.dev_tdse_cpp_retrospective.task_ii_i_sls_sum_weekly_adjustment` AS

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
        ma.core_category,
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
representative AS (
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

item_flags AS (
    SELECT
        b.bu_cd,
        b.sls_sum_id,
        b.yrssn,
        i.itm_cd,
        i.core_category,
        i.sale_st_date,
        i.sale_ed_date,
        m.itm_cd IS NOT NULL AS md_pass,
        CASE b.yrssn
            WHEN '26Sp' THEN i.sale_st_date BETWEEN DATE '2025-11-01' AND DATE '2025-12-31'
            WHEN '26Su' THEN i.sale_st_date BETWEEN DATE '2025-12-01' AND DATE '2026-02-28'
        END AS start_pass,
        CASE b.yrssn
            WHEN '26Sp' THEN i.sale_ed_date >= DATE '2026-07-31'
            WHEN '26Su' THEN i.sale_ed_date >= DATE '2026-08-31'
        END AS end_pass
    FROM representative AS b
    JOIN sku_bridge AS br USING (bu_cd, sls_sum_id)
    JOIN item_master AS i USING (bu_cd, itm_cd, dsply_clr_cd, dsply_sz_cd, dsply_le_cd)
    LEFT JOIN md_ok AS m USING (bu_cd, itm_cd)
    WHERE (b.yrssn = '26Sp' AND i.ssn_cd = '1')
        OR (b.yrssn = '26Su' AND i.ssn_cd = '2')
),

-- 対象単品のみから属性を付与。コアカテゴリは集約内で一意という前提。
eligible AS (
    SELECT
        bu_cd,
        sls_sum_id,
        yrssn,
        MIN(core_category) AS core_category,
        COUNT(DISTINCT itm_cd) AS eligible_item_count,
        MIN(sale_st_date) AS eligible_min_sale_st_date,
        MAX(sale_ed_date) AS eligible_max_sale_ed_date
    FROM item_flags
    WHERE md_pass AND start_pass AND end_pass
    GROUP BY bu_cd, sls_sum_id, yrssn
),

target_sls_sum AS (
    SELECT
        e.*,
        r.dept_cd_name
    FROM eligible AS e
    JOIN representative AS r USING (bu_cd, sls_sum_id, yrssn)
),

-- 04. 固定断面の週次スナップショットに属性を付与。
snapshot_base AS (
    SELECT
        p.bu_cd,
        CASE LPAD(p.bu_cd, 2, '0')
            WHEN '01' THEN 'UQJP'
            WHEN '03' THEN 'FRCN'
            WHEN '04' THEN 'UQUS'
            WHEN '05' THEN 'FRLK'
            WHEN '07' THEN 'UQEU'
            WHEN '10' THEN 'UQTW'
        END AS bu_name,
        p.sls_sum_id,
        t.yrssn,
        t.dept_cd_name,
        t.core_category,
        t.eligible_item_count,
        t.eligible_min_sale_st_date,
        t.eligible_max_sale_ed_date,
        p.if_mt_oprn_date AS snapshot_week,
        p.frst_dy_of_wk AS sales_week,
        p.adjst_val,
        p.sls_qty,
        p.prom_perd,
        p.mkdn_rtio
    FROM `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot` AS p
    INNER JOIN target_sls_sum AS t
        USING (bu_cd, sls_sum_id)
    WHERE p.if_mt_oprn_date = DATE '2025-08-25'
        AND p.bu_cd IN ('01', '03', '04', '05', '07', '10')
        AND NOT STARTS_WITH(
            COALESCE(REGEXP_EXTRACT(t.dept_cd_name, r'^(\d+)'), ''),
            '8'
        )
),

-- 05. 同一指数の連続週判定。断面・販売集約単位で週を比較する。
with_lag AS (
    SELECT
        *,
        LAG(adjst_val) OVER w AS prev_adjst_val,
        LAG(sales_week) OVER w AS prev_sales_week
    FROM snapshot_base
    WINDOW w AS (
        PARTITION BY bu_cd, sls_sum_id, snapshot_week
        ORDER BY sales_week
    )
),

with_run_id AS (
    SELECT
        *,
        SUM(CASE
            WHEN prev_sales_week IS NULL
                OR adjst_val IS NULL
                OR adjst_val IS DISTINCT FROM prev_adjst_val
                OR DATE_DIFF(sales_week, prev_sales_week, DAY) != 7
                THEN 1
            ELSE 0
        END) OVER (
            PARTITION BY bu_cd, sls_sum_id, snapshot_week
            ORDER BY sales_week
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS run_id
    FROM with_lag
),

with_run_length AS (
    SELECT
        *,
        COUNT(*) OVER (
            PARTITION BY bu_cd, sls_sum_id, snapshot_week, run_id
        ) AS run_length
    FROM with_run_id
),

-- 06. 指数区分と評価期間を付与。月初/月末にかかる週も含む。
classified AS (
    SELECT
        *,
        CASE
            WHEN yrssn = '26Sp'
                THEN sales_week BETWEEN DATE_TRUNC(DATE '2025-11-01', WEEK(MONDAY))
                    AND DATE_TRUNC(DATE '2026-04-30', WEEK(MONDAY))
            WHEN yrssn = '26Su'
                THEN sales_week BETWEEN DATE_TRUNC(DATE '2025-12-01', WEEK(MONDAY))
                    AND DATE_TRUNC(DATE '2026-05-31', WEEK(MONDAY))
            ELSE FALSE
        END AS in_eval,
        CASE
            WHEN adjst_val IS NULL THEN NULL
            WHEN adjst_val < 0.5 THEN '<0.5'
            WHEN adjst_val < 0.7 THEN '0.5-0.7'
            WHEN adjst_val <= 0.9 THEN '[0.7,0.9]'
            WHEN adjst_val < 1.1 THEN '(0.9,1.1)'
            WHEN adjst_val < 1.3 THEN '1.1-1.3'
            WHEN adjst_val < 1.5 THEN '1.3-1.5'
            WHEN adjst_val < 2 THEN '1.5-2'
            WHEN adjst_val < 3 THEN '2-3'
            WHEN adjst_val < 5 THEN '3-5'
            ELSE '>=5'
        END AS index_band,
        CASE
            -- Task 1 plan_weekly と同じ順序。数量ゼロ週も連続判定と分母に残す。
            WHEN sls_qty = 0 THEN '計画数量ゼロ'
            WHEN adjst_val > 0.9 AND adjst_val < 1.1 THEN '通常範囲'
            WHEN run_length >= 3 THEN '同値3週以上連続'
            WHEN prom_perd > 0 OR mkdn_rtio > 0 THEN '限定・売変'
            ELSE '意思入れあり'
        END AS reason
    FROM with_run_length
),

evaluation AS (
    SELECT
        *,
        reason = '意思入れあり' AS is_adjusted,
        ABS(adjst_val - 1) AS index_deviation,
        CASE
            WHEN adjst_val > 1 THEN '上方'
            WHEN adjst_val < 1 THEN '下方'
            ELSE '中立'
        END AS index_direction,
        MAX(sls_qty) OVER (
            PARTITION BY bu_cd, sls_sum_id, snapshot_week
        ) AS adjusted_plan_peak_qty
    FROM classified
    WHERE in_eval
    -- Task 2 のシーズン別評価期間内で Task 1 の plan_qty > 0 を適用。
    QUALIFY SUM(sls_qty) OVER (PARTITION BY bu_cd, sls_sum_id, snapshot_week) > 0
),

-- 07. 補正後計画数量が最大の週をピーク週とする。同値の週はすべてピーク週。
peak_weeks AS (
    SELECT
        bu_cd,
        sls_sum_id,
        snapshot_week,
        sales_week AS peak_week
    FROM evaluation
    WHERE sls_qty = adjusted_plan_peak_qty
        AND sls_qty IS NOT NULL
),

peak_summary AS (
    SELECT
        bu_cd,
        sls_sum_id,
        snapshot_week,
        COUNT(*) AS peak_week_count,
        STRING_AGG(FORMAT_DATE('%Y-%m-%d', peak_week), ',' ORDER BY peak_week)
            AS adjusted_plan_peak_weeks
    FROM peak_weeks
    GROUP BY bu_cd, sls_sum_id, snapshot_week
),

-- 08. 各週から最も近いピーク週までの差（週）。負は前、正は後。同距離は早い方のピークを採用。
nearest_peak AS (
    SELECT
        e.bu_cd,
        e.sls_sum_id,
        e.snapshot_week,
        e.sales_week,
        DIV(DATE_DIFF(e.sales_week, p.peak_week, DAY), 7) AS weeks_from_peak
    FROM evaluation AS e
    INNER JOIN peak_weeks AS p
        USING (bu_cd, sls_sum_id, snapshot_week)
    WHERE TRUE
    QUALIFY ROW_NUMBER() OVER (
            PARTITION BY e.bu_cd, e.sls_sum_id, e.snapshot_week, e.sales_week
            ORDER BY ABS(DATE_DIFF(e.sales_week, p.peak_week, DAY)), p.peak_week
        ) = 1
),

with_peak AS (
    SELECT
        e.*,
        n.weeks_from_peak,
        -- ピーク近傍: いずれかのピーク週の前後2週（±14日）
        COALESCE(ABS(n.weeks_from_peak) <= 2, FALSE) AS is_near_peak
    FROM evaluation AS e
    LEFT JOIN nearest_peak AS n
        USING (bu_cd, sls_sum_id, snapshot_week, sales_week)
)

SELECT
    e.bu_cd,
    e.bu_name,
    e.sls_sum_id,
    e.yrssn,
    e.dept_cd_name,
    e.core_category,
    e.eligible_item_count,
    e.eligible_min_sale_st_date,
    e.eligible_max_sale_ed_date,
    e.snapshot_week,
    e.sales_week,
    e.adjst_val,
    e.sls_qty, -- 補正後計画数量。補正前数量は取得・推定しない。
    e.prom_perd,
    e.mkdn_rtio,
    e.index_band,
    e.reason,
    e.is_adjusted,
    e.index_deviation,
    e.index_direction,
    e.adjusted_plan_peak_qty,
    p.peak_week_count,
    p.adjusted_plan_peak_weeks, -- 全ピーク週をカンマ区切りで保持
    e.weeks_from_peak,
    e.is_near_peak,
    COALESCE(e.weeks_from_peak = 0, FALSE) AS is_peak_week,
    -- 集約内にピーク近傍の意思入れあり週が1週でもあるか（集約単位の値を全週に付与）
    LOGICAL_OR(e.is_adjusted AND e.is_near_peak) OVER (
        PARTITION BY e.bu_cd, e.sls_sum_id, e.snapshot_week
    ) AS is_adjusted_near_peak
FROM with_peak AS e
LEFT JOIN peak_summary AS p
    USING (bu_cd, sls_sum_id, snapshot_week);
