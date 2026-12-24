-- BigQuery GoogleSQL
-- 目的：活用率算出用データ（usage_panel）を作成する。
--       計画側の意思入れ判定と当週発注の有無を販売集約・断面単位で結合する。
-- 出力粒度：事業 × 販売集約 × 計画断面（年シーズン・部門は販売集約ごとに一意）
-- 後続：02_calculate_usage_rate.sql が本テーブルを集計する。

CREATE OR REPLACE TABLE `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel` AS

WITH
-- ============================================================
-- 01. 販売集約・SKU紐付けマスタ（sku_bridge）
-- 目的：販売集約とSKU（単品・色・サイズ・レングス）の対応を取得する。
-- 入力：w1_skus_in_sls_sku_20261208（2026-12-08時点のマスタ）
-- 粒度：事業 × 販売集約 × SKU
-- 注意：断面・発注週ごとの対応履歴ではなく、単一時点の対応を使用する。
-- ============================================================
sku_bridge AS (
    SELECT DISTINCT
        bu_cd,          -- 事業コード
        -- brand_cd,       -- ブランドコード
        CAST(sls_sum_id AS STRING) AS sls_sum_id,     -- 販売集約ID
        itm_cd,         -- 単品コード
        dsply_clr_cd,          -- 色コード
        dsply_sz_cd,          -- サイズコード
        dsply_le_cd           -- レングスコード
    FROM
        `fr-prd-age-cmn.wk_prep_ingr_master.w1_skus_in_sls_sku_20261208`
),
-- ============================================================
-- 02. 単品属性マスタ（item_master）
-- 目的：26SS（2026年・シーズン1/2）のSKUと年・シーズン・部門属性を取得する。
-- 入力：master_sku、master_attributes_item
-- 粒度：事業 × ブランド × SKU（事業は国と1対1）
-- ============================================================

item_master AS (
    SELECT
        bu_cd,            -- 事業コード
        brand_cd,         -- ブランドコード
        cntry_cd,         -- 国コード
        itm_cd,           -- 単品コード
        dsply_clr_cd,     -- 色コード
        dsply_sz_cd,      -- サイズコード
        dsply_le_cd,      -- レングスコード
        ms.yr_cd,         -- 年コード
        ms.ssn_cd,        -- シーズンコード
        CONCAT(ma.display_department_cd, ': ', ma.display_department_name) dept_cd_name,  -- 部門（コード: 名称）
    FROM `fr-prd-age-cmn.ingr_master.master_sku` AS ms
    INNER JOIN `fr-prd-age-cmn.ingr_master.master_attributes_item` AS ma
        USING (brand_cd, itm_cd)
    WHERE
        ms.yr_cd = 2026
        AND ms.ssn_cd IN ('1', '2')
),

-- ============================================================
-- 03. 対象販売集約一覧（target_sls_sum）
-- 目的：26SSのSKUを含む販売集約を抽出し、年シーズン・部門を1つに決める。
--       複数の年シーズン・部門にまたがる場合はSKU数が最多の組合せを採用する。
-- 入力：sku_bridge、item_master
-- 粒度：事業 × 販売集約（一意）
-- ============================================================
target_sls_sum AS (
    SELECT
        br.bu_cd,        -- 事業コード
        br.sls_sum_id,   -- 販売集約ID
        CONCAT(
            RIGHT(CAST(itm.yr_cd AS STRING), 2),
            CASE
                WHEN itm.ssn_cd = '1' THEN 'Sp'
                WHEN itm.ssn_cd = '2' THEN 'Su'
                WHEN itm.ssn_cd = '3' THEN 'Fa'
                WHEN itm.ssn_cd = '4' THEN 'Wi'
            END
        ) AS yrssn,      -- 年シーズン
        itm.dept_cd_name, -- 部門
        COUNT(DISTINCT CONCAT(
            br.bu_cd, '|', br.itm_cd, '|', br.dsply_clr_cd, '|',
            br.dsply_sz_cd, '|', br.dsply_le_cd
        )) AS sku_count  -- 年シーズン・部門別SKU数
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
    -- SKU数が最多の行を採用。同数時はyrssn降順（暫定ルール）。
    QUALIFY ROW_NUMBER() OVER (
            PARTITION BY br.bu_cd, br.sls_sum_id
            ORDER BY sku_count DESC, yrssn DESC, itm.dept_cd_name
        ) = 1
),

-- ============================================================
-- 04. 対象週別販売計画（plan_filtered）
-- 目的：対象販売集約の計画履歴を抽出し、年シーズン・部門を付与する。
-- 入力：sls_sum_weekly_sales_plan_snapshot（断面蓄積）、target_sls_sum
-- 粒度：事業 × 販売集約 × 断面 × 販売週
-- ============================================================
plan_filtered AS (
    SELECT
        plan.bu_cd,            -- 事業コード
        plan.sls_sum_id,       -- 販売集約ID
        plan.if_mt_oprn_date,  -- 計画断面週(月曜)
        plan.frst_dy_of_wk,    -- 販売対象週(月曜)
        plan.adjst_val,        -- 意思入れ指数
        plan.sls_qty,          -- 週別計画数量
        plan.prom_perd,        -- 限定期間
        plan.mkdn_rtio,        -- 売変率
        trgt.yrssn,            -- 年シーズン
        trgt.dept_cd_name,     -- 部門
    FROM
        `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot` AS plan
    INNER JOIN
        target_sls_sum AS trgt
        USING (bu_cd, sls_sum_id)
    WHERE frst_dy_of_wk >= if_mt_oprn_date -- 計画断面以降の期間を絞る
),

-- ============================================================
-- 05. 前週情報の付与（plan_lag）
-- 目的：同一指数の連続判定に必要な前週情報を取得する。
-- 入力：plan_filtered
-- 粒度：事業 × 販売集約 × 断面 × 販売週
-- ============================================================
plan_lag AS (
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
        LAG(adjst_val) OVER w AS prev_adjst_val,     -- 前行の指数
        LAG(frst_dy_of_wk) OVER w AS prev_week           -- 前行の販売週
    FROM
        plan_filtered
    WINDOW w AS (
        PARTITION BY
            bu_cd,
            sls_sum_id,
            if_mt_oprn_date
        ORDER BY
            frst_dy_of_wk
    )
),

-- ============================================================
-- 06. 連続区間IDの付与（plan_run_id）
-- 目的：同一指数かつ7日間隔の週を同一区間にまとめる。
-- 入力：plan_lag
-- 粒度：事業 × 販売集約 × 断面 × 販売週
-- ============================================================
plan_run_id AS (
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
        ) AS run_id  -- 連続区間ID
    FROM
        plan_lag
),

-- ============================================================
-- 07. 連続週数の算出（plan_run_length）
-- 目的：各連続区間の週数を算出する。
-- 入力：plan_run_id
-- 粒度：事業 × 販売集約 × 断面 × 販売週
-- ============================================================
plan_run_length AS (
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
        ) AS run_length  -- 連続区間の週数
    FROM
        plan_run_id
),

-- ============================================================
-- 08. 週別意思入れ判定（plan_weekly）
-- 目的：条件0〜3のいずれかを満たす週を意思入れなしとする。
-- 入力：plan_run_length
-- 粒度：事業 × 販売集約 × 断面 × 販売週
-- 注意：is_adjusted は TRUE が意思入れあり。
-- ============================================================
plan_weekly AS (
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
        END AS is_adjusted  -- 意思入れありフラグ（TRUE=意思入れあり）
    FROM
        plan_run_length
),

-- ============================================================
-- 09. 断面別販売計画（plan_agg）
-- 目的：週別判定と計画数量を断面単位に集計する。
-- 入力：plan_weekly
-- 粒度：事業 × 販売集約 × 断面
-- 判定：1週でも意思入れありなら断面全体を意思入れありとする（暫定）。
-- ============================================================
plan_agg AS (
    SELECT
        bu_cd,
        sls_sum_id,
        if_mt_oprn_date,

        COUNT(*) AS plan_week_count,        -- 対象週数
        COUNTIF(is_adjusted) AS adjusted_week_count,    -- 意思入れあり週数
        COUNTIF(NOT is_adjusted) AS unadjusted_week_count,  -- 意思入れなし週数
        SAFE_DIVIDE(
            COUNTIF(is_adjusted),
            COUNT(*)
        ) AS adjustment_rate,        -- 意思入れ率
        LOGICAL_OR(is_adjusted) AS is_adjusted,              -- 断面の意思入れあり
        SUM(sls_qty) AS plan_qty,                -- 計画数量合計
        -- 属性情報（target_sls_sumで販売集約ごとに一意のため、MAXは値を変えない）
        MAX(yrssn) AS yrssn,
        MAX(dept_cd_name) AS dept_cd_name,
    FROM
        plan_weekly
    GROUP BY
        bu_cd,
        sls_sum_id,
        if_mt_oprn_date
),

-- ============================================================
-- 10. SKU別発注明細（order_lines）
-- 目的：有効な発注明細を26SS対象SKUに限定し、作成日・作成週を付与する。
-- 入力：t_sme_ord_hdr、t_sme_ord_dtlc、m_sme_cl、m_sme_sz、m_sme_lgth、item_master
-- 粒度：発注明細（キーの一意性は要確認）
-- ============================================================
order_lines AS (
    SELECT
        oh.itm_brnd_cd AS brand_cd,  -- ブランドコード
        oh.bu_cd,                    -- 事業コード
        DATE(oh.ord_create_date) AS ord_create_date,  -- 発注作成日
        DATE_TRUNC(
            DATE(oh.ord_create_date),
            WEEK(MONDAY)
        ) AS order_week,     -- 発注作成週（月曜）
        oh.itm_cd,                       -- 単品コード
        oh.ord_num,                      -- 発注番号
        oc.ord_dtl_num,                  -- 発注子番号
        cl.cl_shrt_cd AS dsply_clr_cd,   -- 色コード（表示用）
        sz.sz_shrt_cd AS dsply_sz_cd,    -- サイズコード（表示用）
        le.lgth_shrt_cd AS dsply_le_cd,  -- レングスコード（表示用）
        oc.ord_qty_pcs                   -- 発注数量
    FROM
        `fr-prd-datalake.prd_dlk_serving_AGE.t_sme_ord_hdr` oh
    INNER JOIN
        `fr-prd-datalake.prd_dlk_serving_AGE.t_sme_ord_dtlc` oc
        USING (ord_num)
    LEFT JOIN
        `fr-prd-datalake.prd_dlk_serving_AGE.m_sme_cl` cl
        USING (cl_cd, itm_brnd_cd)
    LEFT JOIN
        `fr-prd-datalake.prd_dlk_serving_AGE.m_sme_sz` sz
        USING (sz_cd, itm_brnd_cd)
    LEFT JOIN
        `fr-prd-datalake.prd_dlk_serving_AGE.m_sme_lgth` le
        USING (lgth_cd, itm_brnd_cd)
    -- 26SS対象SKUに限定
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
        oh.del_flg_src_tbl = '0'          -- 削除済みヘッダーを除外
        AND oc.del_flg_src_tbl = '0'      -- 削除済み明細を除外
        AND oh.ord_prcs_cd = '0005'       -- 発注処理区分
        AND oh.ord_sts_cd IN (            -- 有効とみなす発注ステータス
            '0003', -- Register Approved
            '0005', -- Register Vendor Accepted
            '0006', -- Register Vendor Rejected
            '0009', -- Update Approved
            '0011', -- Update Vendor Accepted
            '0012', -- Update Vendor Rejected
            '0018', -- Closed
            '0019', -- Register Approval Not Required
            '0020', -- Update Approval Not Required
            '0021', -- Allocated
            '0022' -- Delete Approval Not Required
        )
        AND oc.ord_qty_pcs > 0            -- 正の発注数量のみ
),

-- ============================================================
-- 11. 販売集約への変換（order_mapped）
-- 目的：SKU対応（sku_bridge）から発注明細に販売集約IDを付与する。
-- 入力：order_lines、sku_bridge
-- 粒度：発注明細 × 販売集約
-- ============================================================
order_mapped AS (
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
        bridge.sls_sum_id   -- 販売集約ID
    FROM
        order_lines AS orders
    INNER JOIN
        sku_bridge AS bridge
        ON orders.bu_cd = bridge.bu_cd
            AND orders.itm_cd = bridge.itm_cd
            AND orders.dsply_clr_cd = bridge.dsply_clr_cd
            AND orders.dsply_sz_cd = bridge.dsply_sz_cd
            AND orders.dsply_le_cd = bridge.dsply_le_cd
),

-- ============================================================
-- 12. SKU別週次発注集計（order_sku_agg）
-- 目的：同一SKUの発注明細数量を合算する。
-- 入力：order_mapped
-- 粒度：事業 × 販売集約 × 発注週 × SKU
-- ============================================================
order_sku_agg AS (
    SELECT
        bu_cd,
        sls_sum_id,
        order_week,
        itm_cd,
        dsply_clr_cd,
        dsply_sz_cd,
        dsply_le_cd,
        SUM(ord_qty_pcs) AS sku_order_qty  -- SKU別発注数量
    FROM
        order_mapped
    GROUP BY
        bu_cd,
        sls_sum_id,
        order_week,
        itm_cd,
        dsply_clr_cd,
        dsply_sz_cd,
        dsply_le_cd
),

-- ============================================================
-- 13. 週別販売集約発注（order_agg）
-- 目的：販売集約別の発注数量と発注有無を算出する。
-- 入力：order_sku_agg
-- 粒度：事業 × 販売集約 × 発注週
-- ============================================================
order_agg AS (
    SELECT
        bu_cd,
        sls_sum_id,
        order_week,

        SUM(sku_order_qty) AS order_qty,          -- 発注数量合計
        -- COUNTIF(sku_order_qty > 0)  AS ordered_sku_count,  -- 正数量のSKU数
        COUNTIF(sku_order_qty > 0) > 0 AS has_order         -- 発注ありフラグ
    FROM
        order_sku_agg
    GROUP BY
        bu_cd,
        sls_sum_id,
        order_week
),

-- ============================================================
-- 14. 活用率算出用データ（usage_panel）
-- 目的：計画を母集団として保持し、断面週と同じ週の発注有無を付与する。
--       活用（意思入れなし）の判定はis_adjustedで行い、02で集計する。
-- 入力：plan_agg、order_agg
-- 粒度：事業 × 販売集約 × 断面
-- 注意：計画数量0の断面は母集団から除外する。
-- 注意：発注が結合できない断面は発注なしとして扱う。
-- ============================================================
usage_panel AS (
    SELECT
        plan.bu_cd,            -- 事業コード
        plan.sls_sum_id,       -- 販売集約ID
        plan.yrssn,            -- 年シーズン
        plan.dept_cd_name,     -- 部門
        DATE_TRUNC(
            plan.if_mt_oprn_date,
            WEEK(MONDAY)
        ) AS if_mt_oprn_date,   -- 断面週（月曜）

        -- 計画側
        plan.plan_week_count, -- 全対象週数
        plan.adjusted_week_count, -- 意思入れあり週数
        plan.unadjusted_week_count, -- 意思入れなし週数
        plan.adjustment_rate, -- 意思入れ率（週の割合）
        plan.is_adjusted, -- 意思入れありフラグ（TRUE=意思入れあり）
        plan.plan_qty, -- 計画数量

        -- 発注側
        COALESCE(orders.order_qty, 0) AS order_qty, -- 発注数量
        -- COALESCE(orders.ordered_sku_count, 0) AS ordered_sku_count, -- 発注SKU数
        COALESCE(orders.has_order, FALSE) AS has_order, -- 発注ありフラグ
    FROM
        plan_agg AS plan
    LEFT JOIN
        order_agg AS orders
        ON plan.bu_cd = orders.bu_cd
            AND plan.sls_sum_id = orders.sls_sum_id
            AND DATE_TRUNC(plan.if_mt_oprn_date, WEEK(MONDAY)) = orders.order_week
    WHERE plan_qty > 0  -- 計画数量0の断面を除外
)

SELECT
    bu_cd,
    CASE LPAD(CAST(bu_cd AS STRING), 2, '0')
        WHEN '01' THEN 'UQJP'
        WHEN '03' THEN 'FRCN'
        WHEN '04' THEN 'UQUS'
        WHEN '05' THEN 'FRKR'
        WHEN '06' THEN 'UQHK'
        WHEN '07' THEN 'UQEU'
        WHEN '08' THEN 'UQSG'
        WHEN '10' THEN 'UQTW'
        WHEN '11' THEN 'UQTH'
        WHEN '12' THEN 'FRPH'
        WHEN '13' THEN 'FRID'
        WHEN '14' THEN 'UQAU'
        WHEN '17' THEN 'UQCD'
        WHEN '25' THEN 'UQVN'
        WHEN '27' THEN 'UQMY'
        WHEN '36' THEN 'UQIN'
        WHEN '60' THEN 'GUJP'
        WHEN '61' THEN 'GUCN'
        WHEN '62' THEN 'GUTW'
        WHEN '63' THEN 'GUHK'
    END AS bu_name,
    sls_sum_id,
    yrssn,
    dept_cd_name,
    if_mt_oprn_date,
    plan_week_count,
    adjusted_week_count,
    unadjusted_week_count,
    adjustment_rate,
    is_adjusted,
    plan_qty,
    order_qty,
    -- ordered_sku_count,
    has_order
FROM
    usage_panel
