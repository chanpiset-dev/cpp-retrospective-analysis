# Phase 7C ｜ 商品属性と調査優先度

## 画面⑤での利用例

02-anomaly-wave-analysis で実行。依存関係は dashboard/requirements.txt。テストは python -m pytest dashboard/tests -q 。

```python
from dashboard.data_logic import prepare, Filters
from dashboard.logic.classification import Scenario
from dashboard.logic.pattern_clusters import analyze
from dashboard.logic.pattern_business import build
from dashboard.logic.drilldown import choices
from dashboard.sample.dummy_data import synthetic

weekly = prepare(synthetic())  # load_data は既に prepare 済み
s = Scenario(include_promo=False, include_flat=False)
result = analyze(weekly, s)
population = build(weekly, result)

# ここから表示更新。全体での分類・代表は固定する
f = Filters(businesses=("01","03"), seasons=("26Sp","26Su"))
v = population.view(f, mode="cluster")  # "pattern" は初期×ピークのルール
impact = v.impact()
attributes = v.attributes(("bu_cd","yrssn"))
ut = v.attributes(("yrssn","is_ut"))
screened = v.screen(min_qty=1000)  # 下限は例
candidates = v.interviews(top=3)
labels = choices(candidates)
```

- build は全週から7A特徴量を照合し、7Bの判定設定で週次指数とルール群の代表を準備する。断面・データ更新・判定2フラグ・学習設定ごとに全体結果と一緒にキャッシュする。4条件で別々に作り、異なる学習の群番号は直接比較しない。
- view は共通条件（事業、シーズン、部門、コアカテゴリ、UT）を適用する。群クリックは各表を計算した後で group 列を絞る。空結果は対象なし。④へは ITEM（断面、事業、シーズン、販売集約ID）、共通条件、判定設定、分類方式、群を保持する。画面側の状態管理は後続で行う。

## 調査候補の読み方

impact の item_share と plan_share は選択内の全対象集約数と補正後計画数量合計が分母。全体基準は v.items.global_plan_share を群別に合計する。小さい群は small で警告する（既定5件未満、変更可）。計画数量は調査の規模感を示す。予測誤差、損失、補正量、改善余地の金額は測れない。

|比較軸|定義|
|---|---|
|week_rate|群内の意思入れあり集約週数 ÷ 観測集約週数。ゼロ数量週・除外週も分母に含む|
|affected_share|群内で1週以上ありの集約数 ÷ 選択内全件。affected_rate は群内を分母とする|
|plan_share|群内の全計画数量 ÷ 選択内の全計画数量|
|median_abs_gap|意思入れあり週の指数と1の絶対差の中央値。方向が相殺されない|
|median_run|各集約の最長連続あり週数の中央値。なしは0週|

- 各軸の降順順位と、全軸で同等以上かつ1軸以上で上回る他群（dominated_by）を返す。他群に上回られない群が frontier。ヒアリングの比較候補であり、優劣や原因の確定には使わない。未定義軸がある群は順位と判定を欠損にする。少数群も残すため件数を併読する。
- up_share、down_share はあり週が分母。launch_ と peak_ はそれぞれ初期4週、計画ピーク±2週。重複期間を独立集計し、0分母は欠損。median_idx と index_iqr は該当する全意思入れあり週から直接計算する。7Bの品番別統計の中央値とは集計単位が異なる。

## 属性の偏り

attributes は bu_cd、yrssn、dept_cd_name、core_category、is_ut の組み合わせを受ける。カテゴリの部門差を残すには部門とカテゴリを併用する。

- Lift = (cell_n / group_n) ÷ (attr_n / base_n)。選択母集団に比べ、群の中で属性がどれだけ多いかを集約数で表す。1より大きければ相対的に多い。因果や有意差を示さない。
- 母集団に存在する属性で群内0件なら0。UTは完全一致で、対象なしは available=False、割合とLiftは欠損。他の未観測組は行なし。small はセル・群・属性のいずれかが閾値未満。
- 事業×シーズンを指定すると組み合わせの偏りを選択全体と比較する。特定事業内のシーズン差を見る場合は先に事業を絞る。UT比較ではUTフィルターを解除する。

## 商品の抽出と波形確認

- screen の none はあり0週、rare は0超かつ既定10%以下。stable_high_qty は数量下限を満たし、あり率10%以下、数量正・非販促・通常範囲の週が全週の80%以上かつ連続4週以上。many_exclusions は選択判定で限定・売変または同値連続が除外理由の週が50%以上。重複週は1回。判定切替前の該当状況は is_promo_share と flat_observed_share を参照。各閾値は変更可。複数フラグは重なり得る。実績との照合前に予測精度を判断しない。
- interviews は代表、数量、頻度、あり週の最大絶対乖離（対象週と元指数付き）、代表からの距離で抽出する。上位件数は理由ごと。正の値だけを対象に同点は ITEM 順。候補理由が重なるため、商品数を数える際は ITEM で重複排除する。
- cluster は7Bの代表、pattern は7Bと同じ全体尺度で各ルール群内の距離総和が最小の実在集約。距離は意思入れあり集約のみ定義。代表が表示対象外なら最も近い対象を近似例と明記。全週なし群は代表や距離を設けず数量上位を調査する。
