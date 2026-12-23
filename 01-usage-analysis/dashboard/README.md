# CPP活用状況分析ダッシュボード

CPP 26SS の活用率を、事業別・部門別に可視化する Streamlit アプリ。環境は開発環境（`fr-dev-age`）のみを対象とし、本番環境は扱わない。

設計の詳細は [05_dashboard_design.md](../docs/design/05_dashboard_design.md)、活用率の定義は [03_usage_rate_sql02.md](../docs/design/03_usage_rate_sql02.md) を参照する。
デプロイせずに共有するPDFレポートの設計は [07_pdf_report_design.md](../docs/design/07_pdf_report_design.md) を参照する。

> **デプロイ方針**：料金・権限の課題から、ダッシュボードの本番運用（Cloud Runデプロイ）は見送る想定（PMとの協議）。代わりに可視化PDFを [report/output/](https://github.com/fastretailing-group/fr-age-cdf/tree/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/report/output) で共有する。理由とお客様への確認事項は [07 の 9](../docs/design/07_pdf_report_design.md#9-ダッシュボードのデプロイ可否お客様への確認事項) を参照する。以下のデプロイ章は、将来デプロイする場合の手順として残している。

## 目次

1. [概要](#概要)
2. [ファイル構成](#ファイル構成)
3. [データソース](#データソース)
4. [ローカル実行](#ローカル実行)
5. [Vertex AI Workbench での実行](#vertex-ai-workbench-での実行)
6. [Cloud Run へのデプロイ（開発環境）](#cloud-run-へのデプロイ開発環境)
7. [PDFレポートの生成](#pdfレポートの生成)
8. [テスト](#テスト)
9. [データ検証](#データ検証)
10. [関連ドキュメント](#関連ドキュメント)

## 概要

- 入力は [02_calculate_usage_rate.sql](../sql/02_calculate_usage_rate.sql) の出力テーブル `usage_rate`（事業 × イヤーシーズン × 部門 × 断面）。
- 画面には2ページある。サイドバーで切り替える。
  - 事業別分析：全対象断面の活用率、推移、対象規模、意思入れ・発注状況の内訳、事業 × 計画断面、事業・シーズン比較、集計明細
  - 部門別分析：部門別ランキング、部門 × 計画断面、集計明細
- 活用率は読み込まず、分子・分母を合算して再計算する（率の平均は使わない）。
- 事業コード（`bu_cd`）は事業名（`bu_name`）に変換して表示する。例：`01` → UQJP
- SQL（01・02）はアプリから実行しない。

## ファイル構成

| ファイル | 内容 |
|---|---|
| [app.py](app.py) | 画面（ページ、フィルター、グラフ、明細表、CSV出力） |
| [data_logic.py](data_logic.py) | 指標定義（`METRICS`）、事業名対応、再集計、サンプルデータ生成 |
| [data_source.py](data_source.py) | データ取得（サンプル／BigQuery）と読み込み時の検証 |
| [generate_dummy_data.py](generate_dummy_data.py) | サンプルデータのCSV出力（任意） |
| [.streamlit/config.toml](.streamlit/config.toml) | テーマ（ダーク） |
| [requirements.txt](requirements.txt) | 依存パッケージ |
| [Dockerfile](Dockerfile)、[.dockerignore](.dockerignore) | Cloud Run 用コンテナ定義 |
| [deploy.sh](deploy.sh) | Cloud Run へのデプロイ手順（開発環境） |
| [report/](report/) | PDFレポート（`usage_report.ipynb`、`report_logic.py`、`report_plots.py`、`requirements.txt`） |
| [tests/](tests/) | pytest（`test_data_logic.py`、`test_data_source.py`、`test_extensions.py`） |
| [COPILOT_HANDOFF.md](COPILOT_HANDOFF.md) | 開発の引き継ぎ資料 |

## データソース

環境変数で切り替える。未指定の場合はサンプルデータで起動する。

| 変数 | 既定 | 内容 |
|---|---|---|
| `DATA_SOURCE` | `synthetic` | `synthetic`（サンプルデータ）/ `bigquery` |
| `USAGE_RATE_TABLE` | `fr-dev-age.dev_tdse_cpp_retrospective.usage_rate` | `project.dataset.table` 形式のみ指定可 |
| `GCP_PROJECT` | （任意） | BigQuery の課金プロジェクト。省略時は実行環境の既定 |

## ローカル実行

```bash
cd analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard
pip install -r requirements.txt
streamlit run app.py                      # サンプルデータ
```

開発環境の `usage_rate` を読む場合:

```bash
gcloud auth application-default login
DATA_SOURCE=bigquery GCP_PROJECT=fr-dev-age \
USAGE_RATE_TABLE=fr-dev-age.dev_tdse_cpp_retrospective.usage_rate \
streamlit run app.py
```

## Vertex AI Workbench での実行

Workbench の認証情報を使うため、通常は `gcloud auth application-default login` は不要。
(base) 環境へ直接インストールすると `protobuf`・`starlette` の依存競合警告が出るため、専用の仮想環境を使う。

初回のみ:

```bash
cd <リポジトリ>/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard
python -m venv ~/dash-venv && source ~/dash-venv/bin/activate && pip install -q -r requirements.txt
```

2回目以降:

```bash
cd <リポジトリ>/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard
git pull
source ~/dash-venv/bin/activate
GCP_PROJECT=fr-dev-age DATA_SOURCE=bigquery \
USAGE_RATE_TABLE=fr-dev-age.dev_tdse_cpp_retrospective.usage_rate \
streamlit run app.py --server.port 8501
```

ブラウザで `http://localhost:8080/proxy/8501/` を開く（末尾の `/` が必要。JupyterLab のホストに合わせて変更）。停止は `Ctrl + C`。

ポートが使用中（`Port 8501 is not available`）の場合:

```bash
ss -ltnp | grep 8501   # PID確認
kill <PID>             # 自分の不要なプロセスのみ。別ポートでもよい（--server.port 8502 → /proxy/8502/）
```

## Cloud Run へのデプロイ（開発環境）

> 現時点ではデプロイを見送る想定。本章は将来デプロイする場合の手順（[07 の 9](../docs/design/07_pdf_report_design.md#9-ダッシュボードのデプロイ可否お客様への確認事項)）。

開発環境 `fr-dev-age`、リージョン `asia-northeast1` のみを対象とする。認証は Cloud Run の IAM で、社内ユーザー/グループのみに `roles/run.invoker` を付与する。匿名公開はしない（`--no-allow-unauthenticated`）。

| 項目 | 内容 |
|---|---|
| サービス名 | `cpp-usage-dashboard` |
| 実行SA | `cpp-dashboard-run`（`bigquery.jobUser` + 対象データセットの `bigquery.dataViewer` のみ） |
| 設定 | メモリ1GiB、最大インスタンス数2、最小0 |
| 環境変数 | `DATA_SOURCE=bigquery`、`GCP_PROJECT`、`USAGE_RATE_TABLE` |

```bash
cd analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard
gcloud auth login
./deploy.sh sa       # 実行SAの作成と権限付与（表示される bq コマンドも実行する）
./deploy.sh all      # イメージのビルドとデプロイ
```

閲覧者の許可（グループ名は社内の値に置き換える）:

```bash
gcloud run services add-iam-policy-binding cpp-usage-dashboard \
  --region asia-northeast1 --project fr-dev-age \
  --member=group:<社内グループ> --role=roles/run.invoker
```

IAM認証のサービスには、ブラウザから直接アクセスできない。認証付きプロキシ経由で開く。

```bash
gcloud run services proxy cpp-usage-dashboard --region asia-northeast1 --project fr-dev-age --port 8501
# http://localhost:8501 を開く
```

ローカルでのコンテナ確認（サンプルデータ）:

```bash
docker build -t cpp-dash .
docker run --rm -e DATA_SOURCE=synthetic -e PORT=8080 -p 8080:8080 cpp-dash
```

デプロイ後の確認項目：権限外ユーザーのアクセス拒否、`usage_rate` の表示、フィルター操作で追加のBigQueryジョブが出ないこと、ログ、ロールバック（`gcloud run services update-traffic` で前リビジョンへ戻す）。SQL（01・02）はアプリからもデプロイからも実行しない。

### 修正の反映（手動デプロイ）

`git push` だけでは Cloud Run は更新されない。コードを修正したら、次の順で反映する。

1. 修正後、`python -m pytest tests -q` を実行する。
2. ローカルまたは Workbench で画面を確認する。
3. `./deploy.sh all` を実行する（新しいリビジョンが作成され、トラフィックが切り替わる）。実行SAと閲覧者の許可（IAM）は引き継がれる。
4. `gcloud run services proxy` で表示を確認する。
5. 問題があれば、前のリビジョンへ戻す。

```bash
gcloud run revisions list --service cpp-usage-dashboard --region asia-northeast1 --project fr-dev-age
gcloud run services update-traffic cpp-usage-dashboard --region asia-northeast1 --project fr-dev-age --to-revisions <前のリビジョン名>=100
```

### データ更新の反映（キャッシュ）

- `usage_rate` の取得結果はキャッシュされる。有効期限（TTL）は6時間。
- 更新後のデータは、TTL経過後（最大6時間）の初回アクセス時に自動で再取得する。
- 再デプロイは不要。TTL経過後の初回アクセスでBigQueryジョブが発行される。
- 自動デプロイ（Cloud Build トリガー）は採用しない。

## PDFレポートの生成

デプロイせずに共有するためのA3横PDF。設計は [07_pdf_report_design.md](../docs/design/07_pdf_report_design.md)。ノートブックを上から順に実行する。

| セル | 内容 |
|---|---|
| 1 | 設定（データソース、出典、`INCLUDE_OTHER_METRIC_TRENDS`、`INCLUDE_DEPARTMENT`）と日本語フォントの確認 |
| 2 | データ読み込みと整合性チェック（すべて `OK` であること） |
| 3〜7 | 本文5ページ（全体サマリー / 主指標の事業別推移 / 4指標ヒートマップ / 事業・シーズン比較 / 内訳・対象規模） |
| 8 | 任意の付録A：他3指標の事業別推移（`INCLUDE_OTHER_METRIC_TRENDS = True` の場合、各指標1ページ） |
| 9 | 任意の付録B：部門別ランキングとヒートマップ（`INCLUDE_DEPARTMENT = True` の場合、各1ページ） |
| 10 | `report/output/cpp_26ss_usage_report_<データ最終日>.pdf` に保存 |

本文のみは5ページ。付録Aを含めると8ページ、付録Bを含めると2ページ増え、両方を含めると10ページになる。全ページのフッターには読み込み元テーブル名またはCSVファイル名を表示する。

```bash
cd analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/report
python -m venv ~/report-venv && source ~/report-venv/bin/activate && pip install -q -r requirements.txt
jupyter lab usage_report.ipynb      # Workbench では既存の JupyterLab で開き、カーネルに上の仮想環境を選ぶ
```

- 読み取り専用。`usage_rate` のみ読み込み、SQL（01・02）は実行しない。BigQueryを使えない場合は `CSV_PATH` に `usage_rate` のCSVを指定する。
- 日本語フォントが必要。システムのフォント（IPAexGothic、Noto Sans CJK JP など）を自動検出し、なければ `japanize-matplotlib`（IPAexGothic同梱、`requirements.txt` に含む）のフォントを使う。
  - Workbench などでフォントが見つからないエラーが出たら、`pip install japanize-matplotlib` を実行し、カーネルを再起動してセル1から再実行する。
  - フォントファイルを直接指定する場合は環境変数 `REPORT_FONT_PATH`（.ttf/.otf のパス）、インストール済みフォント名の指定は `REPORT_FONT`。
- `output/` と `*.pdf` は `.gitignore` 対象。共有するPDFのみ `git add -f report/output/<ファイル名>.pdf` で追加する（現行の成果物：[report/output/](https://github.com/fastretailing-group/fr-age-cdf/tree/AGE-23652/cpp-26ss-retrospective-analysis/analyses/cpp/cpp-26ss-retrospective/01-usage-analysis/dashboard/report/output)）。閲覧権限の同じリポジトリ利用者に共有してよい内容か確認してからコミットする。

## テスト

```bash
python -m pytest tests -q
```

41件（`test_*.py` の関数38件、うちパラメータ付きを展開した件数）。BigQuery には接続せず、サンプルデータと疑似データで確認する。

| ファイル | 確認内容 |
|---|---|
| [tests/test_data_logic.py](tests/test_data_logic.py) | 集計ロジック。分子・分母の合算による率の再計算、分母0の扱い、4分類の合計が全体と一致すること、部門の再集計、キーの重複なし、事業名の変換、ヒートマップ・表の列順 |
| [tests/test_data_source.py](tests/test_data_source.py) | データ取得。`DATA_SOURCE`・`USAGE_RATE_TABLE` の検証（不正値はエラー）、必須列の欠落・キー重複・欠損・負数の検出、分母0の扱い、BigQuery 読み込み時に指定テーブルと必要な列のみ取得すること（BigQueryはモックで代替） |
| [tests/test_report_logic.py](tests/test_report_logic.py) | PDFレポートの集計。分子・分母の合算、シーズン比較の期間合計、ヒートマップの「データなし／分母0／0%」の区別、4分類の構成比、整合性チェックの検出、PDFのページ数（A3横）。 |
| [tests/test_extensions.py](tests/test_extensions.py) | 独立に計算した期待値との突合（発注数量を変えても率が変わらないこと等）、重み付き合算、欠損・重複の検出、事業 × 断面の一意性、ヒートマップの欠損断面 |

実際の BigQuery の値との一致は pytest では確認しない。確認方法は [05_dashboard_design.md の 11](../docs/design/05_dashboard_design.md#11-受入確認項目) を参照。

## データ検証

BigQuery から読み込む際、次を検証する（[data_source.py](data_source.py) の `prepare_usage_rate`）。

- 必須列がそろっている
- キー（事業・イヤーシーズン・部門・断面）に欠損・重複がない
- 分子・分母に欠損・負数がない

分母が0の場合、活用率は欠損として扱う。

## 関連ドキュメント

| 章 | 内容 |
|---|---|
| [01_plan_snapshot.md](../docs/design/01_plan_snapshot.md) | 計画断面の蓄積 |
| [02_usage_panel_sql01.md](../docs/design/02_usage_panel_sql01.md) | `usage_panel`（SQL 01） |
| [03_usage_rate_sql02.md](../docs/design/03_usage_rate_sql02.md) | `usage_rate`（SQL 02）・活用率の定義 |
| [04_data_architecture.md](../docs/design/04_data_architecture.md) | データ全体構成 |
| [05_dashboard_design.md](../docs/design/05_dashboard_design.md) | ダッシュボード設計 |
| [07_pdf_report_design.md](../docs/design/07_pdf_report_design.md) | PDF分析レポート設計 |
