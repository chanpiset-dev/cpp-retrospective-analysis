# Task 1 — 活用状況の可視化

事業・年・シーズン・週次断面別に、CPP計画の活用率を把握する。環境は開発環境（`fr-dev-age`）のみ。

## ドキュメント

| 内容 | リンク |
|---|---|
| 後続タスク②：異常波形分析 | [02-anomaly-wave-analysis/](../02-anomaly-wave-analysis/) |
| 報告資料（概要版） | [00_overview.md](docs/design/00_overview.md) |
| 設計書（第1〜5章） | [docs/design/](docs/design/) |
| PDF分析レポート設計 | [07_pdf_report_design.md](docs/design/07_pdf_report_design.md) |
| PDFレポート生成（ノートブック） | [dashboard/report/](dashboard/report/) |
| 分析レポートPDF（成果物） | [dashboard/report/output/](https://github.com/fastretailing-group/fr-age-cdf/tree/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/report/output) |
| ダッシュボードのデプロイ可否（理由・お客様への確認事項） | [07 の 9](docs/design/07_pdf_report_design.md#9-ダッシュボードのデプロイ可否お客様への確認事項) |
| 想定質問と回答（Q&A） | [06_qa.md](docs/design/06_qa.md) |
| ダッシュボード | [dashboard/README.md](dashboard/README.md) |
| 過去資料（旧設計・テストSQL・図・結果） | [archive/](archive/) |

## SQL

| 順 | SQL | 内容 |
|---|---|---|
| 1 | [create_plan_snapshot/](sql/create_plan_snapshot/) | 計画履歴の断面蓄積 |
| 2 | [01_create_usage_panel.sql](sql/01_create_usage_panel.sql) | 活用率算出用データ |
| 3 | [02_calculate_usage_rate.sql](sql/02_calculate_usage_rate.sql) | 活用率の集計 |
