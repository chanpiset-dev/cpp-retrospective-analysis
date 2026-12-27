# Phase 7B ｜ 意思入れパターンの探索

同一評価断面の全事業・全シーズンの週次データを用いる。業務ヒアリング候補を探すための記述的分類で、予測誤差・実際の操作・改善効果は測定しない。

## 実行例

02-anomaly-wave-analysis で python -m pip install -r dashboard/requirements.txt を実行する。テストは python -m pytest dashboard/tests -q 。

```python
from dashboard.data_logic import Filters, prepare
from dashboard.logic.classification import Scenario
from dashboard.logic.drilldown import choices
from dashboard.logic.pattern_clusters import analyze
from dashboard.sample.dummy_data import synthetic

weekly = prepare(synthetic())  # 既存 load_data の戻り値なら prepare 不要
scenario = Scenario(include_promo=False, include_flat=False)
result = analyze(weekly, scenario)
print(result.status, result.selected_k, result.candidates)
print(result.profiles)
view = result.visible(Filters(businesses=("01", "03"), seasons=("26Su",)))
labels = choices(view)
```

## 計算と画面の接続

- 既に全体の Phase 7A 特徴量があれば fit(items) を使う。画面⑤では初回に全体で実行し、断面・データ更新世代・判定条件・学習設定ごとに結果を保持する。今回の実装範囲は計算API。画面側のキャッシュと状態保存は後続で実装する。
- シナリオは include_promo と include_flat の4組。条件変更で対象集約や尺度が変わる。群番号は同一学習結果の中だけで有効。別条件の比較には ITEM キーで所属を突き合わせ、共通集約数と特徴を確認する。
- items は全件の特徴量、cluster、is_medoid、distance を含む。visible(filters, clusters=None) は再学習せず共通条件内で数量シェアを計算し、その後に群を絞る。空なら対象なし。画面④には choices のキーとシナリオを渡す。全体代表が表示範囲外の場合、範囲内の最小距離品番は「選択内の近似例」と区別する。
- profiles は全体の群別件数、数量、構成比、代表の ITEM、距離の平均と最大、各集約の指標の中央値、6特徴量の変換後・標準化前の中央値（feature_ 接頭辞）を返す。hint の方向は上方週数合計と下方週数合計の差、時期は各集約の初期率とピーク周辺率の群別中央値の比較。期間欠損は除く。各期間の観測集約数も確認し、僅差を過大解釈しない。初期とピークは重複し得る。
- 全期間で意思入れあり週が0の集約は「なし」として残す。距離・代表は未定義。通常範囲と除外理由を確認する。限定・売変が多い場合などは、判定条件を切り替えて調べる。

## 前処理と評価

1. Phase 7A の6特徴量を使用。上方率、下方率、最長連続週数比、初期構成比と5週目以降構成比の差、中央値の1からの絶対偏差と四分位範囲の各 log1p。属性と計画数量は距離に入れない。意思入れあり群の非有限値は拒否。
2. diagnostics は分布、分位点、異なる値の数、尺度、クリップ件数、採否を含む。correlation は Pearson 相関。定数・準定数の相関は欠損とし、採用済みの列と絶対相関0.95以上なら後の列を除外。中央値を引き四分位範囲で割る。列全体の幅が許容範囲内なら除外し、実差が残って四分位範囲だけが許容範囲内なら母標準偏差を使う。許容幅はそれぞれの両端の値と倍精度の丸め単位から計算する（[7F.3 の式と比較結果](../docs/design/03_pattern_analysis_methodology.md#precision)）。±3に制限し、マンハッタン距離を計算。元の特徴量は保持する。
3. k は既定2〜8で、対象数未満かつ異なる座標数以下。初期代表を順に最寄り距離に比例して抽出。最近傍割当と群内距離総和最小の実在品番への更新を交互に行う。同距離の割当は ITEM 順、更新は改善時のみ。局所解のため seed=42 から各候補6回実行し loss（距離総和）が最小の結果を採用。
4. candidates の silhouette は最小 loss 解の平均 Silhouette、stability は全初期値ペアの調整ランド指数（ARI）の平均。初期値依存性の指標で、別シーズンや再標本化での安定性は未評価。
5. 既定では最小群が対象の3%切り上げかつ2件以上。各群の尺度調整後の特徴量中央値を比較し、全群ペアで少なくとも1列に0.25以上の差を求める（separation）。業務上の解釈を助ける暫定基準。条件を満たす候補の最高 Silhouette から0.02以内で ARI が高い順、同点なら小さい k を推奨。
6. 業務判断では候補表、群の特徴、代表波形、件数を併読する。負の Silhouette や低い安定性、候補範囲端の選択に注意。ks、min_items、restarts は変更可能。chosen_k で評価済み候補を手動指定できる。適格候補なしは1群に保留、全件意思入れなしなら0群。「なし」は k に含めない。

ダミーデータの分布や推奨群数は本番の結果を示さない。Phase 7C では分類結果を固定し、群別の数量シェア・属性構成・除外理由を比較する。
