# CPP タスク②-i ダッシュボードのデータ基盤

Phase 2 は週次データの取得、検証、判定と集計まで。画面は次フェーズで追加する。
既存の report/cpp_report を参照するため、リポジトリ内の配置を保つ。

## ローカル確認

Python 3.12 で検証。02-anomaly-wave-analysis/ を作業ディレクトリにする。

```bash
python -m pip install -r dashboard/requirements.txt
python -m pytest dashboard/tests -q
DATA_SOURCE=synthetic python - <<'PY'
from dashboard.data_source import load_data
from dashboard.data_logic import Filters, populations
from dashboard.logic.classification import Scenario, classify
from dashboard.logic.metrics import by_period, category_details, summary

base = load_data()
weekly = classify(base, Scenario())
target, peers = populations(weekly, Filters())
print(summary(target))
print(by_period(target, ("yrssn",)))
print(category_details(peers).head())
PY
```

標準は synthetic。既存 make_weekly で生成し、26Sp の UT を別カテゴリにして対象なしを検証する。
件数・傾向は本番と一致しない。pytest の BigQuery テストはモックのみ。
Streamlit 外から呼ぶ場合、ランタイムがない旨の警告が出ることがある。

## GCP での接続設定

認証済みの単一権限環境でのみ使用する。環境変数 DATA_SOURCE=bigquery、
TASK_I_TABLE=project.dataset.table、TASK_I_SNAPSHOT=YYYY-MM-DD を明示する。
GCP_PROJECT は任意。実行環境の ADC と参照権限を使う。
sql/load_weekly.sql は指定断面に対する SELECT のみ。中間テーブルの再作成は行わない。
キャッシュは取得条件と仕様バージョンごとに6時間、最大4件。
load_data(refresh=True) で現在の条件だけ再取得する。異なる権限の利用者間ではプロセスを共有しない。
データ・認証情報・本番の出力はコミットしない。

## 集計の約束

- prepare は対象断面の全週に一度実行する。週次キーは snapshot_week、bu_cd、yrssn、sls_sum_id、sales_week。
  重複、断面混在、指数欠損、標準判定・ピーク不整合等は停止する。該当断面が空の場合も取得エラーとして区別する。
- classify は reason と is_adjusted を保存し、reason_scenario、is_adjusted_scenario、added、up、down を返す。
  Scenario(include_promo=False, include_flat=False) が標準。各 True で該当除外のみ解除。
  同値と限定・売変の重複は、両方を解除したときだけ追加する。数量ゼロと通常範囲は常に除外し、分母に残す。
  observed_run_length は評価期間内の連続週数。期間外を含む元の判定は reason を優先する。
- populations は対象と比較元を返す。Filters の businesses は事業コード、seasons、departments、categories とも
  タプル指定。None は全件、空タプルは0件。ut は True / False / None。前後空白除去後に UT 完全一致。
  category_details にはカテゴリと UT 条件を適用する前の比較元を渡す。
  direction_mask は表示専用。率の計算前に行を落とさない。
- summary と by_period の期間IDは 0 全期間（販売開始前を含む）、1 販売開始週0〜3、2 最寄り計画ピーク±2。
  月曜始まり。同率ピークはすべて残し、等距離なら早い週を採用。期間は独立で合算不可。
  by_period の既定は事業・季別。合算には dims=("yrssn",) を使う。
  分母ゼロの率は None または欠損。対象なしを 0% に変換しない。
- 表Fの計画数量シェアとピーク近傍あり集約率には全期間の summary を使う。
  計画数量シェアの分子は1週以上ありの集約の全週数量。中央値と方向割合はあり週が対象。
  図12の同部門比較は report.cpp_report.core_category.details を利用する。
- 指数から補正前の数量を復元しない。計画ピークは需要ピークと区別する。判定は操作履歴ではない。
