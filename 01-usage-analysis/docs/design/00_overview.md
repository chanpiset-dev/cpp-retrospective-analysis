# 00. 報告資料（概要版・約20分）

CPP 26SS 活用率分析の設計内容を、お客様向けに約20分で説明するための概要です。詳細は各章を参照してください。環境は開発環境（`fr-dev-age`）のみです。

## 目次

- [1. 目的と成果物（2分）](#1-目的と成果物2分)
- [2. 全体像（3分）](#2-全体像3分)
- [3. 計画の断面蓄積（3分）](#3-計画の断面蓄積3分)
- [4. 活用率算出用データ（4分）](#4-活用率算出用データ4分)
- [5. 活用率の集計（4分）](#5-活用率の集計4分)
- [6. ダッシュボード（3分）](#6-ダッシュボード3分)
- [7. 確認状況と今後（1分）](#7-確認状況と今後1分)
- [設計書一覧](#設計書一覧)

## 1. 目的と成果物（2分）

- 目的：事業・年シーズン・部門・週次断面別に、CPPの計画がどれだけ**意思入れなし**で活用されたかを把握する。
- 対象：26SS（`yr_cd = 2026 AND ssn_cd IN ('1', '2')`）
- 成果物

| 成果物 | 内容 | 詳細 |
|---|---|---|
| 断面蓄積テーブル | 週次の計画履歴を断面ごとに保存 | [01_plan_snapshot.md](01_plan_snapshot.md) |
| 活用率算出用データ | 販売集約 × 断面の判定結果 | [02_usage_panel_sql01.md](02_usage_panel_sql01.md) |
| 活用率テーブル | 事業 × 年シーズン × 部門 × 断面の4指標 | [03_usage_rate_sql02.md](03_usage_rate_sql02.md) |
| ダッシュボード | 事業別・部門別の可視化（デプロイは見送る想定） | [05_dashboard_design.md](05_dashboard_design.md) |
| 分析レポートPDF | ダッシュボードの可視化と着目点をA3横PDFにまとめたもの | [07_pdf_report_design.md](07_pdf_report_design.md)、[PDF](https://github.com/fastretailing-group/fr-age-cdf/tree/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/report/output) |

## 2. 全体像（3分）

```mermaid
flowchart LR
    A["計画履歴<br/>（TVF）"] --> B["断面蓄積<br/>plan_snapshot"]
    B --> C["活用率算出用データ<br/>usage_panel"]
    D["発注データ"] --> C
    C --> E["活用率<br/>usage_rate"]
    E --> F["ダッシュボード"]
```

- 3段階のSQLで加工し、Streamlitで表示する。ダッシュボードはSQLを実行せず、`usage_rate` を読み込むだけ。
- データ構成・ER図：[04_data_architecture.md](04_data_architecture.md)

## 3. 計画の断面蓄積（3分）

- 計画履歴は断面（週）ごとにしか取得できないため、断面ごとに呼び出して1テーブルに蓄積する。
- 地域は全体（`pln_rgn_cd = '999'`）のみ保存する。地域の合算は行わない。
- 断面は1週間間隔。再実行できる（対象期間を削除して再保存）。
- 詳細：[01_plan_snapshot.md](01_plan_snapshot.md)

## 4. 活用率算出用データ（4分）

- 粒度：事業 × 販売集約 × 断面（1行 = 1販売集約・1断面）
- 販売集約ごとに次を判定する。

| 判定 | 内容 |
|---|---|
| 意思入れ | 計画が人手で調整されたか（`is_adjusted`） |
| 発注 | 断面週に発注があるか（`has_order`） |
| 計画数量 | 全指標共通の重み（`plan_qty`） |

- 意思入れ判定の条件：[02_usage_panel_sql01.md の 5.2](02_usage_panel_sql01.md#52-計画側の意思入れ判定0409)

## 5. 活用率の集計（4分）

- 活用 = 意思入れなし。分子・分母を保持し、率の平均は使わない。

| 活用率 | 分子 | 分母 |
|---|---|---|
| 全体・個数 | 意思入れなし集約数 | 全対象集約数 |
| 全体・数量 | 意思入れなし計画数量 | 全計画数量 |
| 発注あり・個数 | 発注あり・意思入れなし集約数 | 発注あり集約数 |
| 発注あり・数量 | 発注あり・意思入れなし計画数量 | 発注あり計画数量 |

- 補助情報：意思入れ・発注状況の4分類の内訳（合計は全体と一致）。
- 詳細：[03_usage_rate_sql02.md の 4章](03_usage_rate_sql02.md#4-活用率の定義)

## 6. ダッシュボード（3分）

| ページ | 主な内容 |
|---|---|
| 事業別分析 | 活用率、推移、対象規模、内訳、事業 × 断面、シーズン比較 |
| 部門別分析 | 部門別ランキング、部門 × 断面 |

- 共通：サイドバーのフィルター（事業・シーズン・部門・対象断面）、集計明細のCSV出力。
- 上位の粒度でも、分子・分母を合算して率を再計算する。
- 詳細：[05_dashboard_design.md](05_dashboard_design.md)
- デプロイ：料金・権限の課題から見送る想定。代替として、同じ可視化内容と着目点を [分析レポートPDF](https://github.com/fastretailing-group/fr-age-cdf/tree/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/report/output) にまとめた（設計：[07_pdf_report_design.md](07_pdf_report_design.md)）。デプロイの要否と理由は [07 の 9](07_pdf_report_design.md#9-ダッシュボードのデプロイ可否お客様への確認事項) を参照。

## 7. 確認状況と今後（1分）

| 項目 | 状況 |
|---|---|
| 断面蓄積・活用率の確認クエリ（重複、合計一致など） | 確認済み |
| ダッシュボードの受入確認（開発環境） | 確認済み |
| 分析レポートPDF（開発環境データ） | 作成済み |
| pytest | 41件成功 |

- 今後：ご確認いただいた内容に基づく設計の確定。あわせて、ダッシュボードのデプロイが必要かをご確認いただきたい（[07 の 9.3](07_pdf_report_design.md#93-お客様に確認したいこと)）。

## 設計書一覧

| 章 | 内容 |
|---|---|
| [01_plan_snapshot.md](01_plan_snapshot.md) | 計画履歴の断面蓄積 |
| [02_usage_panel_sql01.md](02_usage_panel_sql01.md) | 活用率算出用データ |
| [03_usage_rate_sql02.md](03_usage_rate_sql02.md) | 活用率の集計 |
| [04_data_architecture.md](04_data_architecture.md) | データ構成 |
| [05_dashboard_design.md](05_dashboard_design.md) | ダッシュボード設計 |
| [06_qa.md](06_qa.md) | 想定質問と回答 |
| [07_pdf_report_design.md](07_pdf_report_design.md) | PDF分析レポート設計・デプロイ可否の確認事項 |
