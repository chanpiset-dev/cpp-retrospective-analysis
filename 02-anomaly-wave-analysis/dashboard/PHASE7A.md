# 販売集約別パターン分析 ｜ Phase 7A

## 手元での確認

既存プロジェクトのルートに追加する。依存関係は dashboard/requirements.txt を継承。02-anomaly-wave-analysis から以下を実行。

```bash
python -m pytest dashboard/tests/test_patterns.py -q
```

```python
from dashboard.sample.pattern_cases import pattern_cases
from dashboard.data_logic import prepare, Filters
from dashboard.logic.classification import Scenario
from dashboard.logic.pattern_features import features, cluster_input
from dashboard.logic.pattern_summary import select, compare, summarize
from dashboard.logic.pattern_rules import quiet_candidates
from dashboard.logic.drilldown import choices

weekly = prepare(pattern_cases())  # 合成16集約。既存 load_data の戻り値は prepare 済み
standard = features(weekly)
selected = features(weekly, Scenario(include_promo=True, include_flat=False))
delta = compare(standard, selected)
f = Filters(businesses=tuple(delta.bu_cd.unique()), seasons=tuple(delta.yrssn.unique()))
matrix = summarize(delta, f, dims=("bu_cd","yrssn"), transition=True)
shown = select(delta, f)
labels = choices(shown.loc[shown.changed])
# 閾値は動作例。業務上の確定値ではない
quiet = quiet_candidates(shown, min_qty=100, min_run=4, min_normal_share=.8, max_adjusted_rate=.1)
X = cluster_input(standard)
```

## 集計単位と判定

- 単一の評価断面内で事業・シーズン・販売集約IDごとに1行。既存 ITEM に合わせ断面もキーに保持。部門・コアカテゴリ・事業名・UTフラグも保持する。
- prepare を通した全週で features を実行。必須欠損・非有限値・週重複・総数量が正でない集約は既存検証で拒否。コアカテゴリ欠損は未設定、限定・売変の欠損フラグは非該当。欠週は補完しない。
- classify の標準優先順は数量ゼロ、通常範囲、同値連続、限定・売変、意思入れあり。include_promo と include_flat を独立に切替。両条件重複週は双方を解除した場合のみ意思入れに戻る。数量ゼロと通常範囲は常に除外。
- 初期は販売開始週から4週、ピークは補正後計画数量の全最大週の前後2週の和集合。初期とピークの共通週は両期間に各1回、全期間では1回だけ計上。overlap_weeks で把握する。ピークは実需ピークとは限らない。

## 特徴量

接頭辞なしは販売開始前を含む全期間。以下の期間指標は launch_ と peak_ にも共通。率は0〜1。

|列|定義|
|---|---|
|weeks, adjusted|期間の観測週数、シナリオ判定あり週数|
|up_n, down_n|あり週のうち指数1.1以上、0.9以下の週数|
|week_rate, up_rate, down_rate|それぞれ adjusted, up_n, down_n を weeks で割る。判定除外週を分母に残す|
|up_share, down_share|各方向の件数 ÷ adjusted。意思入れなしなら欠損|
|direction|対象週ありなら上方のみ・下方のみ・混在・意思入れなし。0週なら対象なしで率は欠損|

|全期間の列|定義|
|---|---|
|pattern|初期 × ピークの順。16区分に加え対象なしを含む組み合わせを別途保持|
|median_idx, index_iqr|意思入れあり週だけの指数中央値と第3四分位−第1四分位。0件は欠損、1件の幅は0。極端値も原値で保持|
|intent_run|方向を問わず意思入れありの最長連続週数。欠週で中断|
|before_share, initial_share, later_share|意思入れあり週に占める開始前、初期、5週目以降の割合。0件は欠損|
|concentration|上の3区分であり件数が最大の時期。同率は併記。期間長の影響を受けるため頻度の比較には各期間の率を使う|
|normal_share, is_promo_share, flat_observed_share|全観測週に占める通常範囲（0.9超1.1未満）、限定・売変、評価期間で同値が3週以上連続した区間の割合。重複可。観測連続週数から元判定を上書きしない|
|excluded_zero/normal/flat/promo 各列の末尾に _share|優先順位適用後の各除外理由の週数 ÷ 全週数。4列と week_rate の合計が1|
|clean_share, clean_run|数量が正、限定・売変なし、通常範囲を同時に満たす週の全週比と最長連続週数。1付近で一定の週も含む|
|plan_qty, global_plan_share|全週の補正後計画数量合計と全対象数量に占める割合。売上・損失・補正量を表さない|

候補抽出は数量下限、連続週下限、通常範囲かつ非販促・正数量の週割合下限、意思入れ率上限のすべてを満たす集約。しきい値は利用側で明示する。実績・補正前数量・操作履歴がないため予測精度や操作の有無を断定しない。

## 画面⑤と④への接続

- compare は標準と選択のキーを照合し standard_pattern、changed（分類変更）、rate_delta（選択率−標準率）を追加。率だけが変わることもある。
- summarize には全体の1シナリオを渡す。dims は空、事業、シーズン、両方。transition=True は標準→選択の組み合わせ。items_share と plan_qty_share は各表示グループの base_items と base_plan_qty が分母。global_item_share と global_plan_share はフィルター前の全体基準。空結果は対象なし。観測された組だけ返すため、母集団ありの空セルのみ画面側で0補完する。
- select の selected_plan_share は共通条件内の数量比。パターン選択は分母計算後に行う。画面⑤で Filters、Scenario、選択パターン、choices の ITEM キーを保持し、画面④では同じキーで全週を取得する。今回UI・状態保存処理は含まない。

## Phase 7B

cluster_input は方向別率2列、最長連続週数÷観測週数、初期構成比−5週目以降構成比、log1p(中央値と1の絶対差)、log1p(四分位範囲) の6列。IDは索引のみ。合計率や属性・数量は入れない。混在時に中央値が1付近になる場合は個別波形と幅も確認する。

意思入れなしは時期・強度・幅が未定義。行を保持し、7Bで別群として管理する案を推奨。残りは全事業・全シーズンで定数列、相関、極端値、尺度を確認し、頑健な尺度調整と距離を検証する。条件別に学習結果を保存し、表示フィルターでは再学習しない。別学習のクラスター番号を直接比較しない。代表品番、件数、計画数量シェア、分類の安定性を併記する。
