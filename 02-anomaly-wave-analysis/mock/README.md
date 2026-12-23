# タスク② モック分析（ダミーデータ）

設計書（[01_anomaly_wave_design.md](../docs/design/01_anomaly_wave_design.md)）の分析方針を、**ダミーデータで一通り動かした**ものです。実データ・外部テーブルにはアクセスしていません。

- 目的: 指標・判定ルール・分類・クロス分析の**手順と見え方の確認**。
- 数値は実データの傾向ではありません。閾値は仮置きで、実データの分布確認後に決めます。
- ②-iの評価断面は2025-08-25に固定し、評価期間は月初・月末にかかる月曜週も含めます。
- ②-iの本番データ用SQL案は[../sql/01_task_i_intent.sql](../sql/01_task_i_intent.sql)。未適用の対象条件とその理由はSQLコメントに記載しています。

## レポート（サブタスク別）

| サブタスク | レポート | コード |
|---|---|---|
| ②-i 意思入れケース（販売集約 × 週） | [reports/01_intent_mock.md](reports/01_intent_mock.md) | `src/task_i_intent.py` |
| ②-ii CPP波形の予測誤差（計画集約 × 週） | [reports/02_wave_error_mock.md](reports/02_wave_error_mock.md) | `src/task_ii_wave_error.py` |
| ②-iii 異常パターン・影響範囲（クロス・対応カバレッジ） | [reports/03_cross_impact_mock.md](reports/03_cross_impact_mock.md) | `src/task_iii_cross.py` |
| ダミーデータの仕様・仕込み | [reports/00_dummy_data_spec.md](reports/00_dummy_data_spec.md) | `src/gen_dummy_data.py` |

## 再現方法

```bash
cd analyses/cpp/cpp-26ss-retrospective/02-anomaly-wave-analysis/mock
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python src/run_all.py   # データ生成 → ②-i → ②-ii → ②-iii → reports/ を更新
```

乱数シードは固定（`gen_dummy_data.py` の `SEED`）。同じ手順で同じ結果になります。`data/` はリポジトリの `.gitignore` 対象のため、CSVはコミットせず `run_all.py` で再生成します。

## 構成

```
mock/
├── requirements.txt
├── src/
│   ├── common.py            # 期間・閾値（仮置き）・共通関数
│   ├── gen_dummy_data.py    # ダミーデータ生成
│   ├── task_i_intent.py     # ②-i
│   ├── task_ii_wave_error.py# ②-ii
│   ├── task_iii_cross.py    # ②-iii
│   └── run_all.py           # 一括実行
├── data/                    # ダミー入力と中間結果（CSV）
└── reports/                 # 分析結果（md）と figures/
```

本番データ用BigQuery SQL案は、隣接する`../sql/01_task_i_intent.sql`にあります。

## 実データへ移すときの差し替え点

- `data/*.csv` の読み込みを、BigQuery等の実テーブルの読み込みに置き換える。
- `common.py` の評価期間・閾値を、確定した定義に置き換える。
- 先に確認する事項は設計書10章（補正済み実績、CPP波形の出力元、評価断面、対応表など）。
