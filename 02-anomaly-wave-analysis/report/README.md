# ②-i 本番レポート（BigQuery → DataFrame → notebook）

意思入れケースの違和感特定（タスク②-i）を、実データで再現するためのnotebookです。事業(bu_name)×シーズン(yrssn)ごとに可視化します。評価断面は 2025-08-25 固定です。

## 流れ

1. `../sql/01_task_i_intent.sql` で中間テーブル `task_ii_i_sls_sum_weekly_adjustment`（販売集約×週）を作成。notebookの `CREATE_TABLE = True` でも実行できる。
2. `sql/q1〜q8` の集計クエリを実行し、DataFrameに読み込む。
3. `task_i_report.ipynb` をセルごとに実行して図・表を確認し、PDFを保存する。

## 集計クエリと図

| SQL | 図・表 | 内容 |
|---|---|---|
| `q1_index_band.sql` | 図1 / 図1q / 図1qa / 図1b / 図1bq / 図1bqa | 週 × adjst_val区分（>=1.5は1.5-2/2-3/3-5/>=5に細分、qでadjst_valから再計算。集約数・週内割合。図1q・1bqは補正後計画数量ベースの割合）。図1bは意思入れ候補のみ（`CANDIDATE_DENOM`、標準は`"candidate"`=分母が候補全体で列合計100%。`"all"`で全集約を分母に切替）。図1qa・1bqaは割合でなく実数量（sls_qty合計）をセル数字なし・グラデーションバー付きで表示（色は事業ごとに2シーズン共通） |
| `q2_reason.sql` | 図2 | 週 × 判定区分（通常範囲/同値3週以上連続/限定・売変/意思入れ候補/指数欠損） |
| `q3_candidate_direction.sql` | 図3 | 意思入れ候補週のadjst_val区分（1.5-2、2-3、3-5、>=5まで細分）別の件数と中央値。全事業はSQLで直接集計 |
| `q4_peak_offset.sql` | 図4 | 最寄りのピークからの距離別に集約×週を集計。図4の候補率＝候補数÷（候補＋限定・売変＋通常範囲＋同値3週以上連続）。判定が「指数欠損」の行は除く。近傍（±2週）は分子と分母をそれぞれ合算してから割る。図4bは指数欠損を含む全5区分の構成比 |
| `q7_top_n_detail.sql` | 図5 | 計画数量が大きい上位N集約の推移（`TOP_N`、`RANK_BY`、`TOP_N_PER_DEPT` で指定。既定は部門ごとに1集約まで。縦軸は0始まり、adjst_valが大きい集約は右軸をlog表示） |
| `q5_summary.sql` | 表F、図6 | 事業×シーズン×部門のサマリー、部門×事業の候補率、図6b（方向の内訳: 上方のみ/下方のみ/両方） |
| `q8_candidate_weeks_dist.sql` | 図8 | 候補のある集約の候補週数の分布（1週/2週/3-4週/5週以上） |
| `q6_dept_reason.sql` | 図7 | 部門×週の候補率（立ち上がり期との関係） |

## 定義

- 意思入れ候補: 限定・売変（`prom_perd>0` または `mkdn_rtio>0`）、通常範囲（0.9<adjst_val<1.1）、同値3週以上連続のいずれにも当たらない週。確定ラベルではない。
- ピーク週: 評価期間内の補正後 `sls_qty` が最大の週。同値は全てピーク週。
- ピーク近傍: いずれかのピーク週の前後2週（±14日）。週ごとに最も近いピーク（同距離は早い方）までの差を `weeks_from_peak` に持つ。
- 全事業の割合は、件数を合算してから割る。
- 部門の率は分母が5未満のセルを灰色にする（`report_plots.MIN_N`）。

## 実行

```bash
pip install -r requirements.txt
jupyter lab task_i_report.ipynb   # DATA_SOURCE を "bigquery" または "synthetic" に設定
python -m unittest discover -s tests
```

`synthetic` はダミーデータで、実データの傾向を表さない。実データPDFと `output/` はGitに含めない。
