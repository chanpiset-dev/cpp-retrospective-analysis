# CPP タスク②-i 意思入れ分析ダッシュボード

全体傾向から商品属性・意思入れパターンを絞り、個別の波形と調査候補を確認する。

| 画面 | 主な操作 |
|---|---|
| ① 全体サマリー | 販売集約への広がりと週次の頻度を区別し、表Fと図3で比較 |
| ② 時期・方向分析 | 販売開始・計画ピークを揃え、限定・売変と同値連続の扱いを変更 |
| ③ 商品属性分析 | バブルまたは検索でカテゴリを選び、一覧から1行選択して④へ |
| ④ 個別集約分析 | ID検索、前後移動、代表との比較。専用ボタンで元の画面に戻る |
| ⑤ 意思入れパターン分析 | 16分類から全期間の特徴、属性の偏り、ヒアリング候補へ進む |

[指標・操作・本番照合チェックリスト](PHASE7F.md) ｜ [特徴量](PHASE7A.md) ｜ [分類](PHASE7B.md) ｜ [業務指標](PHASE7C.md) ｜ [画面⑤](PHASE7D.md) ｜ [個別比較](PHASE7E.md)


既存の report/cpp_report を参照するため、リポジトリ内の配置を保つ。

[GCP の JupyterLab で BigQuery から起動](#gcp-の-jupyterlab-で-bigquery-から起動)

## ダミーデータで起動

リポジトリ直下から以下を実行する。テーマ設定を読み込むため dashboard ディレクトリで起動する。

```bash
cd 02-anomaly-wave-analysis/dashboard
python -m pip install -r requirements.txt
DATA_SOURCE=synthetic python -m streamlit run app.py --server.address 127.0.0.1
```

- 共通条件はサイドバーの各項目を展開して指定する。全解除は対象0件。初期化すると全事業・全季・全部門・全カテゴリ、標準判定に戻る。
- KPIは選択範囲の全期間。図3aは時期別の率と方向、表Fは4指標の切り替え、図3bは期間と件数・構成比の切り替えに対応する。
- カメラボタンで各図のPNGを保存。各セクション下の明細からUTF-8 BOM付きCSVを保存できる。
  時期別の明細には選択事業計と事業別の両方が含まれる。合計行と各事業の加算や、期間をまたぐ加算は避ける。
- 図3bは report の指数区分を使用。区分内の中央値は手元の全該当行で計算するため、q3 の近似分位点と差が出る場合がある。
- 実データへの接続は下記設定を参照。ブラウザに出すデータや保存したCSV・PNGを外部公開しない。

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

## GCP の JupyterLab で BigQuery から起動

### 1. Terminal で準備する

作業ブランチ `feature/task2-intent-dashboard` のリポジトリを開く。
`dashboard/` と `report/` は隣り合わせに配置する。タスク1の仮想環境を再利用する場合は先に有効化する。
JupyterLab の Terminal でリポジトリ直下から実行する。

```bash
cd 02-anomaly-wave-analysis/dashboard
python -m pip install -r requirements.txt
```

### 2. 同じ Terminal で接続先と評価断面を指定して起動する

タスク1の 8501 と重ならないように 8502 を使用する。Notebook と同じ中間テーブルを読み込むため、再作成は不要。

```bash
export DATA_SOURCE=bigquery
export GCP_PROJECT=fr-dev-age
export TASK_I_TABLE=fr-dev-age.dev_tdse_cpp_retrospective.task_ii_i_sls_sum_weekly_adjustment
export TASK_I_SNAPSHOT=2025-08-25

python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8502
```

### 3. ブラウザで開く

タスク1と同じプロキシ構成なら [http://localhost:8080/proxy/8502/](http://localhost:8080/proxy/8502/) を開く。
JupyterLab の URL が異なる場合は、末尾の `/lab` 以降を `/proxy/8502/` に置き換える。末尾のスラッシュを含める。
ポート使用中の場合は起動コマンドと URL の両方で同じ空きポートに変更する。停止は Terminal で `Ctrl+C`。

### 4. 標準判定で PDF と照合する

1. ヘッダーが「BigQuery」、評価断面が `2025-08-25` であることを確認する。「ダミーデータ」と表示された場合は停止し、手順2を同じ Terminal で再実行する。
2. 「条件を初期化」を押し、全体サマリーで全6事業・26Spと26Suの両方を選択した状態にする。対象販売集約数、対象集約×週数、あり集約率、意思入れ率、上方割合を26SSレポートの表F（p.37–38）と図3a（p.19）に照合する。合算率は各季の分子・分母をそれぞれ合計してから割る。
3. シーズンを26Suだけに絞り、「時期・方向分析」で両スイッチをオフにする。「期間別の比較」の初期4週とピーク±2週について、意思入れ率・上方割合・指数中央値を図3aの26Su全事業行と照合する。

### 認証とキャッシュ

認証済みの単一権限環境でのみ使用する。環境変数 DATA_SOURCE=bigquery、
TASK_I_TABLE=project.dataset.table、TASK_I_SNAPSHOT=YYYY-MM-DD を明示する。
GCP_PROJECT は任意。実行環境の ADC と参照権限を使う。
sql/load_weekly.sql は指定断面に対する SELECT のみ。中間テーブルの再作成は行わない。
キャッシュは取得条件と仕様バージョンごとに6時間、最大4件。
サイドバーの「データを再取得」で現在の条件だけ再取得する。異なる権限の利用者間ではプロセスを共有しない。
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

## 画面② 時期・方向分析

- 共通フィルターで選択した事業・季を合算する。単一の事業や季を確認するにはサイドバーで絞り込む。
- 限定・売変と同値3週以上のスイッチは画面①にも反映する。「標準判定に戻す」は共通フィルターを維持し、「条件を初期化」は全選択に戻す。
- 左列を販売開始週、右列を最寄り計画ピーク週に合わせ、各相対週の実観測件数を分母とする。複数ピークで同じ相対週に入る複数行も残す。
- 図1i・4aの意思入れ率と方向、図1j・4cの当週ありの計画数量と指数、図1m・4bの判定構成を切り替える。標準判定の点線は方向図では上方（下方のみ表示時は下方）、判定構成では意思入れありの割合。
- 期間別CSVには全期間・初期4週・ピーク±2週、相対週別CSVには両基準の全指標を収録。両基準は同じ週次データを使うため合算しない。差は選択値から標準値を引く。比率差0.01が1ポイントに相当する。
- 追加集約CSVには追加週を持つ全ての集約を収録。「初めて該当した集約のみ」を選ぶと、標準で1回以上ありの集約を除き、追加週CSVも同じ範囲に絞る。両CSVは追加週がある場合に表示する。

## 画面③ 商品属性分析

- サイドバーで事業を1つ選ぶと事業別、複数なら選択事業合算。画面②の判定条件を全図表に適用する。
- 図12aの1点は部門×コアカテゴリ。横軸は1週以上ありの集約率、縦軸は全対象週に占めるありの割合。破線は各季の表示対象全体を分子・分母から再集計した率。面積は全期間の補正後計画数量に比例し、選択事業範囲内で全季共通の最大数量を使う。異なる事業範囲の面積は比較できない。
- UTは前後空白を除く完全一致。対象がない季は対象なし。点が重なる場合は検索で季・部門・カテゴリを選択できる。選択解除で詳細を閉じる。
- 図12dは選択した点の全期間・初期4週・計画ピーク±2週を比較する。期間は重複し得る。
- 図12eは同じ季・事業・部門内で各カテゴリの全期間の意思入れ率から、そのカテゴリ以外の合算率を引く。比較相手はUT・カテゴリ絞り込み前のデータから計算する。比較相手のある事業だけを対象カテゴリの集約×週数で加重平均するため、対象事業が減るとKPIと比較用の率が異なる。比較不能は0ポイントに置換しない。
- 販売集約一覧で1行を選択し、個別集約分析へ進む。評価断面・事業コード・季・集約IDを保持する。「商品属性分析に戻る」で元のカテゴリを確認できる。
- 図6aは部門×事業のあり集約率。最低対象集約数はカテゴリ集計表とそのCSVのみに適用し、合算5件・事業別1件を初期値とする。列見出しで並べ替え、グラフのカメラでPNG保存が可能。

## 画面④ 個別集約分析（図5）

画面③でバブルを選び、販売集約一覧で1行を選択して「個別集約分析へ」を押す。画面④の検索欄では共通フィルター内の全販売集約を検索できる。別の集約を探す場合はサイドバーの絞り込みも確認する。「商品属性分析に戻る」で元のカテゴリへ戻る。

- 上段の星は補正後計画数量が最大の全週。黄色は各ピークの前後2週、青は販売開始週から4週。ピーク相対週は最寄りのピークを使い、同距離なら早い週を採用する。
- 下段の三角は画面②の条件で意思入れありとなった週の方向、白丸は標準からの追加、ひし形は限定・売変。紫の背景は評価期間内で観測した同値3週以上の区間。期間外にまたがる連続は短く見えるため、標準判定帯には元データの判定理由を使う。週数から元判定を作り直さない。
- 指数軸の自動表示は最大値が5を超えると対称対数（絶対値1まで線形、以降は常用対数）。対数指定で0以下がある場合も対称対数を使う。補正前数量の復元は行わない。
- 「グラフの表示設定」で強調表示や判定帯を切り替える。カメラで現在のグラフをPNG保存できる。週別詳細で理由変更週に絞っても、CSVには選択集約の全週・元の指数・両判定・判定条件を出力する。

ダミーで同率ピークと極端値を再現する場合のみ、dashboard ディレクトリで次を実行する。

```bash
DATA_SOURCE=synthetic CPP_DEMO_CASES=1 python -m streamlit run app.py --server.address 127.0.0.1
```

画面④で `DEMO-PEAK` または `DEMO-EXTREME` を検索する。後者は指数1,250を含む。この2集約は通常のダミーデータやBigQuery利用時には追加されない。

## 画面⑤ 意思入れパターン分析

- 「パターン全体像」で比較指標を選ぶ。16分類は初期とピークのルール固定。週別図と一覧は K-medoids に切替可能。
- 「クラスタリング分析」で群の特徴と代表を確認する。設定を展開して候補数と安定性を比較できる。
- 「商品属性・影響度」で属性を切り替え、Liftと該当件数、数量シェア、調査候補を確認する。
- 「ヒアリング候補・指数安定商品」で群と理由を選び「④で開く」。抽出閾値は全抽出フラグのCSVにも記録。④から専用ボタンで戻ると遷移前の条件に戻る。
- ②④⑤の判定条件は全画面で共有。事業やシーズンを変えても全体で学習した群は固定。判定や群数を変更したら番号で対応付けない。

負荷確認は dashboard ディレクトリで次を実行する。通常の合成データと同じ生成方法で6事業 × 2シーズン × 71集約。追加デモより優先し、BigQuery選択時には無効。

```bash
DATA_SOURCE=synthetic CPP_LOAD_TEST=1 python -m streamlit run app.py --server.address 127.0.0.1
```
