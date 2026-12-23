# 02. 活用率算出用データの作成（usage_panel）

## 目次

- [1. 目的](#1-目的)
- [2. 前提・参照元](#2-前提参照元)
  - [2.1 使用テーブル](#21-使用テーブル)
- [3. 処理フロー](#3-処理フロー)
  - [3.1 全体像](#31-全体像)
  - [3.2 詳細フロー（CTE単位）](#32-詳細フローcte単位)
- [4. 出力テーブル設計](#4-出力テーブル設計)
  - [4.1 usage_panel](#41-usage_panel)
- [5. 処理内容（CTE別）](#5-処理内容cte別)
  - [5.1 対象販売集約の決定（01〜03）](#51-対象販売集約の決定0103)
  - [5.2 計画側の意思入れ判定（04〜09）](#52-計画側の意思入れ判定0409)
  - [5.3 発注側の集計（10〜13）](#53-発注側の集計1013)
  - [5.4 計画と発注の結合（14）](#54-計画と発注の結合14)
- [6. 設計上のポイント](#6-設計上のポイント)
- [7. 実行条件・運用](#7-実行条件運用)
- [8. 実行後の確認](#8-実行後の確認)
  - [8.1 確認クエリ](#81-確認クエリ)
  - [8.2 確認項目](#82-確認項目)

## 1. 目的

- 計画側の意思入れ判定と、断面週の発注有無を、**事業 × 販売集約 × 計画断面**の粒度で結合する。
- 作成した `usage_panel` を、活用率の集計（[03_usage_rate_sql02.md](03_usage_rate_sql02.md)・[02_calculate_usage_rate.sql](../../sql/02_calculate_usage_rate.sql)）の入力にする。
- 入力
  - 計画：[01_plan_snapshot.md](01_plan_snapshot.md) で蓄積した断面テーブル（関連SQLは同文書を参照）
  - 発注：発注ヘッダー・明細
  - 対応：販売集約・SKU紐付けマスタ、単品属性マスタ

## 2. 前提・参照元

| 項目 | 内容 |
|---|---|
| 顧客設計 | [プレ26SS集約別販売計画の振り返り分析](https://fastretailing365.sharepoint.com/sites/0AH3qBwrde1PTUk9PVA/Shared%20Documents/Forms/AllItems.aspx?viewid=2b580623%2D2711%2D4999%2D92ce%2Dd37083e5bc8c&id=%2Fsites%2F0AH3qBwrde1PTUk9PVA%2FShared%20Documents%2F10%5FCDF%2F03%5F%E5%9F%BA%E7%A4%8E%E5%88%86%E6%9E%90%E3%83%BB%E6%A4%9C%E8%A8%BC%5FBasic%20analysis%5Fverification%2F25%5F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90%2F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90%5F%E5%88%86%E6%9E%90%E5%89%8D%E6%8F%90%E3%81%AB%E8%A9%95%E4%BE%A1%E6%9C%9F%E9%96%93%E3%82%92%E8%BF%BD%E5%8A%A0%2Emd&parent=%2Fsites%2F0AH3qBwrde1PTUk9PVA%2FShared%20Documents%2F10%5FCDF%2F03%5F%E5%9F%BA%E7%A4%8E%E5%88%86%E6%9E%90%E3%83%BB%E6%A4%9C%E8%A8%BC%5FBasic%20analysis%5Fverification%2F25%5F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90)（意思入れ判定・活用率の定義） |
| 実行SQL | [01_create_usage_panel.sql](../../sql/01_create_usage_panel.sql) |
| 出力テーブル | `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel` |
| 作成方式 | `CREATE OR REPLACE TABLE`（実行のたびに全件作り直す） |
| 対象シーズン | 26SS（`yr_cd = 2026 AND ssn_cd IN ('1', '2')`） |
| 計画の地域 | 断面蓄積は `pln_rgn_cd = '999'` のみ保存済み。本SQLで地域（`pln_rgn_cd`）の合算は行わない |

### 2.1 使用テーブル

| 区分 | 物理名 | 用途 |
|---|---|---|
| 計画 | `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot` | 断面別の週次計画履歴 |
| 対応 | `fr-prd-age-cmn.wk_prep_ingr_master.w1_skus_in_sls_sku_20261208` | 販売集約とSKUの対応（2026-12-08時点） |
| 属性 | `fr-prd-age-cmn.ingr_master.master_sku` | SKUの年・シーズン |
| 属性 | `fr-prd-age-cmn.ingr_master.master_attributes_item` | 単品の部門 |
| 発注 | `fr-prd-datalake.prd_dlk_serving_AGE.t_sme_ord_hdr` | 発注ヘッダー |
| 発注 | `fr-prd-datalake.prd_dlk_serving_AGE.t_sme_ord_dtlc` | 発注明細 |
| 発注 | `fr-prd-datalake.prd_dlk_serving_AGE.m_sme_cl` | 色コードの変換 |
| 発注 | `fr-prd-datalake.prd_dlk_serving_AGE.m_sme_sz` | サイズコードの変換 |
| 発注 | `fr-prd-datalake.prd_dlk_serving_AGE.m_sme_lgth` | レングスコードの変換 |

## 3. 処理フロー

### 3.1 全体像

後続の活用率集計SQLは [02_calculate_usage_rate.sql](../../sql/02_calculate_usage_rate.sql)、説明書は [03_usage_rate_sql02.md](03_usage_rate_sql02.md) を参照。

```mermaid
flowchart LR
    M[SKU対応・単品属性マスタ] --> T[対象販売集約<br/>26SSのSKUを含む集約]
    T --> P[計画側<br/>断面ごとに意思入れ判定]
    S[断面蓄積<br/>plan_snapshot] --> P
    O[発注ヘッダー・明細] --> OA[発注側<br/>販売集約・発注週ごとに集計]
    M --> OA
    P --> U[usage_panel<br/>事業 × 販売集約 × 断面]
    OA -->|断面週 = 発注週で結合| U
    U --> R[usage_rateの集計]
```

### 3.2 詳細フロー（CTE単位）

```mermaid
flowchart TD
    subgraph MST["共通マスタ"]
        C01["01 sku_bridge<br/>販売集約とSKUの対応"]
        C02["02 item_master<br/>26SSのSKU・年シーズン・部門"]
    end

    subgraph PLN["計画側"]
        SNP["plan_snapshot<br/>断面蓄積済み"]
        subgraph TGT["対象販売集約の特定"]
            C03["03 target_sls_sum<br/>対象販売集約"]
        end
        C04["04 plan_filtered<br/>対象週の計画"]
        subgraph WK["週別意思入れ判定"]
            C05["05 plan_lag<br/>前週の指数・週"]
            C06["06 plan_run_id<br/>連続区間ID"]
            C07["07 plan_run_length<br/>連続週数"]
            C08["08 plan_weekly<br/>週別の意思入れ判定"]
        end
        C09["09 plan_agg<br/>断面別の計画"]
    end

    subgraph ORD["発注側"]
        HDR["発注ヘッダー"]
        DTL["発注明細"]
        C10["10 order_lines<br/>SKU別発注明細"]
        C11["11 order_mapped<br/>販売集約へ変換"]
        C12["12 order_sku_agg<br/>SKU別週次発注"]
        C13["13 order_agg<br/>販売集約・週別発注"]
    end

    C14["14 usage_panel<br/>計画と発注を結合"]

    C01 --> C03
    C02 --> C03
    C03 --> C04
    SNP --> C04
    C04 --> C05 --> C06 --> C07 --> C08 --> C09 --> C14
    HDR --> C10
    DTL --> C10
    C02 --> C10
    C10 --> C11
    C01 --> C11
    C11 --> C12 --> C13 --> C14
```

## 4. 出力テーブル設計

### 4.1 usage_panel

- 1行の意味：1つの計画断面における、1事業・1販売集約の意思入れ判定と、断面週の発注有無
- 論理キー：`bu_cd` × `sls_sum_id` × `if_mt_oprn_date`
- 母集団：計画を基準とする（計画数量が0の断面は除く）

| カラム | 型 | 意味 | 作成元 |
|---|---|---|---|
| `bu_cd` | STRING | 事業コード | 計画 |
| `bu_name` | STRING | 事業名（例：01 = UQJP） | 事業コードから変換 |
| `sls_sum_id` | STRING | 販売集約ID | 計画 |
| `yrssn` | STRING | 年シーズン（例：26Sp） | 対象販売集約 |
| `dept_cd_name` | STRING | 部門（コード: 名称） | 対象販売集約 |
| `if_mt_oprn_date` | DATE | 計画断面週（月曜） | 計画 |
| `plan_week_count` | INT64 | 対象週数 | 断面内の販売週の件数 |
| `adjusted_week_count` | INT64 | 意思入れあり週数 | 週別判定がTRUEの件数 |
| `unadjusted_week_count` | INT64 | 意思入れなし週数 | 週別判定がFALSEの件数 |
| `adjustment_rate` | FLOAT64 | 意思入れ率（週の割合） | 意思入れあり週数 ÷ 対象週数 |
| `is_adjusted` | BOOL | 意思入れありフラグ（TRUE = あり） | 1週でもありならTRUE |
| `plan_qty` | NUMERIC | 計画数量（断面内の合計） | 週別計画数量の合計 |
| `order_qty` | NUMERIC | 断面週の発注数量 | 発注（なければ0） |
| `has_order` | BOOL | 発注ありフラグ | 発注（なければFALSE） |

## 5. 処理内容（CTE別）

### 5.1 対象販売集約の決定（01〜03）

| No | CTE | 内容 | 補足 |
|---|---|---|---|
| 01 | `sku_bridge` | 販売集約とSKU（`bu_cd`・`itm_cd`・`dsply_clr_cd`・`dsply_sz_cd`・`dsply_le_cd`）の対応を重複なしで取得する | 断面・発注週ごとの履歴は使わず、2026-12-08時点の1つの対応を使う |
| 02 | `item_master` | 26SSのSKUを取得し、年・シーズン・部門を付与する | 対象は `yr_cd = 2026 AND ssn_cd IN ('1', '2')`。部門は `display_department_cd: display_department_name` |
| 03 | `target_sls_sum` | 26SSのSKUを1つ以上含む販売集約を対象とし、年シーズン・部門を販売集約ごとに1つに決める | SKU数（`bu_cd`・`itm_cd`・`dsply_clr_cd`・`dsply_sz_cd`・`dsply_le_cd` の重複なし件数）が最多の組合せを採用。同数なら年シーズン降順、部門名の順（暫定） |

### 5.2 計画側の意思入れ判定（04〜09）

| No | CTE | 内容 | 補足 |
|---|---|---|---|
| 04 | `plan_filtered` | 断面蓄積から対象販売集約の計画を抽出する | 対象週は `frst_dy_of_wk >= if_mt_oprn_date`（断面以降） |
| 05 | `plan_lag` | 販売集約・断面ごとに販売週順に並べ、前週の指数・販売週を付与する | |
| 06 | `plan_run_id` | 前週と指数が同じで、前週の翌週（1週間隔）にあたる週を、同一の連続区間にまとめる | |
| 07 | `plan_run_length` | 連続区間ごとの週数（`run_length`）を求める | |
| 08 | `plan_weekly` | 週ごとに意思入れあり・なし（`is_adjusted`）を判定する | 判定条件は下表 |
| 09 | `plan_agg` | 週別の判定を販売集約・断面に集計する | 1週でも意思入れありなら断面全体を意思入れありとする（暫定）。計画数量は断面内の合計 |

- 次の条件のいずれかを満たす週を**意思入れなし**（`is_adjusted = FALSE`）とする。それ以外は意思入れあり。

| 条件 | 内容 | 判定式 | 備考 |
|---|---|---|---|
| 0 | 計画数量が0の週 | `sls_qty = 0` | 計画がない週は意思入れなしとする |
| 1 | 意思入れ指数が許容範囲内の週（境界を除く） | `adjst_val > 0.9 AND adjst_val < 1.1` | 顧客設計：0.9 < 意思入れ指数 < 1.1 |
| 2 | 同一の意思入れ指数が3週以上連続している週 | `run_length >= 3` | システム側で自動的に入った意思入れの補足（顧客設計）。連続は1週間隔かつ同一指数 |
| 3 | 限定または売変プロモの週 | `prom_perd > 0 OR mkdn_rtio > 0` | この週は意思入れ指数が必ず入るため、意思入れを無視する（顧客設計） |

### 5.3 発注側の集計（10〜13）

| No | CTE | 内容 | 補足 |
|---|---|---|---|
| 10 | `order_lines` | 有効な発注明細を26SSの対象SKUに限定して取得し、発注作成日（`ord_create_date`）とその週の月曜（`order_week`）を付与する | 色・サイズ・レングスはマスタで表示用コードに変換。抽出条件は下表 |
| 11 | `order_mapped` | SKUで `sku_bridge` と結合し、販売集約IDを付与する | |
| 12 | `order_sku_agg` | 事業・販売集約・発注週・SKUごとに発注数量を合算する | 同一SKUの複数明細はここで合算 |
| 13 | `order_agg` | 事業・販売集約・発注週ごとに発注数量の合計（`order_qty`）と発注ありフラグ（`has_order`）を求める | 正の数量のSKUが1つ以上でTRUE |

- 10 の抽出条件

| 項目 | 条件 |
|---|---|
| ヘッダー・明細の削除フラグ（`del_flg_src_tbl`） | `'0'` |
| 発注処理区分（`ord_prcs_cd`） | `'0005'` |
| 発注ステータス（`ord_sts_cd`） | `'0003'`・`'0005'`・`'0006'`・`'0009'`・`'0011'`・`'0012'`・`'0018'`・`'0019'`・`'0020'`・`'0021'`・`'0022'` |
| 発注数量（`ord_qty_pcs`） | 0超 |

### 5.4 計画と発注の結合（14）

| No | CTE | 内容 | 補足 |
|---|---|---|---|
| 14 | `usage_panel` | 計画（`plan_agg`）を基準に発注（`order_agg`）を LEFT JOIN する | 結合キーは `bu_cd`・`sls_sum_id`・断面週 = 発注週。発注が結合できない断面は発注なし（数量0、`has_order = FALSE`）。計画数量0の断面は除外。最終出力で事業名（`bu_name`）を付与 |

## 6. 設計上のポイント

- 計画を母集団として保持し、発注は断面週の有無のみを付与する。
- 意思入れの判定（`is_adjusted`）と発注の判定（`has_order`）は独立した列として持つ。活用・発注ありの組合せは [02_calculate_usage_rate.sql](../../sql/02_calculate_usage_rate.sql) で集計する。
- 活用（意思入れなし）の判定は `is_adjusted = FALSE` で行う。
- 断面蓄積は論理キー（`if_mt_oprn_date` × `bu_cd` × `sls_sum_id` × `frst_dy_of_wk`）で一意のため、計画側の行は増殖しない。
- 販売集約と年シーズン・部門は1対1で決める（03）。後続のCTEでは `MAX` で参照しても値は変わらない。
- 発注と計画の紐付けは、販売集約を経由する。SKUから直接、販売集約へ変換する。

## 7. 実行条件・運用

- 実行順
  1. [01_plan_snapshot.md](01_plan_snapshot.md) の断面蓄積（[02_insert_plan_snapshot.sql](../../sql/create_plan_snapshot/02_insert_plan_snapshot.sql)）
  2. [01_create_usage_panel.sql](../../sql/01_create_usage_panel.sql)
  3. [02_calculate_usage_rate.sql](../../sql/02_calculate_usage_rate.sql)
- 断面蓄積を再実行した場合は、[01_create_usage_panel.sql](../../sql/01_create_usage_panel.sql) と [02_calculate_usage_rate.sql](../../sql/02_calculate_usage_rate.sql) を再実行する。
- 実行のたびに `usage_panel` を全件作り直す。

## 8. 実行後の確認

### 8.1 確認クエリ

```sql
-- 論理キーの重複（0件であること）
SELECT
    bu_cd, sls_sum_id, if_mt_oprn_date,
    COUNT(*) AS duplicate_count
FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel`
GROUP BY bu_cd, sls_sum_id, if_mt_oprn_date
HAVING COUNT(*) > 1;

-- 計画数量0以下の行（0件であること）
SELECT COUNT(*) AS invalid_rows
FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel`
WHERE plan_qty <= 0;

-- 週数の整合（0件であること）
SELECT COUNT(*) AS invalid_rows
FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel`
WHERE plan_week_count != adjusted_week_count + unadjusted_week_count;

-- 事業名が未設定の事業（0件であること）
SELECT DISTINCT bu_cd
FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel`
WHERE bu_name IS NULL;

-- 事業別の断面数・行数・発注ありの件数
SELECT
    bu_cd, bu_name,
    COUNT(DISTINCT if_mt_oprn_date) AS snapshot_count,
    COUNT(*) AS row_count,
    COUNTIF(has_order) AS ordered_rows
FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel`
GROUP BY bu_cd, bu_name
ORDER BY bu_cd;
```

### 8.2 確認項目

| 確認 | 期待 | 結果 |
|---|---|:---:|
| 論理キーの重複 | 0件 | ☑ |
| 計画数量0以下の行 | 0件 | ☑ |
| 週数の整合（対象週数 = あり + なし） | 0件 | ☑ |
| 事業名（`bu_name`）が未設定の事業 | なし | ☑ |
| 事業別の断面数 | すべての事業で75 | ☑ |
