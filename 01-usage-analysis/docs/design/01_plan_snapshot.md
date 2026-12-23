# 01. 計画履歴の断面蓄積（plan_snapshot）

## 目次

- [1. 目的](#1-目的)
- [2. 前提・参照元](#2-前提参照元)
- [3. 処理フロー](#3-処理フロー)
  - [3.1 全体像](#31-全体像)
  - [3.2 詳細フロー](#32-詳細フロー)
- [4. テーブル設計](#4-テーブル設計)
  - [4.1 plan_snapshot](#41-plan_snapshot)
  - [4.2 設計上のポイント](#42-設計上のポイント)
- [5. 実行条件](#5-実行条件)
- [6. 再実行・運用](#6-再実行運用)
- [7. 実行後の確認](#7-実行後の確認)
  - [7.1 断面ごとの件数・重複確認](#71-断面ごとの件数重複確認)
  - [7.2 確認項目](#72-確認項目)

## 1. 目的

- 販売集約別の週次計画履歴を、**週次の断面ごとに保存**する。
- 保存した断面を、活用率の計算（[02_usage_panel_sql01.md](02_usage_panel_sql01.md)）の入力にする。
- 保存が必要な理由
  - 計画履歴の取得元はTVF（Routine）。
  - 断面を横断した取得が1クエリではできない。
  - そのため、断面ごとにTVFを呼び出して1テーブルに蓄積する。

## 2. 前提・参照元

| 項目 | 内容 |
|---|---|
| 顧客設計 | [プレ26SS集約別販売計画の振り返り分析](https://fastretailing365.sharepoint.com/sites/0AH3qBwrde1PTUk9PVA/Shared%20Documents/Forms/AllItems.aspx?viewid=2b580623%2D2711%2D4999%2D92ce%2Dd37083e5bc8c&id=%2Fsites%2F0AH3qBwrde1PTUk9PVA%2FShared%20Documents%2F10%5FCDF%2F03%5F%E5%9F%BA%E7%A4%8E%E5%88%86%E6%9E%90%E3%83%BB%E6%A4%9C%E8%A8%BC%5FBasic%20analysis%5Fverification%2F25%5F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90%2F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90%5F%E5%88%86%E6%9E%90%E5%89%8D%E6%8F%90%E3%81%AB%E8%A9%95%E4%BE%A1%E6%9C%9F%E9%96%93%E3%82%92%E8%BF%BD%E5%8A%A0%2Emd&parent=%2Fsites%2F0AH3qBwrde1PTUk9PVA%2FShared%20Documents%2F10%5FCDF%2F03%5F%E5%9F%BA%E7%A4%8E%E5%88%86%E6%9E%90%E3%83%BB%E6%A4%9C%E8%A8%BC%5FBasic%20analysis%5Fverification%2F25%5F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90)（計画値の取得） |
| 取得元 | `fr-prd-datalake.prd_dlk_serving_AGE.t_sme_sls_inv_pln_hist_wk_sls_sum_cdi('yyyy-mm-dd')` |
| 取得元の種別 | TVF（Routine）。断面日を文字列で渡す |
| 計画集約のTVFは使わない | ユーザーが見ている画面と数値が異なるため |
| 保存先 | `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot` |
| 実行SQL | [01_create_plan_snapshot.sql](../../sql/create_plan_snapshot/01_create_plan_snapshot.sql)、[02_insert_plan_snapshot.sql](../../sql/create_plan_snapshot/02_insert_plan_snapshot.sql)、[99_rerun_plan_snapshot_bu08.sql](../../sql/create_plan_snapshot/99_rerun_plan_snapshot_bu08.sql) |

## 3. 処理フロー

### 3.1 全体像

```mermaid
flowchart LR
    A[TVF<br/>t_sme_sls_inv_pln_hist_wk_sls_sum_cdi] -->|断面日ごとに呼び出し| B[plan_snapshot<br/>sls_sum_weekly_sales_plan_snapshot]
    B --> C[対象販売週を抽出<br/>frst_dy_of_wk >= if_mt_oprn_date]
    C --> D[usage_panel 作成]
```

### 3.2 詳細フロー

```mermaid
flowchart TD
    S1["01: 保存先テーブル作成<br/>CREATE TABLE IF NOT EXISTS"]
    S2["02: 断面期間を設定<br/>start_date / end_date（月曜に丸め）"]
    S3["再実行用に対象期間を削除<br/>DELETE（期間内の断面）"]
    S4["断面日の一覧を生成<br/>GENERATE_DATE_ARRAY（1週間隔）"]
    S5["TVF呼び出し<br/>断面日を引数に取得"]
    S6["列変換して保存<br/>INSERT INTO plan_snapshot"]
    S7{"次の断面があるか"}
    S8["全断面の保存完了"]

    S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7
    S7 -->|あり| S5
    S7 -->|なし| S8
```

## 4. テーブル設計

### 4.1 plan_snapshot

- 1行の意味：1つの計画断面における、1事業・1販売集約・1販売週の計画
- 論理キー：`if_mt_oprn_date` × `bu_cd` × `sls_sum_id` × `frst_dy_of_wk`
- Partition by：`if_mt_oprn_date`
- Cluster by：`bu_cd`、`sls_sum_id`
- TVFの計画地域コード `pln_rgn_cd` は、`999` の行のみを保存する。保存先に `pln_rgn_cd` 列は持たない。

| カラム | 型 | NULL | 意味 | 取得元 |
|---|---|---|---|---|
| `if_mt_oprn_date` | DATE | 不可 | 計画断面日（月曜） | TVFに渡した断面日 |
| `bu_cd` | STRING | 不可 | 事業コード | TVF `bu_cd` |
| `sls_sum_id` | STRING | 不可 | 販売集約ID | TVF `sls_sum_id` |
| `frst_dy_of_wk` | DATE | 不可 | 販売対象週（月曜） | TVF `frst_dy_of_wk`（YYYYMMDD → DATE変換） |
| `adjst_val` | NUMERIC | 可 | 意思入れ指数 | TVF `adjst_val` |
| `sls_qty` | NUMERIC | 可 | 週別計画数量 | TVF `sls_qty` |
| `prom_perd` | NUMERIC | 可 | 限定期間（0超でプロモ週） | TVF `prom_perd` |
| `mkdn_rtio` | NUMERIC | 可 | 売変率（0超で売変あり） | TVF `mkdn_rtio` |

### 4.2 設計上のポイント

- TVFの値を**加工せず、週別のまま保存**する。
  - 例外として、`pln_rgn_cd = '999'` の行のみを保存する。
  - 意思入れあり・なしのフラグは、この段階では作らない。
  - 週数や数量の合計も、この段階では作らない。
  - 上記は後続の [01_create_usage_panel.sql](../../sql/01_create_usage_panel.sql) で行う。
- 対象週は `frst_dy_of_wk >= if_mt_oprn_date` とする。
- `pln_rgn_cd` の取り扱い
  - 08事業のみ、TVFに `1`、`2`、`999` の3種類が存在する。他事業は `999` のみ。
  - 08事業にはUQSGとUQMYのデータが混在する。UQMYは別コードで管理しているため、`999` を使用する。
  - `999` に限定することで、論理キーが一意になる。
- 年・シーズン・部門は保存しない（SKUマスタ側から後続で付与する）。
- 断面日は、TVFの引数と同じ値を保存する。

## 5. 実行条件

| 項目 | 設定 | 備考 |
|---|---|---|
| 開始日 | `2025-05-01` を月曜に丸めた **2025-04-28** | 26SS計画の分析開始 |
| 終了日 | `2026-10-01` を月曜に丸めた **2026-09-28** | 分析終了 |
| 間隔 | 1週間（毎週月曜） | |
| 断面数 | **75断面** | 期間から算出 |
| TVF引数 | `CAST(断面日 AS STRING)` | |
| 実行頻度 | 手動で必要時に実行 | 定期実行は行わない |

## 6. 再実行・運用

- 再実行すると、対象期間の断面を**全削除してから全件を再作成**する。
- 途中で失敗した場合は、そのまま再実行すれば同じ状態に戻る。
- 期間を変更する場合は、[02_insert_plan_snapshot.sql](../../sql/create_plan_snapshot/02_insert_plan_snapshot.sql) の `start_date` と `end_date` のみ変更する。
- 実行順
  1. [01_create_plan_snapshot.sql](../../sql/create_plan_snapshot/01_create_plan_snapshot.sql)（初回のみ）
  2. [02_insert_plan_snapshot.sql](../../sql/create_plan_snapshot/02_insert_plan_snapshot.sql)
- 08事業だけを再取得する場合は、[99_rerun_plan_snapshot_bu08.sql](../../sql/create_plan_snapshot/99_rerun_plan_snapshot_bu08.sql) を実行する。
  - `pln_rgn_cd = '999'` のTVF結果を一時テーブルに作成し、行が取得できることと論理キーが一意であることを確認してから置換する。
  - 置換対象は08事業かつ指定期間のみ。他事業の蓄積データには触れない。
  - 断面ごとにトランザクションで置換する。取得または検証に失敗した断面は既存データを維持する。

## 7. 実行後の確認

### 7.1 断面ごとの件数・重複確認

```sql
-- 断面ごとの行数（75断面が並ぶこと）
SELECT
    if_mt_oprn_date,
    COUNT(*) AS row_count
FROM `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot`
GROUP BY if_mt_oprn_date
ORDER BY if_mt_oprn_date;

-- 論理キーの重複（0件であること）
SELECT
    if_mt_oprn_date, bu_cd, sls_sum_id, frst_dy_of_wk,
    COUNT(*) AS duplicate_count
FROM `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot`
GROUP BY if_mt_oprn_date, bu_cd, sls_sum_id, frst_dy_of_wk
HAVING COUNT(*) > 1;

-- 月曜以外の販売対象週（0件であること）
SELECT DISTINCT frst_dy_of_wk
FROM `fr-dev-age.dev_tdse_cpp_retrospective.sls_sum_weekly_sales_plan_snapshot`
WHERE EXTRACT(DAYOFWEEK FROM frst_dy_of_wk) != 2;
```

### 7.2 確認項目

| 確認 | 期待 | 結果 |
|---|---|:---:|
| 断面数 | 75（2025-04-28 〜 2026-09-28、毎週月曜） | ☑ |
| 断面日がすべて月曜 | 該当 | ☑ |
| 論理キーの重複 | 0件 | ☑ |
| `frst_dy_of_wk` がすべて月曜 | 該当 | ☑ |
| 取得できない断面 | なし（欠測断面があれば報告） | ☑ |
