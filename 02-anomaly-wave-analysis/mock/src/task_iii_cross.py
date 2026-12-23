"""②-iii 異常パターン・影響範囲のモック分析（②-i × ②-ii のクロス、対応カバレッジ）。

前提: task_i_intent.run() / task_ii_wave_error.run() の結果（data/intent_agg.csv, data/wave_error_agg.csv）
出力: data/cross_plan_agg.csv, reports/figures/03_*.png
"""
import numpy as np
import pandas as pd

from common import BUS, DATA_DIR, FIG_DIR, md_table, pct, plt


def build(ri: dict, rii: dict) -> dict:
    mapping = pd.read_csv(DATA_DIR / "agg_mapping.csv")
    sales_master = ri["master"]
    m_i = ri["m"]
    d_ii = rii["d"]
    intent_wk = ri["wk"]

    # 対応カバレッジ（販売集約側）
    tgt_i = ri["targets"]
    cov_rows = [("販売集約（全体）", len(sales_master)),
                ("②-i 対象集約（条件適用後）", len(tgt_i)),
                ("断面テーブルに存在", len(m_i))]
    mp_ids = set(mapping["sls_sum_cd"])
    n_mapped = int(m_i["sls_sum_cd"].isin(mp_ids).sum())
    cand = mapping.groupby("sls_sum_cd")["plan_agg_cd"].nunique()
    uniq_ids = set(cand[cand == 1].index)
    dup_ids = set(cand[cand > 1].index)
    n_unique = int(m_i["sls_sum_cd"].isin(uniq_ids).sum())
    n_dup = int(m_i["sls_sum_cd"].isin(dup_ids).sum())
    cov_rows += [("対応表に載る", n_mapped), ("　うち一意対応", n_unique)]
    plan_ok = set(d_ii.loc[d_ii["status"] == "算出", "plan_agg_cd"])
    uniq_map = mapping[mapping["sls_sum_cd"].isin(uniq_ids)]
    m_x = m_i.merge(uniq_map[["sls_sum_cd", "plan_agg_cd", "mapping_method"]], on="sls_sum_cd")
    n_to_plan = int(m_x["plan_agg_cd"].isin(plan_ok).sum())
    cov_rows.append(("　うち計画集約が②-ii算出対象", n_to_plan))
    coverage = pd.DataFrame(cov_rows, columns=["段階", "販売集約数"])
    coverage["②-i対象に対する比"] = coverage["販売集約数"].where(coverage.index >= 2) / len(m_i)

    # 内訳（②-i対象の販売集約）
    breakdown = pd.DataFrame([
        ("一意に対応（master_direct）", int(m_x["mapping_method"].eq("master_direct").sum())),
        ("一意に対応（sku_based）", int(m_x["mapping_method"].eq("sku_based").sum())),
        ("複数の計画集約に対応（重複・クロス分析から除外）", n_dup),
        ("対応なし（未対応）", int((~m_i["sls_sum_cd"].isin(mp_ids)).sum())),
    ], columns=["区分", "販売集約数"])
    breakdown["比"] = breakdown["販売集約数"] / len(m_i)

    # 計画集約単位に集約
    def agg_intent(g):
        top = g.sort_values("intensity", ascending=False).iloc[0]
        return pd.Series(dict(
            n_sales=len(g), intent_any=bool(g["has_intent"].any()),
            intent_notable=bool((g["case_class"] == "顕著な意思入れ").any()),
            max_intensity=g["intensity"].max(), top_direction=top["direction"]))
    pa = m_x.groupby("plan_agg_cd").apply(agg_intent, include_groups=False).reset_index()
    cross = d_ii.merge(pa, on="plan_agg_cd", how="left")
    cross["has_i_data"] = cross["n_sales"].notna()
    cross["intent_any"] = cross["intent_any"].fillna(False).astype(bool)
    cross["intent_notable"] = cross["intent_notable"].fillna(False).astype(bool)
    cross["top_direction"] = cross["top_direction"].fillna("（②-iなし）")
    cross.to_csv(DATA_DIR / "cross_plan_agg.csv", index=False)
    return dict(coverage=coverage, breakdown=breakdown, cross=cross, intent_wk=intent_wk,
                n_plan_target=len(d_ii), n_plan_ok=len(plan_ok), mapping=mapping)


def lift_table(df: pd.DataFrame, col: str, flag: str, min_n: int) -> pd.DataFrame:
    base = df[flag].mean()
    g = df.groupby(col).agg(件数=(flag, "size"), 該当=(flag, "sum")).reset_index()
    g["該当率"] = g["該当"] / g["件数"]
    g["全体比(倍)"] = g["該当率"] / base if base > 0 else np.nan
    g["候補"] = np.where((g["件数"] >= min_n) & (g["全体比(倍)"] >= 1.5), "◎ 要確認", "")
    return g.sort_values("全体比(倍)", ascending=False)


def figs(res: dict, rii: dict):
    FIG_DIR.mkdir(exist_ok=True, parents=True)
    cov = res["coverage"]
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.barh(cov["段階"][::-1], cov["販売集約数"][::-1], color="#4C78A8")
    for i, v in enumerate(cov["販売集約数"][::-1]):
        ax.text(v, i, f" {v}", va="center", fontsize=8)
    ax.set_title("販売集約 → 計画集約 の対応カバレッジ")
    fig.tight_layout(); fig.savefig(FIG_DIR / "03_coverage.png", dpi=120); plt.close(fig)

    cr = res["cross"]
    cr = cr[cr["has_i_data"] & (cr["status"] == "算出")]
    pats = ["異常なし", "総量過小", "総量過大", "ピークずれ", "立上りずれ", "実績波形要確認(単週急増)"]
    cr = cr.assign(pat=cr["pattern"].where(cr["pattern"].isin(pats), "その他の組合せ"))
    order = ["なし", "上方", "下方", "混在"]
    tab = pd.crosstab(cr["top_direction"], cr["pat"]).reindex(index=order, columns=pats + ["その他の組合せ"], fill_value=0)
    share = tab.div(tab.sum(axis=1).replace(0, np.nan), axis=0)
    fig, ax = plt.subplots(figsize=(9, 3.4))
    im = ax.imshow(share.values, cmap="Oranges", vmin=0, vmax=1)
    ax.set_xticks(range(tab.shape[1])); ax.set_xticklabels(tab.columns, fontsize=7, rotation=20)
    ax.set_yticks(range(tab.shape[0])); ax.set_yticklabels([f"意思入れ方向:{i}" for i in tab.index], fontsize=8)
    for i in range(tab.shape[0]):
        for j in range(tab.shape[1]):
            ax.text(j, i, f"{tab.values[i, j]}\n({share.values[i, j]*100:.0f}%)" if tab.values[i, j] else "0",
                    ha="center", va="center", fontsize=7)
    ax.set_title("意思入れ方向 × CPP誤差パターン（件数と行内構成比）")
    fig.tight_layout(); fig.savefig(FIG_DIR / "03_cross_heatmap.png", dpi=120); plt.close(fig)

    d = rii["d"]
    d = d[d["status"] == "算出"].assign(peak=lambda x: x["pattern"].str.contains("ピークずれ"))
    piv = d.pivot_table(index="bu", columns="dept_cd", values="peak", aggfunc="mean").reindex(BUS)
    cnt = d.pivot_table(index="bu", columns="dept_cd", values="peak", aggfunc="size").reindex(BUS)
    fig, ax = plt.subplots(figsize=(9, 3.4))
    ax.imshow(piv.values, cmap="Reds", vmin=0, vmax=max(np.nanmax(piv.values), 0.01))
    ax.set_xticks(range(piv.shape[1])); ax.set_xticklabels(piv.columns)
    ax.set_yticks(range(piv.shape[0])); ax.set_yticklabels(piv.index)
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            c = cnt.values[i, j]
            if c == c:
                ax.text(j, i, f"{piv.values[i, j]*100:.0f}%\n(n={int(c)})", ha="center", va="center", fontsize=6)
    ax.set_title("ピークずれの発生率（事業 × 部門）。nが小さいセルは偶然変動に注意")
    fig.tight_layout(); fig.savefig(FIG_DIR / "03_attr_peak_shift.png", dpi=120); plt.close(fig)


CROSS_DOC = r"""| 表の指標・列 | 意味・計算方法 | 単位・読み方 |
|---|---|---|
| 対応率・`比` | 表に記載した分子 ÷ 記載の母数。カバレッジ表は②-iの断面テーブルに存在する集約数（@NM@）を母数とし、対応内訳は同じ②-i集約を母数とする。②-ii側の結合状況は算出対象の計画集約数を母数とする。 | 比率。0.92は92%。母数は表ごとに異なる。 |
| `集約比` | パターンに分類された計画集約数 ÷ ②-iiの算出可能な計画集約数。 | 比率。算出可能集約に占める割合。 |
| `数量比` | パターン内の評価期間・共通週の欠品補正後実績数量合計 ÷ 全パターンの同実績数量合計。 | 比率。数量規模の構成比。 |
| `補正後実績数量` | 評価期間内の共通週における、欠品補正後実績数量の合計。 | 数量（単位は元データに依存）。 |
| `予測誤差あり率`・`該当率` | 該当する計画集約数 ÷ その行・属性グループの計画集約数。予測誤差ありは②-iiの異常パターンから「実績波形要確認（単週急増）」を除いたもの。 | 比率。0.62は62%。 |
| `全体比(倍)` | グループの該当率 $\div$ 全体の該当率。 | 倍率。1より大きいと全体より該当率が高い。 |
| `◎ 要確認` | 件数の下限（事業・シーズン20、部門10、事業×部門5）以上、かつ全体比 $\ge 1.5$ 倍を満たすセル。 | モック用の抽出目安であり、統計的有意差を示さない。 |
| 意思入れ候補週の指数乖離 | ②-iの候補あり集約における、候補週の`abs(adjst_val - 1)`平均。 | 指数の平均乖離。補正前数量がないため数量ベースの調整量ではない。 |
| 意思入れ方向 | 計画集約に対応する販売集約のうち、候補週の平均指数乖離が最大の集約の方向。上方週比率 $\ge 80\%$ で上方、$\le 20\%$ で下方、それ以外=混在。 | カテゴリ（境界は仮置き）。指標の詳細は②-iレポート3章。 |
| CPPパターン（総量過大／過小） | $\mathrm{total\ ratio}=\dfrac{\sum_{w\in E}P_w}{\sum_{w\in E}A_w}$。$1.33$ 超を総量過大、$0.75$ 未満を総量過小とする。 | 倍率と分類。上下限はモック用の仮置き。 |
| CPPパターン（ピークずれ） | $\lvert\mathrm{peak\ diff\ wk}\rvert\ge 3$。$\mathrm{peak\ diff\ wk}=w^{A}_{\mathrm{peak}}-w^{P}_{\mathrm{peak}}$（実績ピーク週 − CPPピーク週）。 | 週単位。閾値は仮置き。 |
| CPPパターン（立上りずれ） | $\lvert\mathrm{ramp\ share\ diff}\rvert\ge 0.10$。$\mathrm{ramp\ share\ diff}=$ CPP立上り構成比 $-$ 実績立上り構成比。 | 比率。立上り期間・閾値は仮置き。 |
| 実績波形要確認（単週急増） | $\mathrm{spike\ max}\ge 3$（週数量20以上）。実績週数量を近傍週の中央値で割った最大値（定義は②-iiレポート4章）。 | 倍率。予測誤差とは分けて確認する仮ルール。 |
| `件数` | 対象の計画集約数。クロス表のセルでは、その行・列に該当する計画集約数。 | 集約数。 |
"""


def write_report(ri: dict, rii: dict, res: dict, path):
    cross = res["cross"]
    d = rii["d"]
    n_plan = res["n_plan_target"]
    okc = cross[cross["status"] == "算出"].copy()
    okc["err"] = okc["flagged"] & ~okc["pattern"].str.startswith("実績波形要確認")
    okc["act_check"] = okc["pattern"].str.startswith("実績波形要確認")
    xin = okc[okc["has_i_data"]].copy()
    xin["意思入れ(販売集約側)"] = np.where(xin["intent_any"], "あり", "なし")
    t1 = xin.groupby("意思入れ(販売集約側)").agg(
        計画集約数=("plan_agg_cd", "size"), 予測誤差あり=("err", "sum"),
        実績要確認=("act_check", "sum")).reset_index()
    t1["予測誤差あり率"] = t1["予測誤差あり"] / t1["計画集約数"]
    base_rate = xin["err"].mean()
    t1["全体比(倍)"] = t1["予測誤差あり率"] / base_rate

    order = ["なし", "上方", "下方", "混在"]
    pats = ["異常なし", "総量過小", "総量過大", "ピークずれ", "立上りずれ", "実績波形要確認(単週急増)"]
    xin["pat"] = xin["pattern"].where(xin["pattern"].isin(pats), "その他の組合せ")
    t2 = pd.crosstab(xin["top_direction"], xin["pat"]).reindex(
        index=order, columns=pats + ["その他の組合せ"], fill_value=0).reset_index()
    t2 = t2.rename(columns={"top_direction": "意思入れ方向(最大強度の販売集約)"})
    up = xin[xin["top_direction"] == "上方"]
    nonup = xin[xin["top_direction"] != "上方"]
    under_up = up["pattern"].str.contains("総量過小").mean() if len(up) else np.nan
    under_non = nonup["pattern"].str.contains("総量過小").mean()

    exc = pd.DataFrame([
        ("②-ii 算出対象の計画集約", len(okc)),
        ("　うち②-iの意思入れ判定と結合できた", int(okc["has_i_data"].sum())),
        ("　うち結合できない（対応なし・重複・断面なし・非対象）", int((~okc["has_i_data"]).sum())),
    ], columns=["区分", "計画集約数"])
    exc["比"] = exc["計画集約数"] / len(okc)

    by_bu = lift_table(okc, "bu", "err", 20)
    by_ssn = lift_table(okc, "ssn", "err", 20)
    by_dept = lift_table(okc, "dept_cd", "err", 10)
    okc["bu_dept"] = okc["bu"] + "×" + okc["dept_cd"].astype(str)
    okc["peak"] = okc["pattern"].str.contains("ピークずれ")
    cell = lift_table(okc, "bu_dept", "peak", 5).head(6)
    cell = cell.rename(columns={"該当": "ピークずれ件数", "該当率": "ピークずれ率", "bu_dept": "事業×部門"})

    pat = d[d["status"] == "算出"].groupby("pattern").agg(
        集約数=("plan_agg_cd", "size"), 補正後実績数量=("actual_eval_qty", "sum")).reset_index()
    pat["集約比"] = pat["集約数"] / len(okc)
    pat["数量比"] = pat["補正後実績数量"] / pat["補正後実績数量"].sum()
    pat["補正後実績数量"] = pat["補正後実績数量"].round(0).astype(int).map("{:,}".format)
    pat = pat.sort_values("集約数", ascending=False).rename(columns={"pattern": "パターン"})

    wk = res["intent_wk"]
    m_i = ri["m"]
    iw = wk[wk["in_eval"]]
    candidate_rows = iw[iw["intent_wk"]]
    mean_index_deviation = candidate_rows["index_deviation"].mean()
    intent_impact = pd.DataFrame([
        ("評価対象の販売集約数", len(m_i)),
        ("意思入れ候補あり集約数", int(m_i["has_intent"].sum())),
        ("顕著な意思入れ集約数（仮基準）", int((m_i["case_class"] == "顕著な意思入れ").sum())),
    ], columns=["指標", "値"])
    intent_impact["値"] = intent_impact["値"].astype(str)
    intent_impact.loc[len(intent_impact)] = ["意思入れ候補週の平均|adjst_val - 1|", f"{mean_index_deviation:.3f}" if pd.notna(mean_index_deviation) else "—"]

    cov = res["coverage"].copy()
    cov["②-i対象に対する比"] = cov["②-i対象に対する比"].map(lambda v: "—" if v != v else pct(v))
    cov["販売集約数"] = cov["販売集約数"].astype(str)
    brk = res["breakdown"]

    handoff = pd.DataFrame([
        ("総量過小／過大", "総量補正（レベル調整）の検討。意思入れ方向との関係を確認", "対象件数・数量、意思入れ方向との関連", "総量の基準（計画値か実績か）、金額影響"),
        ("ピークずれ", "ピーク位置の推定改善、事業×部門ごとの季節性確認", "発生率の高い事業×部門セル", "セルのn不足、実データでの再現性"),
        ("立上りずれ", "立ち上がり期の扱い（プレ発注・販売開始日）の確認", "立上り構成比差の分布", "立上り区間の定義"),
        ("実績波形要確認", "実績データ側の確認（納品集中・イベント等）。予測改善の対象とは分ける", "単週急増の該当数", "業務確認の担当・基準"),
        ("意思入れ（顕著）", "意思入れが入りやすい条件の共有、自動化候補の整理", "意思入れ方向×誤差パターンの関連", "意思入れ前後の波形取得可否"),
    ], columns=["パターン", "改善候補（設計提案）", "根拠（本モックで示せる情報）", "未解決（実データで確認）"])

    txt = f"""# ②-iii 異常パターン・影響範囲 モック分析

> **ダミーデータによる分析手順の動作確認**です。数値・関連の強さは実データの傾向ではなく、仕込みの条件を反映します。閾値は仮置きです。
> 再現: `python mock/src/run_all.py`（`mock/` で実行）／ コード: `mock/src/task_iii_cross.py`

設計書: [6章 粒度間の対応付け](../../docs/design/01_anomaly_wave_design.md)・[8章 影響範囲・成果物](../../docs/design/01_anomaly_wave_design.md)

## 1. 結論（ダミー上）

- ②-i（販売集約）と②-ii（計画集約）は、対応表で**一意に対応した範囲だけ**を計画集約単位でクロスした。対応できなかった集約は別に件数を報告した（2章）。
- クロス可能な計画集約は {len(xin)} / {len(okc)}（{pct(len(xin)/len(okc))}）。対応状況が結果の母数を左右するため、実データでは最初に確認する。
- 仕込みの関連（上方の意思入れ候補 → 総量過小）は、上方候補ありで総量過小 {pct(under_up)}、それ以外 {pct(under_non)} として現れた。**関連の有無は仕込みであり、実データの結論ではない**。
- パターン別に、件数・数量・属性の偏り・タスク③への引き継ぎ案まで一通り出せる。金額影響はデータがなく算出していない。

### 表・指標の読み方

{CROSS_DOC.replace('@NM@', str(len(ri['m'])))}

`0.618` のような比率は小数表記（61.8%）です。クロス表は計画集約を1件ずつ数えた件数ベースで、複数販売集約からの値は候補週の平均指数乖離が最大の集約を代表として使います。

## 2. 粒度の対応カバレッジ

{md_table(cov)}

![カバレッジ](figures/03_coverage.png)

②-i対象の販売集約の内訳。

{md_table(brk)}

- 複数の計画集約に対応する販売集約は、機械的に1つへ解消せず、クロス分析から除外して件数を残した（設計書6章）。
- 実データでは、`mapping_method`（直接／SKU経由／フォールバック）別の件数も保持する。

②-ii対象（算出できた）計画集約側の結合状況。

{md_table(exc)}

## 3. 異常パターンの一覧と影響範囲（②-ii、計画集約）

{md_table(pat)}

- 影響は、集約数（対象に対する比）と補正後実績数量（評価期間・共通週）で示す。金額は信頼できるデータ元と定義がないため算出しない。
- パターンは重複を含む組合せ（例: 総量過小＋ピークずれ）をそのまま残している。

## 4. 意思入れ（②-i）の規模

{md_table(intent_impact)}

## 5. ②-i × ②-ii のクロス

意思入れ候補の有無（計画集約に対応する販売集約のいずれかに候補週があるか）と、CPP予測誤差の関係。

{md_table(t1)}

- 比較は件数ベース。件数が小さい行は偶然変動の影響が大きいため、実データでは信頼区間や再現性の確認を加える。

### 意思入れの方向 × 誤差パターン

{md_table(t2)}

![クロス](figures/03_cross_heatmap.png)

- 方向は、対応する販売集約のうち候補週の平均指数乖離が最大のものの方向（上方・下方・混在）。複数の販売集約の方向が異なる場合の扱いは設計上の論点。
- 「意思入れが入った集約は予測が外れていた」という因果は、この集計だけでは言えない（意思入れが原因か、外れを見越した修正か）。

## 6. 共通項の確認（属性別の偏り）

全体の予測誤差あり率に対する倍率。「◎ 要確認」は件数・倍率の目安（件数≥下限、全体比 $\ge 1.5$ 倍、**仮置き**）を満たすもの。

{md_table(by_bu)}

{md_table(by_ssn)}

{md_table(by_dept)}

### ピークずれが多い事業×部門セル（上位）

{md_table(cell)}

![事業×部門](figures/03_attr_peak_shift.png)

- セルの件数が小さい場合、偏りは偶然でも出る。実データでは多重比較を意識し、業務確認で裏付ける。

## 7. タスク③への引き継ぎ（設計提案の例）

{md_table(handoff)}

- 施策の効果は本タスクでは断定しない。上記は、パターンごとの検討の入口として示した例。

## 8. 実データへの示唆・限界

- 対応表の実体・重複率・フォールバック率が、クロス分析の母数を決める。最初に確認する。
- クロス結果の「関連」は因果ではない。業務確認と合わせて解釈する。
- 影響範囲は、数量・集約数を基本にし、金額は信頼できるデータ元が確定してから算出する。
"""
    path.write_text(txt, encoding="utf-8")
