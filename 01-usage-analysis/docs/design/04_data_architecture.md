# 04. データ構成（全体フロー・ER図・使用テーブル）

## 目次

- [1. 目的・対象範囲](#1-目的対象範囲)
- [2. 分析データの全体フロー](#2-分析データの全体フロー)
- [3. データモデル・ER図](#3-データモデルer図)
  - [3.1 粒度と論理キー](#31-粒度と論理キー)
  - [3.2 ER図](#32-er図)
- [4. 使用テーブル一覧](#4-使用テーブル一覧)
  - [4.1 参照元（データレイク・共通マスタ）](#41-参照元データレイク共通マスタ)
  - [4.2 本分析で作成するテーブル](#42-本分析で作成するテーブル)
- [5. SQLの実行順と入出力関係](#5-sqlの実行順と入出力関係)
- [6. 前提・対象外事項](#6-前提対象外事項)

## 1. 目的・対象範囲

- 分析で扱うデータの**全体像**（流れ・関係・参照先）を一か所で確認できるようにする。
- 各処理の詳細は、次の章を参照する。本章では繰り返さない。

| 内容 | 参照先 |
|---|---|
| 断面蓄積（plan_snapshot） | [01_plan_snapshot.md](01_plan_snapshot.md) |
| 活用率算出用データ（usage_panel） | [02_usage_panel_sql01.md](02_usage_panel_sql01.md) |
| 活用率の集計（usage_rate） | [03_usage_rate_sql02.md](03_usage_rate_sql02.md) |

## 2. 分析データの全体フロー

```mermaid
flowchart LR
    subgraph SRC["参照元（読み取りのみ）"]
        TVF["計画履歴TVF<br/>断面日を指定して取得"]
        MST["共通マスタ<br/>SKU・単品属性・販売集約対応"]
        ORD["発注<br/>ヘッダー・明細・コード変換"]
    end

    subgraph DEV["作成テーブル（dev_tdse_cpp_retrospective）"]
        SNP["plan_snapshot<br/>事業 × 販売集約 × 販売週 × 断面"]
        PNL["usage_panel<br/>事業 × 販売集約 × 断面"]
        RATE["usage_rate<br/>事業 × 年シーズン × 部門 × 断面"]
    end

    DASH["ダッシュボード<br/>Streamlit"]

    TVF -->|断面ごとに蓄積| SNP
    SNP --> PNL
    MST --> PNL
    ORD --> PNL
    PNL --> RATE
    RATE -->|読み取りのみ| DASH
```

- 計画は断面ごとに蓄積し、発注と結合して `usage_panel` を作る。
- `usage_rate` は集計済みのため、ダッシュボードは参照のみを行う。ダッシュボードからSQLは実行しない。

## 3. データモデル・ER図

### 3.1 粒度と論理キー

| テーブル | 1行の意味 | 論理キー | 詳細 |
|---|---|---|---|
| `plan_snapshot` | 1断面・1事業・1販売集約・1販売週の計画 | `if_mt_oprn_date` × `bu_cd` × `sls_sum_id` × `frst_dy_of_wk` | [第1章 4.1](01_plan_snapshot.md#41-plan_snapshot) |
| `usage_panel` | 1断面・1事業・1販売集約の意思入れ判定と発注有無 | `bu_cd` × `sls_sum_id` × `if_mt_oprn_date` | [第2章 4.1](02_usage_panel_sql01.md#41-usage_panel) |
| `usage_rate` | 1断面・1事業・1年シーズン・1部門の活用率 | `bu_cd` × `yr_ssn` × `department_cd` × `if_mt_oprn_date` | [第3章 5.1](03_usage_rate_sql02.md#51-usage_rate) |

### 3.2 ER図

結合に使うキーを示す。カラムの全量は各章を参照する。

```mermaid
erDiagram
    plan_snapshot {
        DATE if_mt_oprn_date PK
        STRING bu_cd PK
        STRING sls_sum_id PK
        DATE frst_dy_of_wk PK
    }
    sku_bridge {
        STRING bu_cd
        STRING sls_sum_id
        STRING itm_cd
        STRING dsply_clr_cd
        STRING dsply_sz_cd
        STRING dsply_le_cd
    }
    item_master {
        STRING bu_cd
        STRING itm_cd
        STRING dsply_clr_cd
        STRING dsply_sz_cd
        STRING dsply_le_cd
    }
    order_lines {
        STRING bu_cd
        STRING itm_cd
        STRING dsply_clr_cd
        STRING dsply_sz_cd
        STRING dsply_le_cd
        DATE order_week
    }
    usage_panel {
        STRING bu_cd PK
        STRING sls_sum_id PK
        DATE if_mt_oprn_date PK
        STRING yrssn
        STRING dept_cd_name
    }
    usage_rate {
        STRING bu_cd PK
        STRING yr_ssn PK
        STRING department_cd PK
        DATE if_mt_oprn_date PK
    }

    sku_bridge ||--o{ item_master : "SKU"
    sku_bridge ||--o{ order_lines : "SKU"
    sku_bridge ||--o{ plan_snapshot : "対象販売集約（bu_cd, sls_sum_id）"
    usage_panel ||--|{ plan_snapshot : "週別計画を集計（bu_cd, sls_sum_id, 断面）"
    usage_panel |o--o{ order_lines : "発注を集計（bu_cd, sls_sum_id, 断面週 = 発注週）"
    usage_rate ||--|{ usage_panel : "集計（bu_cd, yrssn, dept_cd_name, 断面）"
```

- `sku_bridge`、`item_master`、`order_lines` は `usage_panel` 作成SQL内の中間データ（CTE）であり、テーブルとしては保存しない。
- SKUは `bu_cd`・`itm_cd`・`dsply_clr_cd`・`dsply_sz_cd`・`dsply_le_cd` の組合せで特定する。
- `usage_panel` の `yrssn`・`dept_cd_name` は、`usage_rate` で `yr_ssn`・`department_cd` に改名する。

## 4. 使用テーブル一覧

### 4.1 参照元（データレイク・共通マスタ）

| 区分 | dataset | 物理名 | 用途・説明 | 使用するSQL |
|---|---|---|---|---|
| 計画 | `fr-prd-datalake.prd_dlk_serving_AGE` | `t_sme_sls_inv_pln_hist_wk_sls_sum_cdi` | 販売集約別の週次計画履歴（TVF）。断面日を引数に取得 | [02_insert_plan_snapshot.sql](../../sql/create_plan_snapshot/02_insert_plan_snapshot.sql)、[99_rerun_plan_snapshot_bu08.sql](../../sql/create_plan_snapshot/99_rerun_plan_snapshot_bu08.sql) |
| 対応 | `fr-prd-age-cmn.wk_prep_ingr_master` | `w1_skus_in_sls_sku_20261208` | 販売集約とSKUの対応（2026-12-08時点） | [01_create_usage_panel.sql](../../sql/01_create_usage_panel.sql) |
| 属性 | `fr-prd-age-cmn.ingr_master` | `master_sku` | SKUの年・シーズン | 同上 |
| 属性 | `fr-prd-age-cmn.ingr_master` | `master_attributes_item` | 単品の部門 | 同上 |
| 発注 | `fr-prd-datalake.prd_dlk_serving_AGE` | `t_sme_ord_hdr` | 発注ヘッダー | 同上 |
| 発注 | `fr-prd-datalake.prd_dlk_serving_AGE` | `t_sme_ord_dtlc` | 発注明細 | 同上 |
| 発注 | `fr-prd-datalake.prd_dlk_serving_AGE` | `m_sme_cl` | 色コードの変換 | 同上 |
| 発注 | `fr-prd-datalake.prd_dlk_serving_AGE` | `m_sme_sz` | サイズコードの変換 | 同上 |
| 発注 | `fr-prd-datalake.prd_dlk_serving_AGE` | `m_sme_lgth` | レングスコードの変換 | 同上 |

### 4.2 本分析で作成するテーブル

保存先はすべて `fr-dev-age.dev_tdse_cpp_retrospective`。

| 物理名 | 説明 | 作成SQL | 設計書 |
|---|---|---|---|
| `sls_sum_weekly_sales_plan_snapshot` | 計画履歴の断面蓄積（plan_snapshot）。`pln_rgn_cd = '999'` のみ保存 | [01_create_plan_snapshot.sql](../../sql/create_plan_snapshot/01_create_plan_snapshot.sql)（作成）、[02_insert_plan_snapshot.sql](../../sql/create_plan_snapshot/02_insert_plan_snapshot.sql)（蓄積） | [01_plan_snapshot.md](01_plan_snapshot.md) |
| `usage_panel` | 事業 × 販売集約 × 断面の意思入れ判定・発注有無 | [01_create_usage_panel.sql](../../sql/01_create_usage_panel.sql) | [02_usage_panel_sql01.md](02_usage_panel_sql01.md) |
| `usage_rate` | 事業 × 年シーズン × 部門 × 断面の活用率（分子・分母を含む） | [02_calculate_usage_rate.sql](../../sql/02_calculate_usage_rate.sql) | [03_usage_rate_sql02.md](03_usage_rate_sql02.md) |

## 5. SQLの実行順と入出力関係

| 順序 | SQL | 入力 | 出力 | 実行頻度 |
|---|---|---|---|---|
| 1 | [01_create_plan_snapshot.sql](../../sql/create_plan_snapshot/01_create_plan_snapshot.sql) | なし | `sls_sum_weekly_sales_plan_snapshot`（空） | 初回のみ |
| 2 | [02_insert_plan_snapshot.sql](../../sql/create_plan_snapshot/02_insert_plan_snapshot.sql) | 計画履歴TVF | `sls_sum_weekly_sales_plan_snapshot` | 手動（必要時） |
| 2' | [99_rerun_plan_snapshot_bu08.sql](../../sql/create_plan_snapshot/99_rerun_plan_snapshot_bu08.sql) | 計画履歴TVF | 同上（08事業のみ置換） | 手動（08事業のみ再取得する場合） |
| 3 | [01_create_usage_panel.sql](../../sql/01_create_usage_panel.sql) | 断面蓄積、マスタ、発注 | `usage_panel` | 手動（全件作り直し） |
| 4 | [02_calculate_usage_rate.sql](../../sql/02_calculate_usage_rate.sql) | `usage_panel` | `usage_rate` | 手動（全件作り直し） |

- 上流を再実行した場合は、下流のSQLも再実行する。
- 各SQLの確認クエリは、[第1章 7](01_plan_snapshot.md#7-実行後の確認)、[第2章 8](02_usage_panel_sql01.md#8-実行後の確認)、[第3章 9](03_usage_rate_sql02.md#9-実行後の確認) を参照する。

## 6. 前提・対象外事項

- 顧客設計：[プレ26SS集約別販売計画の振り返り分析](https://fastretailing365.sharepoint.com/sites/0AH3qBwrde1PTUk9PVA/Shared%20Documents/Forms/AllItems.aspx?viewid=2b580623%2D2711%2D4999%2D92ce%2Dd37083e5bc8c&id=%2Fsites%2F0AH3qBwrde1PTUk9PVA%2FShared%20Documents%2F10%5FCDF%2F03%5F%E5%9F%BA%E7%A4%8E%E5%88%86%E6%9E%90%E3%83%BB%E6%A4%9C%E8%A8%BC%5FBasic%20analysis%5Fverification%2F25%5F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90%2F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90%5F%E5%88%86%E6%9E%90%E5%89%8D%E6%8F%90%E3%81%AB%E8%A9%95%E4%BE%A1%E6%9C%9F%E9%96%93%E3%82%92%E8%BF%BD%E5%8A%A0%2Emd&parent=%2Fsites%2F0AH3qBwrde1PTUk9PVA%2FShared%20Documents%2F10%5FCDF%2F03%5F%E5%9F%BA%E7%A4%8E%E5%88%86%E6%9E%90%E3%83%BB%E6%A4%9C%E8%A8%BC%5FBasic%20analysis%5Fverification%2F25%5F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90)
- 対象は26SS、断面は1週間ごとの75断面（2025-04-28 〜 2026-09-28）。条件の詳細は [第1章 5](01_plan_snapshot.md#5-実行条件) と [第2章 2](02_usage_panel_sql01.md#2-前提参照元) を参照する。
- 作成するテーブルはすべて開発環境（`fr-dev-age`）に保存する。本番環境へのテーブル作成・書き込みは行わない。
- `fr-prd-*` のテーブルは、参照元として読み取りのみ行う。
