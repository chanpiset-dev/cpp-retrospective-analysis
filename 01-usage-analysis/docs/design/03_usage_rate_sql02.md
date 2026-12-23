# 03. 活用率の集計（usage_rate）

## 目次

- [1. 目的](#1-目的)
- [2. 前提・参照元](#2-前提参照元)
- [3. 処理フロー](#3-処理フロー)
  - [3.1 全体像](#31-全体像)
  - [3.2 詳細フロー（CTE単位）](#32-詳細フローcte単位)
- [4. 活用率の定義](#4-活用率の定義)
  - [4.1 判定の考え方](#41-判定の考え方)
  - [4.2 4種類の活用率](#42-4種類の活用率)
  - [4.3 分子・分母の判定式](#43-分子分母の判定式)
  - [4.4 4分類の内訳](#44-4分類の内訳)
- [5. 出力テーブル設計](#5-出力テーブル設計)
  - [5.1 usage_rate](#51-usage_rate)
- [6. 処理内容（CTE別）](#6-処理内容cte別)
- [7. 設計上のポイント](#7-設計上のポイント)
- [8. 実行条件・運用](#8-実行条件運用)
- [9. 実行後の確認](#9-実行後の確認)
  - [9.1 確認クエリ](#91-確認クエリ)
  - [9.2 確認項目](#92-確認項目)

## 1. 目的

- [02_usage_panel_sql01.md](02_usage_panel_sql01.md) の `usage_panel` を、[02_calculate_usage_rate.sql](../../sql/02_calculate_usage_rate.sql) で**事業 × 年シーズン × 部門 × 断面**の粒度に集計し、4種類の活用率を算出する。
- 作成した `usage_rate` を、[ダッシュボード](../../dashboard/README.md)の入力にする。

## 2. 前提・参照元

| 項目 | 内容 |
|---|---|
| 顧客設計 | [プレ26SS集約別販売計画の振り返り分析](https://fastretailing365.sharepoint.com/sites/0AH3qBwrde1PTUk9PVA/Shared%20Documents/Forms/AllItems.aspx?viewid=2b580623%2D2711%2D4999%2D92ce%2Dd37083e5bc8c&id=%2Fsites%2F0AH3qBwrde1PTUk9PVA%2FShared%20Documents%2F10%5FCDF%2F03%5F%E5%9F%BA%E7%A4%8E%E5%88%86%E6%9E%90%E3%83%BB%E6%A4%9C%E8%A8%BC%5FBasic%20analysis%5Fverification%2F25%5F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90%2F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90%5F%E5%88%86%E6%9E%90%E5%89%8D%E6%8F%90%E3%81%AB%E8%A9%95%E4%BE%A1%E6%9C%9F%E9%96%93%E3%82%92%E8%BF%BD%E5%8A%A0%2Emd&parent=%2Fsites%2F0AH3qBwrde1PTUk9PVA%2FShared%20Documents%2F10%5FCDF%2F03%5F%E5%9F%BA%E7%A4%8E%E5%88%86%E6%9E%90%E3%83%BB%E6%A4%9C%E8%A8%BC%5FBasic%20analysis%5Fverification%2F25%5F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90)（活用率の定義） |
| 実行SQL | [02_calculate_usage_rate.sql](../../sql/02_calculate_usage_rate.sql) |
| 入力テーブル | `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel` |
| 出力テーブル | `fr-dev-age.dev_tdse_cpp_retrospective.usage_rate` |
| 作成方式 | `CREATE OR REPLACE TABLE`（実行のたびに全件作り直す） |
| 数量の重み | すべて計画数量（`plan_qty`）。発注数量は使わない |
| 分母が0の場合 | 活用率は `NULL`（`SAFE_DIVIDE`） |

## 3. 処理フロー

### 3.1 全体像

```mermaid
flowchart LR
    U[usage_panel<br/>事業 × 販売集約 × 断面] --> A[分子・分母の集計<br/>事業 × 年シーズン × 部門 × 断面]
    A --> R[活用率の算出<br/>4種類]
    R --> O[usage_rate]
    O --> D[ダッシュボード]
```

### 3.2 詳細フロー（CTE単位）

```mermaid
flowchart TD
    IN["usage_panel"]
    C01["01 usage_base<br/>必要な列の抽出"]
    C02["02 usage_agg<br/>分子・分母・4分類の集計"]
    C03["03 usage_summary<br/>4種類の活用率を算出"]
    OUT["最終SELECT<br/>列名の変換 → usage_rate"]

    IN --> C01 --> C02 --> C03 --> OUT
```

## 4. 活用率の定義

### 4.1 判定の考え方

| 区分 | 内容 | 判定式 | 備考 |
|---|---|---|---|
| 活用 | 意思入れなしの販売集約 | `is_adjusted = FALSE` | 意思入れ判定は [02_usage_panel_sql01.md](02_usage_panel_sql01.md) の 5.2 を参照 |
| 発注あり | 断面週に発注がある販売集約 | `has_order = TRUE` | 断面週の発注の有無（発注数量は評価しない） |
| 個数 | 販売集約の件数 | `COUNT(*)` | 1行 = 1販売集約・1断面 |
| 数量 | 計画数量の合計 | `SUM(plan_qty)` | 全指標で共通の重み |

### 4.2 4種類の活用率

| 活用率 | 日本語名 | 分子 | 分母 | 備考 |
|---|---|---|---|---|
| `overall_count_usage_rate` | 全体・個数 | `unadjusted_count`<br/>意思入れなし集約数 | `total_count`<br/>全対象集約数 | 発注の有無を問わない |
| `overall_qty_usage_rate` | 全体・数量 | `unadjusted_plan_qty`<br/>意思入れなし計画数量 | `total_plan_qty`<br/>全計画数量 | 発注の有無を問わない |
| `ordered_count_usage_rate` | 発注あり・個数 | `ordered_unadjusted_count`<br/>発注あり・意思入れなし集約数 | `ordered_count`<br/>発注あり集約数 | 発注ありの集約が母集団 |
| `ordered_qty_usage_rate` | 発注あり・数量 | `ordered_unadjusted_plan_qty`<br/>発注あり・意思入れなし計画数量 | `ordered_plan_qty`<br/>発注あり計画数量 | 発注ありの集約が母集団 |

- 活用率 = 分子 ÷ 分母（分母が0のときは `NULL`）
- 集計単位ごとの分子・分母を保持する。率の平均は使わず、上位の粒度では分子・分母を合算してから率を求める。

### 4.3 分子・分母の判定式

| カラム | 日本語名 | 判定式（集計） | 備考 |
|---|---|---|---|
| `total_count` | 全対象集約数 | `COUNT(*)` | |
| `unadjusted_count` | 意思入れなし集約数 | `COUNTIF(NOT is_adjusted)` | |
| `ordered_count` | 発注あり集約数 | `COUNTIF(has_order)` | |
| `ordered_unadjusted_count` | 発注あり・意思入れなし集約数 | `COUNTIF(has_order AND NOT is_adjusted)` | |
| `total_plan_qty` | 全計画数量 | `SUM(plan_qty)` | |
| `unadjusted_plan_qty` | 意思入れなし計画数量 | `SUM(IF(NOT is_adjusted, plan_qty, 0))` | |
| `ordered_plan_qty` | 発注あり計画数量 | `SUM(IF(has_order, plan_qty, 0))` | 発注数量ではなく計画数量 |
| `ordered_unadjusted_plan_qty` | 発注あり・意思入れなし計画数量 | `SUM(IF(has_order AND NOT is_adjusted, plan_qty, 0))` | |

### 4.4 4分類の内訳

意思入れ・発注状況の内訳（積み上げグラフ用）。4分類の合計は、全体（`total_count`、`total_plan_qty`）と一致する。

| 分類 | 判定式 | 個数カラム | 計画数量カラム |
|---|---|---|---|
| 意思入れなし・発注あり | `NOT is_adjusted AND has_order` | `unadjusted_ordered_count` | `unadjusted_ordered_plan_qty` |
| 意思入れなし・発注なし | `NOT is_adjusted AND NOT has_order` | `unadjusted_unordered_count` | `unadjusted_unordered_plan_qty` |
| 意思入れあり・発注あり | `is_adjusted AND has_order` | `adjusted_ordered_count` | `adjusted_ordered_plan_qty` |
| 意思入れあり・発注なし | `is_adjusted AND NOT has_order` | `adjusted_unordered_count` | `adjusted_unordered_plan_qty` |

## 5. 出力テーブル設計

### 5.1 usage_rate

- 1行の意味：1つの計画断面における、1事業・1年シーズン・1部門の活用率と、その分子・分母
- 論理キー：`bu_cd` × `yr_ssn` × `department_cd` × `if_mt_oprn_date`

| カラム | 型 | 意味 | 備考 |
|---|---|---|---|
| `bu_cd` | STRING | 事業コード | |
| `bu_name` | STRING | 事業名 | 例：01 = UQJP |
| `yr_ssn` | STRING | 年シーズン | `usage_panel.yrssn` を改名。例：26Sp |
| `department_cd` | STRING | 部門（コード: 名称） | `usage_panel.dept_cd_name` を改名 |
| `if_mt_oprn_date` | DATE | 計画断面週（月曜） | |
| `total_count` ほか分子・分母（8列） | INT64 / NUMERIC | 4.3 の分子・分母 | |
| `unadjusted_ordered_count` ほか4分類（8列） | INT64 / NUMERIC | 4.4 の個数・計画数量 | |
| `overall_count_usage_rate` ほか4種類 | FLOAT64 | 4.2 の活用率 | 分母が0なら `NULL` |

## 6. 処理内容（CTE別）

| No | CTE | 内容 | 補足 |
|---|---|---|---|
| 01 | `usage_base` | `usage_panel` から、指標の計算に必要な列を抽出する | 年シーズン・部門は販売集約ごとに一意 |
| 02 | `usage_agg` | 事業 × 年シーズン × 部門 × 断面ごとに、分子・分母と4分類の個数・計画数量を集計する | 判定式は 4.3、4.4 |
| 03 | `usage_summary` | 分子・分母から4種類の活用率を算出する | `SAFE_DIVIDE` のため、分母0は `NULL` |
| 最終 | `SELECT` | 列名をダッシュボード側の仕様に合わせて変換する | `yrssn` → `yr_ssn`、`dept_cd_name` → `department_cd` |

## 7. 設計上のポイント

- 発注の有無は、母集団を絞る条件として使う。発注数量そのものは率の重みにしない。
- 個数・数量の両方で、分子・分母を持つ。
  - 上位の粒度（事業全体や全期間など）の活用率は、分子・分母を合算してから求められる。
- 4分類の内訳は、意思入れ・発注状況を積み上げグラフで表すために保持する。
- 活用（意思入れなし）の判定は `usage_panel.is_adjusted` に依存する。判定ルールを変更する場合は、[01_create_usage_panel.sql](../../sql/01_create_usage_panel.sql) で `usage_panel` を再作成してから、本SQLを再実行する。
- 計画数量が0の断面は `usage_panel` の段階で除外済みのため、本SQLでは扱わない。

## 8. 実行条件・運用

- 実行順
  1. [02_usage_panel_sql01.md](02_usage_panel_sql01.md) の [01_create_usage_panel.sql](../../sql/01_create_usage_panel.sql)
  2. [02_calculate_usage_rate.sql](../../sql/02_calculate_usage_rate.sql)
- `usage_panel` を再作成した場合は、本SQLを再実行する。
- 実行のたびに `usage_rate` を全件作り直す。

## 9. 実行後の確認

### 9.1 確認クエリ

```sql
-- 論理キーの重複（0件であること）
SELECT
    bu_cd, yr_ssn, department_cd, if_mt_oprn_date,
    COUNT(*) AS duplicate_count
FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_rate`
GROUP BY bu_cd, yr_ssn, department_cd, if_mt_oprn_date
HAVING COUNT(*) > 1;

-- 4分類の合計が全体と一致しない行（0件であること）
SELECT COUNT(*) AS invalid_rows
FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_rate`
WHERE total_count != unadjusted_ordered_count + unadjusted_unordered_count
                    + adjusted_ordered_count + adjusted_unordered_count
   OR total_plan_qty != unadjusted_ordered_plan_qty + unadjusted_unordered_plan_qty
                      + adjusted_ordered_plan_qty + adjusted_unordered_plan_qty;

-- 活用率が0〜1の範囲外の行（0件であること）
SELECT COUNT(*) AS invalid_rows
FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_rate`
WHERE overall_count_usage_rate NOT BETWEEN 0 AND 1
   OR overall_qty_usage_rate NOT BETWEEN 0 AND 1
   OR ordered_count_usage_rate NOT BETWEEN 0 AND 1
   OR ordered_qty_usage_rate NOT BETWEEN 0 AND 1;

-- usage_panel との行数・計画数量の整合（差が0であること）
SELECT
    (SELECT SUM(total_count) FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_rate`)
  - (SELECT COUNT(*) FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel`) AS count_diff,
    (SELECT SUM(total_plan_qty) FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_rate`)
  - (SELECT SUM(plan_qty) FROM `fr-dev-age.dev_tdse_cpp_retrospective.usage_panel`) AS qty_diff;
```

### 9.2 確認項目

| 確認 | 期待 | 結果 |
|---|---|:---:|
| 論理キーの重複 | 0件 | ☑ |
| 4分類の合計 = 全体（個数・計画数量） | 不一致0件 | ☑ |
| 活用率が0〜1の範囲内 | 範囲外0件 | ☑ |
| `usage_panel` との整合（行数・計画数量） | 差が0 | ☑ |
