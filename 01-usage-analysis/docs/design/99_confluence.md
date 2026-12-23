# 99. CPP 26SS 活用率分析

Confluence掲載用サマリー。詳細は各設計書を参照。

- 開発環境：`fr-dev-age`。本番への作成・書き込みなし。
- 本番データ（`fr-prd-*`）：読み取りのみ。

## 目次

1. [目的・対象](#1-目的対象)
2. [全体フロー](#2-全体フロー)
3. [成果物（テーブル・ダッシュボード）](#3-成果物テーブルダッシュボード)
4. [計画の断面蓄積（plan_snapshot）](#4-計画の断面蓄積plan_snapshot)
5. [活用率算出用データ（usage_panel）](#5-活用率算出用データusage_panel)
6. [活用率の集計（usage_rate）](#6-活用率の集計usage_rate)
7. [ダッシュボード](#7-ダッシュボード)
8. [分析レポートPDF](#8-分析レポートpdf)
9. [ダッシュボードのデプロイ可否（お客様への確認事項）](#9-ダッシュボードのデプロイ可否お客様への確認事項)
10. [実行・運用](#10-実行運用)
11. [確認状況](#11-確認状況)
12. [前提・対象外](#12-前提対象外)
13. [参考リンク（一覧）](#13-参考リンク一覧)

## 1. 目的・対象

- 目的：CPP 26SS計画の活用率（意思入れなし）を、事業・シーズン・部門・週次断面別に把握する。
- 対象：26SS（`yr_cd = 2026`、`ssn_cd IN ('1', '2')`）
- 断面：週次75回（2025-04-28〜2026-09-28）
- 顧客設計：[プレ26SS集約別販売計画の振り返り分析](https://fastretailing365.sharepoint.com/sites/0AH3qBwrde1PTUk9PVA/Shared%20Documents/Forms/AllItems.aspx?viewid=2b580623%2D2711%2D4999%2D92ce%2Dd37083e5bc8c&id=%2Fsites%2F0AH3qBwrde1PTUk9PVA%2FShared%20Documents%2F10%5FCDF%2F03%5F%E5%9F%BA%E7%A4%8E%E5%88%86%E6%9E%90%E3%83%BB%E6%A4%9C%E8%A8%BC%5FBasic%20analysis%5Fverification%2F25%5F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90%2F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90%5F%E5%88%86%E6%9E%90%E5%89%8D%E6%8F%90%E3%81%AB%E8%A9%95%E4%BE%A1%E6%9C%9F%E9%96%93%E3%82%92%E8%BF%BD%E5%8A%A0%2Emd&parent=%2Fsites%2F0AH3qBwrde1PTUk9PVA%2FShared%20Documents%2F10%5FCDF%2F03%5F%E5%9F%BA%E7%A4%8E%E5%88%86%E6%9E%90%E3%83%BB%E6%A4%9C%E8%A8%BC%5FBasic%20analysis%5Fverification%2F25%5F%E3%83%97%E3%83%AC26SS%E9%9B%86%E7%B4%84%E5%88%A5%E8%B2%A9%E5%A3%B2%E8%A8%88%E7%94%BB%E3%81%AE%E6%8C%AF%E3%82%8A%E8%BF%94%E3%82%8A%E5%88%86%E6%9E%90)

**用語**

| 用語 | 意味 |
|---|---|
| 販売集約 | 本分析で計画・発注を結合するキー（`sls_sum_id`） |
| 断面 | 月曜時点の計画状態（`if_mt_oprn_date`） |
| 意思入れ | 計画の人手調整。なしを「活用」とする |
| 活用率 | 意思入れなしの割合（個数・数量で4種類） |

- 参照：[00_overview.md（報告資料・概要版）](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/00_overview.md)

## 2. 全体フロー

| 順 | 処理 | 入力 | 出力 |
|---|---|---|---|
| 1 | 断面蓄積 | 計画履歴TVF | `plan_snapshot` |
| 2 | 判定・結合 | `plan_snapshot`、発注、SKU・部門マスタ | `usage_panel` |
| 3 | 活用率の集計 | `usage_panel` | `usage_rate` |
| 4 | 表示・出力 | `usage_rate`（読み取り） | ダッシュボード（デプロイ見送り）・PDF |

- ダッシュボード・PDFからSQLは実行しない。
- データ構成：[04_data_architecture.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/04_data_architecture.md)

## 3. 成果物（テーブル・ダッシュボード）

保存先：`fr-dev-age.dev_tdse_cpp_retrospective`

| 成果物 | 物理名 | 粒度 | SQL | 設計書 |
|---|---|---|---|---|
| 断面蓄積 | `sls_sum_weekly_sales_plan_snapshot` | 断面 × 事業 × 販売集約 × 販売週 | [01_create_plan_snapshot.sql](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/sql/create_plan_snapshot/01_create_plan_snapshot.sql)、[02_insert_plan_snapshot.sql](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/sql/create_plan_snapshot/02_insert_plan_snapshot.sql)、[99_rerun_plan_snapshot_bu08.sql](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/sql/create_plan_snapshot/99_rerun_plan_snapshot_bu08.sql) | [01_plan_snapshot.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/01_plan_snapshot.md) |
| 活用率算出用データ | `usage_panel` | 事業 × 販売集約 × 断面 | [01_create_usage_panel.sql](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/sql/01_create_usage_panel.sql) | [02_usage_panel_sql01.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/02_usage_panel_sql01.md) |
| 活用率 | `usage_rate` | 事業 × 年シーズン × 部門 × 断面 | [02_calculate_usage_rate.sql](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/sql/02_calculate_usage_rate.sql) | [03_usage_rate_sql02.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/03_usage_rate_sql02.md) |
| ダッシュボード | Streamlit アプリ（デプロイは見送る想定） | 事業別・部門別の2ページ | （SQLなし。`usage_rate` を読み取る） | [05_dashboard_design.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/05_dashboard_design.md)、[dashboard/README.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/README.md) |

- SQLフォルダ：[sql/](https://github.com/fastretailing-group/fr-age-cdf/tree/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/sql) ／ ダッシュボードのコード：[dashboard/](https://github.com/fastretailing-group/fr-age-cdf/tree/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard)

## 4. 計画の断面蓄積（plan_snapshot）

- TVFは断面日ごとに呼び出し、1テーブルに蓄積する。
- 保存対象：全体地域（`pln_rgn_cd = '999'`）。地域間の合算なし。
- 週次。再実行時は対象期間を置換する。
- キー：`if_mt_oprn_date` × `bu_cd` × `sls_sum_id` × `frst_dy_of_wk`

## 5. 活用率算出用データ（usage_panel）

販売集約×断面で意思入れ・発注を判定し、計画数量を集計する。

| 判定 | 内容 | カラム |
|---|---|---|
| 意思入れ | 1週でもありなら断面全体をありとする（暫定） | `is_adjusted` |
| 発注 | 断面週に正の数量のSKUが1つ以上ある | `has_order` |
| 計画数量 | 対象週の数量合計 | `plan_qty` |

**週を「意思入れなし」とする条件**（いずれかに該当）

| 条件 | 判定式 |
|---|---|
| 数量0（判定対象外） | `sls_qty = 0` |
| 指数が0.9超〜1.1未満 | `adjst_val > 0.9 AND adjst_val < 1.1` |
| 同一指数が3週以上連続 | `run_length >= 3` |
| 限定・売変週 | `prom_perd > 0 OR mkdn_rtio > 0` |

**設計上の補足**

- 数量0週は数量影響を評価できないため意思入れ判定から除外。数量合計0の断面も除外。
- 評価週は断面以降（`frst_dy_of_wk >= if_mt_oprn_date`）。断面以前には古い計画が残る場合がある。
- 数量指標はオフィシャル計画数量 `sls_qty`。`plan_qty` は対象週の合計。
- 対象は計画履歴に存在する26SS集約（26SS SKUを含む）。波形連携有無は識別できず、PM確認によりDSS代替も予測として含める。

**発注対象**：26SS SKUのうち、未削除、処理区分`'0005'`、対象ステータス、数量>0の明細。

## 6. 活用率の集計（usage_rate）

- 活用＝意思入れなし（`is_adjusted = FALSE`）。
- 個数は集約数、数量は`plan_qty`。発注数量は率の重みに使わない。
- 上位粒度は分子・分母を合算して再計算（率の平均はしない）。分母0は`NULL`。

| 活用率 | 分子 | 分母 |
|---|---|---|
| 全体・個数 | 意思入れなし集約数 | 全対象集約数 |
| 全体・数量 | 意思入れなし計画数量 | 全計画数量 |
| 発注あり・個数 | 発注あり・意思入れなし集約数 | 発注あり集約数 |
| 発注あり・数量 | 発注あり・意思入れなし計画数量 | 発注あり計画数量 |

- 4分類（意思入れ×発注）の内訳も保持し、合計は全体と一致する。

## 7. ダッシュボード

| ページ | 主な内容 |
|---|---|
| 事業別 | 活用率・推移、対象規模、内訳、シーズン比較、明細 |
| 部門別 | ランキング、断面別推移、明細 |

- フィルター：事業、シーズン、部門、断面。明細はCSV出力可能。
- `usage_rate` は6時間キャッシュし、フィルター操作では再クエリしない。

## 8. 分析レポートPDF

ダッシュボードの代替として、A3横PDFを作成する。

- 成果物：[dashboard/report/output/](https://github.com/fastretailing-group/fr-age-cdf/tree/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/report/output)（`cpp_26ss_usage_report_<データ最終日>.pdf`）
- 入力：`usage_rate`。ノートブックから生成する。

| ページ | 内容 |
|---|---|
| 1 | 全体サマリー（4指標の期間合算値）と活用率の推移。対象事業・シーズンを表示 |
| 2 | 事業別の活用率の推移（1事業1パネル、5×4。主指標は発注あり・個数ベース）。事業全体（全シーズン合算）の破線とシーズン別の線 |
| 3 | 事業・シーズン・断面のヒートマップ（4指標） |
| 4 | 事業・シーズン比較（4指標）。シーズン差が大きい事業 |
| 5 | 意思入れ・発注の内訳と対象規模 |
| 付録 | 他3指標の事業別推移、部門別ランキング・ヒートマップ（任意） |

- 率は分子・分母から再計算し、原因の推測は載せない。
- PDFは共有版のみGit管理（`.gitignore` 対象。閲覧権限を確認）。

## 9. ダッシュボードのデプロイ可否（お客様への確認事項）

**現状**：料金・権限を考慮し、デプロイは見送る想定。開発環境の動作確認と手順は用意済み。

**デプロイしない理由・懸念**

| 観点 | 内容 |
|---|---|
| 費用 | Cloud Run・BigQuery等の継続費用に対する費用対効果が未確認 |
| 権限 | デプロイ・閲覧権限に管理者承認と継続運用が必要 |
| データ保護 | 閲覧範囲の制御とログ管理が必要 |
| 環境 | 開発環境のみ。本番データ・デプロイは対象外 |
| 保守 | 更新確認・障害対応の担当が必要 |
| 要件 | PDFは静的。フィルターや更新反映が必要なら不十分 |

**お客様に確認したいこと**

| 番号 | 質問 |
|---|---|
| Q1 | デプロイは必要か。PDFで足りるか |
| Q2 | 誰が、何人、いつまで、どの頻度で使うか |
| Q3 | データ更新の頻度・期限は |
| Q4 | 費用・権限・保守の担当と承認者は |
| Q5 | 閲覧権限・範囲は |
| Q6 | PDFに追加・削除したい内容は |
| Q7 | PDFの保管先・共有範囲は |

- 詳細：[07 の 9](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/07_pdf_report_design.md#9-ダッシュボードのデプロイ可否お客様への確認事項)

## 10. 実行・運用

**実行順**

| 順 | SQL | 内容 |
|---|---|---|
| 1 | [01_create_plan_snapshot.sql](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/sql/create_plan_snapshot/01_create_plan_snapshot.sql)、[02_insert_plan_snapshot.sql](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/sql/create_plan_snapshot/02_insert_plan_snapshot.sql) | 断面蓄積（作成・蓄積） |
| 2 | [01_create_usage_panel.sql](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/sql/01_create_usage_panel.sql) | `usage_panel` の作成 |
| 3 | [02_calculate_usage_rate.sql](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/sql/02_calculate_usage_rate.sql) | `usage_rate` の作成 |

- 実行条件・運用：[01](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/01_plan_snapshot.md#5-実行条件)、[02](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/02_usage_panel_sql01.md#7-実行条件運用)、[03](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/03_usage_rate_sql02.md#8-実行条件運用)

**デプロイ（開発環境）**（現時点では見送る想定。将来デプロイする場合の手順）

| 項目 | 内容 |
|---|---|
| 実行基盤 | Cloud Run（`fr-dev-age`、`asia-northeast1`） |
| 認証 | IAM。社内ユーザー/グループのみに `roles/run.invoker` を付与。匿名公開はしない |
| 実行SA | 専用SA。`usage_rate` の読み取りと BigQuery ジョブ実行権限のみ |
| 反映方法 | 手動。コード変更後に `./deploy.sh all`（自動デプロイは採用しない） |
| データ更新の反映 | `usage_rate` の更新後、キャッシュ有効期限（6時間）経過後の初回アクセスで自動的に再取得 |

| 参照 | リンク |
|---|---|
| デプロイ手順・修正の反映・ロールバック | [dashboard/README.md のデプロイ章](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/README.md#cloud-run-へのデプロイ開発環境) |
| デプロイスクリプト | [deploy.sh](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/deploy.sh) |
| コンテナ定義 | [Dockerfile](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/Dockerfile) |
| ローカル・Workbench での実行 | [dashboard/README.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/README.md#ローカル実行)、[Workbench](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/README.md#vertex-ai-workbench-での実行) |

## 11. 確認状況

| 項目 | 状況 | 詳細 |
|---|---|---|
| SQL確認（件数・重複・集計一致） | 確認済み | [01](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/01_plan_snapshot.md#7-実行後の確認)／[02](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/02_usage_panel_sql01.md#8-実行後の確認)／[03](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/03_usage_rate_sql02.md#9-実行後の確認) |
| ダッシュボード受入確認 | 確認済み | [05 の 11](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/05_dashboard_design.md#11-受入確認項目) |
| 分析レポートPDF（開発環境データ） | 作成済み | [output/](https://github.com/fastretailing-group/fr-age-cdf/tree/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/report/output) |
| pytest（報告系） | 8件成功。全体41件は未確認 | [README のテスト](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/README.md#テスト) |

- pytestはBigQueryに接続しない。実データとの一致は受入確認で検証する。

## 12. 前提・対象外

- 環境：開発のみ。本番展開は対象外。
- ダッシュボード：デプロイ見送り（[9章](#9-ダッシュボードのデプロイ可否お客様への確認事項)）。
- 断面判定：1週でも意思入れありなら断面全体をありとする（暫定）。

## 13. 参考リンク（一覧）

| 資料 | リンク |
|---|---|
| 報告資料（概要版・約20分） | [00_overview.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/00_overview.md) |
| 計画履歴の断面蓄積 | [01_plan_snapshot.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/01_plan_snapshot.md) |
| 活用率算出用データ | [02_usage_panel_sql01.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/02_usage_panel_sql01.md) |
| 活用率の集計 | [03_usage_rate_sql02.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/03_usage_rate_sql02.md) |
| データ構成 | [04_data_architecture.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/04_data_architecture.md) |
| ダッシュボード設計 | [05_dashboard_design.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/05_dashboard_design.md) |
| 想定質問と回答（Q&A） | [06_qa.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/06_qa.md) |
| PDF分析レポート設計 | [07_pdf_report_design.md](https://github.com/fastretailing-group/fr-age-cdf/blob/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/docs/design/07_pdf_report_design.md) |
| 分析レポートPDF | [dashboard/report/output/](https://github.com/fastretailing-group/fr-age-cdf/tree/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/report/output) |
