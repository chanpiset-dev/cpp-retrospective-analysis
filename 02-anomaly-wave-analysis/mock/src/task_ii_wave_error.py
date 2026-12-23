"""②-ii CPP波形の予測誤差（計画集約 × 週）のモック分析。

入力: data/plan_agg_master.csv, data/plan_agg_weekly.csv（CPP波形・実績・欠品補正のダミー）
出力: data/wave_error_agg.csv, reports/figures/02_*.png
"""
import numpy as np
import pandas as pd

from common import (
    ACTUAL_CUTOFF, DATA_DIR, EVAL_WINDOW, FIG_DIR, MIN_COMMON_WEEKS, MIN_QTY_FOR_RATE,
    PEAK_DIFF_WEEKS, PHASE_RAMP_SHARE, RAMP_SHARE_DIFF, SPIKE_MIN_QTY, SPIKE_RATIO,
    TOTAL_RATIO_BAND, md_table, pct, plt, select_targets,
)


def load():
    master = pd.read_csv(DATA_DIR / "plan_agg_master.csv", parse_dates=["sale_start", "sale_end"])
    wk = pd.read_csv(DATA_DIR / "plan_agg_weekly.csv", parse_dates=["wk_start_dt"])
    return master, wk


def spike_score(x: np.ndarray, valid: np.ndarray, half: int = 3):
    """各週の値 ÷ 近傍週(±half、自身を除く、正の値のみ)の中央値。近傍が無ければNaN。"""
    out = np.full(len(x), np.nan)
    for i in range(len(x)):
        if not valid[i]:
            continue
        lo, hi = max(0, i - half), min(len(x), i + half + 1)
        nb = [x[j] for j in range(lo, hi) if j != i and valid[j] and x[j] > 0]
        if len(nb) >= 3 and np.median(nb) > 0:
            out[i] = x[i] / np.median(nb)
    return out


def agg_metrics(g: pd.DataFrame, ssn: str, s_start, s_end, use_corr: bool = True) -> dict:
    g = g.sort_values("wk_start_dt")
    corr = g["stockout_corr_qty"].fillna(0) if use_corr else 0
    act = (g["actual_raw_qty"] + corr).to_numpy(float)
    cpp = g["cpp_qty"].to_numpy(float)
    wkd = g["wk_start_dt"].to_numpy()
    lo, hi = EVAL_WINDOW[ssn]
    ev = (g["wk_start_dt"] >= lo).to_numpy() & (g["wk_start_dt"] <= hi).to_numpy()
    common = ~np.isnan(cpp) & ~np.isnan(act)
    ec = ev & common
    res = dict(common_weeks=int(common.sum()), eval_common_weeks=int(ec.sum()))
    if ec.sum() < MIN_COMMON_WEEKS:
        return {**res, "status": "対象週不足"}
    cs, as_ = cpp[ec].sum(), act[ec].sum()
    if cs <= 0 or as_ <= 0:
        return {**res, "status": "総量0"}
    # 案1: 評価期間のみで正規化 / 案2: 予測・実績が揃う全週で正規化し、評価期間でスコア
    p1, a1 = cpp[ec] / cs, act[ec] / as_
    P, A = cpp[common] / cpp[common].sum(), act[common] / act[common].sum()
    in_ev = ev[common]
    res.update(
        status="算出",
        shape1=0.5 * np.abs(p1 - a1).sum(),
        shape2=0.5 * np.abs(P[in_ev] - A[in_ev]).sum(),
        total_ratio=cs / as_, total_diff=cs - as_, actual_eval_qty=as_,
        peak_diff_wk=int((wkd[ec][np.argmax(act[ec])] - wkd[ec][np.argmax(cpp[ec])]) / np.timedelta64(7, "D")),
    )
    # 立上り: 販売期間の先頭25%週の構成比差（評価期間内・共通週）
    in_sale = ((g["wk_start_dt"] >= s_start) & (g["wk_start_dt"] <= s_end)).to_numpy()
    sale_idx = np.where(in_sale)[0]
    ramp_idx = set(sale_idx[: max(int(len(sale_idx) * PHASE_RAMP_SHARE), 1)])
    ramp = np.array([i in ramp_idx for i in range(len(g))])[ec]
    res["ramp_share_diff"] = cpp[ec][ramp].sum() / cs - act[ec][ramp].sum() / as_
    sc = spike_score(act, ec)
    big = np.where(ec & (act >= SPIKE_MIN_QTY), sc, np.nan)
    res["spike_max"] = np.nanmax(big) if np.isfinite(big).any() else np.nan
    return res


def run():
    master, wk = load()
    targets, waterfall = select_targets(master)
    key = targets.set_index("plan_agg_cd")
    rows = []
    for cd, g in wk[wk["plan_agg_cd"].isin(key.index)].groupby("plan_agg_cd"):
        k = key.loc[cd]
        r = dict(plan_agg_cd=cd, bu=k["bu"], ssn=k["ssn"], dept_cd=k["dept_cd"])
        m = agg_metrics(g, k["ssn"], k["sale_start"], k["sale_end"], True)
        raw = agg_metrics(g, k["ssn"], k["sale_start"], k["sale_end"], False)
        r.update(m)
        r["total_ratio_nocorr"] = raw.get("total_ratio", np.nan)
        r["spike_max_nocorr"] = raw.get("spike_max", np.nan)
        sd = g[(g["wk_start_dt"] <= ACTUAL_CUTOFF)]
        r["has_stockout"] = bool((sd["stockout_days"] > 0).any())
        r["uncorrected_stockout"] = bool(((sd["stockout_days"] > 0) & sd["stockout_corr_qty"].isna()).any())
        r["missing_actual_weeks"] = int(g.loc[(g["wk_start_dt"] <= ACTUAL_CUTOFF), "actual_raw_qty"].isna().sum())
        rows.append(r)
    d = pd.DataFrame(rows)
    ok = d["status"] == "算出"
    th = {s: d.loc[ok, s].quantile(0.90) for s in ("shape1", "shape2")}
    lo_b, hi_b = TOTAL_RATIO_BAND
    for s in ("1", "2"):
        d[f"f_shape{s}"] = ok & (d[f"shape{s}"] >= th[f"shape{s}"])
    d["f_over"] = ok & (d["total_ratio"] > hi_b)
    d["f_under"] = ok & (d["total_ratio"] < lo_b)
    d["f_peak"] = ok & (d["peak_diff_wk"].abs() >= PEAK_DIFF_WEEKS)
    d["f_ramp"] = ok & (d["ramp_share_diff"].abs() >= RAMP_SHARE_DIFF)
    d["f_spike"] = ok & (d["spike_max"] >= SPIKE_RATIO)
    d["f_shape"] = d["f_shape2"]

    def pattern(r):
        if r["status"] != "算出":
            return "算出対象外(" + r["status"] + ")"
        if r["f_spike"]:
            return "実績波形要確認(単週急増)"
        parts = []
        if r["f_over"]:
            parts.append("総量過大")
        if r["f_under"]:
            parts.append("総量過小")
        if r["f_peak"]:
            parts.append("ピークずれ")
        elif r["f_ramp"]:
            parts.append("立上りずれ")
        elif r["f_shape"]:
            parts.append("形状差(その他)")
        return "＋".join(parts) if parts else "異常なし"

    d["pattern"] = d.apply(pattern, axis=1)
    d["flagged"] = ~d["pattern"].isin(["異常なし"]) & ~d["pattern"].str.startswith("算出対象外")
    d.to_csv(DATA_DIR / "wave_error_agg.csv", index=False)

    truth = pd.read_csv(DATA_DIR / "dummy_truth_labels.csv")
    tr = truth[truth["level"] == "plan"][["agg_cd", "truth_type", "stockout_type"]].rename(
        columns={"agg_cd": "plan_agg_cd"})
    dt = d.merge(tr, on="plan_agg_cd")
    figs(dt, th)
    return dict(master=master, targets=targets, waterfall=waterfall, d=dt, th=th)


def figs(dt: pd.DataFrame, th: dict):
    FIG_DIR.mkdir(exist_ok=True, parents=True)
    ok = dt[dt["status"] == "算出"]
    fig, ax = plt.subplots(1, 3, figsize=(14, 3.8))
    for s, c, lab in (("shape1", "#4C78A8", "案1 評価期間のみ正規化"), ("shape2", "#F58518", "案2 全共通週で正規化")):
        ax[0].hist(ok[s], bins=30, alpha=0.6, color=c, label=lab)
    ax[0].set_title("波形構成比差の分布"); ax[0].legend(fontsize=7)
    ax[1].scatter(ok["shape1"], ok["shape2"], s=10)
    ax[1].set_xlabel("案1"); ax[1].set_ylabel("案2"); ax[1].set_title("案1と案2の比較")
    colors = {"none": "#BBB", "peak_shift": "#E45756", "total_over": "#4C78A8", "total_under": "#72B7B2",
              "spike": "#F58518", "double_peak": "#B279A2", "ramp_miss": "#54A24B", "noise_high": "#9D755D"}
    for t, g in ok.groupby("truth_type"):
        ax[2].scatter(g["total_ratio"], g["shape2"], s=12, color=colors.get(t, "k"), label=t)
    ax[2].set_xscale("log"); ax[2].set_xlabel("総量比（予測/実績）"); ax[2].set_ylabel("構成比差（案2）")
    ax[2].axvline(TOTAL_RATIO_BAND[0], color="k", ls=":"); ax[2].axvline(TOTAL_RATIO_BAND[1], color="k", ls=":")
    ax[2].axhline(th["shape2"], color="k", ls="--", lw=0.8)
    ax[2].legend(fontsize=6, ncol=2); ax[2].set_title("総量×形状（色=仕込み種別）")
    fig.tight_layout(); fig.savefig(FIG_DIR / "02_error_distributions.png", dpi=120); plt.close(fig)

    wk = pd.read_csv(DATA_DIR / "plan_agg_weekly.csv", parse_dates=["wk_start_dt"])
    types = ["peak_shift", "double_peak", "ramp_miss", "total_over", "total_under", "spike", "noise_high", "none"]
    fig, axes = plt.subplots(2, 4, figsize=(16, 6.4))
    for a, t in zip(axes.ravel(), types):
        c = ok[ok["truth_type"] == t].sort_values("shape2", ascending=False)
        if t in ("total_over", "total_under"):
            c = ok[ok["truth_type"] == t].assign(k=lambda x: np.abs(np.log(x["total_ratio"]))).sort_values("k", ascending=False)
        if t == "none":
            c = ok[ok["truth_type"] == t].sort_values("shape2")
        if c.empty:
            a.axis("off"); continue
        cd = c.iloc[0]["plan_agg_cd"]
        g = wk[wk["plan_agg_cd"] == cd].sort_values("wk_start_dt")
        act = g["actual_raw_qty"] + g["stockout_corr_qty"].fillna(0)
        a.plot(g["wk_start_dt"], g["cpp_qty"], label="CPP", color="#4C78A8")
        a.plot(g["wk_start_dt"], act, label="補正後実績", color="#E45756")
        lo, hi = EVAL_WINDOW[c.iloc[0]["ssn"]]
        a.axvspan(lo, hi, color="#EEE", zorder=0)
        a.set_title(f"{t}\n{cd} / {c.iloc[0]['pattern']}", fontsize=8)
        a.tick_params(axis="x", labelrotation=45, labelsize=7); a.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(FIG_DIR / "02_error_examples.png", dpi=110); plt.close(fig)


METRIC_DOC = r"""**指標の計算式**

記号: `P_w` は週次CPP予測数量、`A_w` は欠品補正後実績数量、`C` は予測・実績の両方がある共通週の集合、`E` はそのうち評価期間内の週の集合です。

- `shape1`（波形構成比差・案1）。両波形を評価期間 `E` 内で個別に合計1へ正規化する。

$$\mathrm{shape1}=\frac{1}{2}\sum_{w\in E}\left\lvert\frac{P_w}{\sum_{u\in E}P_u}-\frac{A_w}{\sum_{u\in E}A_u}\right\rvert$$

- `shape2`（波形構成比差・案2）。両波形を全共通週 `C` で個別に合計1へ正規化し、評価期間 `E` の週だけを採点する。

$$\mathrm{shape2}=\frac{1}{2}\sum_{w\in E}\left\lvert\frac{P_w}{\sum_{u\in C}P_u}-\frac{A_w}{\sum_{u\in C}A_u}\right\rvert$$

- `total_ratio`（総量比）

$$\mathrm{total\ ratio}=\frac{\sum_{w\in E}P_w}{\sum_{w\in E}A_w}$$

- `peak_diff_wk`（ピーク週差）。`w_peak_actual` と `w_peak_cpp` は、評価期間内で実績・CPPがそれぞれ最大となる週です。

$$\mathrm{peak\ diff\ wk}=w^{A}_{\mathrm{peak}}-w^{P}_{\mathrm{peak}}$$

- `ramp_share_diff`（立上り構成比差）。`R` は販売期間の先頭25%の週（仮置き）です。

$$\mathrm{ramp\ share\ diff}=\frac{\sum_{w\in R}P_w}{\sum_{w\in E}P_w}-\frac{\sum_{w\in R}A_w}{\sum_{w\in E}A_w}$$

- `spike_max`（単週急増比）。`N_w` は週 `w` の前後3週（当該週を除く）のうち実績数量が正の週です。近傍に3週以上あり、当該週の実績数量が20以上の場合のみ対象とします（仮置き）。

$$\mathrm{spike\ max}=\max_{w\in E}\frac{A_w}{\operatorname{median}_{u\in N_w}A_u}$$

**指標の読み方**

| 指標 | 意味 | 単位・読み方 |
|---|---|---|
| `shape1` | 評価期間内の数量配分（波形形状）の差 | 0〜1の無単位。大きいほど差が大きい |
| `shape2` | 同上。評価期間外も含めて正規化 | 0〜1の無単位。評価期間外の配分も正規化に含むため、案1と尺度が異なる |
| `total_ratio` | 評価期間の予測合計が実績合計の何倍か | 倍率。1は同量、1.2はCPPが実績の1.2倍。1より大きいと予測過大 |
| `peak_diff_wk` | 実績ピークとCPPピークの時期のずれ | 週。正なら実績ピークの方が後 |
| `ramp_share_diff` | 立上り期間の数量配分の差 | 比率。正ならCPPの立上り配分が実績より大きい |
| `spike_max` | 近傍に比べて突出した週の大きさ | 倍率。3以上を急増候補とする（仮置き） |

"""


def write_report(r: dict, path):
    d = r["d"]
    ok = d[d["status"] == "算出"]
    n = len(d)
    status = d.groupby("status").size().rename("集約数").reset_index()
    pat = (d.groupby("pattern").agg(集約数=("plan_agg_cd", "size"), 実績数量=("actual_eval_qty", "sum"))
           .reset_index().sort_values("集約数", ascending=False))
    pat["集約比"] = pat["集約数"] / n
    pat["実績数量比"] = pat["実績数量"] / ok["actual_eval_qty"].sum()
    pat["実績数量"] = pat["実績数量"].round(0).astype(int).map("{:,}".format)
    pat = pat.rename(columns={"pattern": "パターン"})
    status = status.rename(columns={"status": "状態"})
    flagged = int(d["flagged"].sum())

    dist = ok[["shape1", "shape2", "total_ratio", "peak_diff_wk", "ramp_share_diff", "spike_max"]].describe(
        percentiles=[.1, .5, .9]).T.reset_index().rename(columns={"index": "指標"})
    dist = dist[["指標", "mean", "10%", "50%", "90%", "max"]]

    exp = {"peak_shift": ["f_peak", "f_shape"], "double_peak": ["f_shape", "f_peak"],
           "ramp_miss": ["f_ramp", "f_shape"], "total_over": ["f_over"], "total_under": ["f_under"],
           "spike": ["f_spike"]}
    vrows = []
    for t, g in d[d["status"] == "算出"].groupby("truth_type"):
        any_flag = g["flagged"].sum()
        row = dict(仕込み種別=t, 件数=len(g), 何らか検出=int(any_flag), 何らか検出率=any_flag / len(g))
        if t in exp:
            hit = g[exp[t]].any(axis=1).sum()
            row.update(期待指標で検出=int(hit), 期待指標検出率=hit / len(g))
            row["期待指標"] = "・".join(c.replace("f_", "") for c in exp[t])
        else:
            row.update(期待指標で検出=0, 期待指標検出率=np.nan, 期待指標="（誤検出率として見る）" if t == "none" else "（検出困難な例）")
        vrows.append(row)
    val = pd.DataFrame(vrows)[["仕込み種別", "件数", "期待指標", "期待指標で検出", "期待指標検出率", "何らか検出", "何らか検出率"]]
    val["期待指標で検出"] = val["期待指標で検出"].where(val["期待指標"].str.startswith("（") == False, "—")

    # 正規化案の比較
    both = ok.copy()
    s_rank = both[["shape1", "shape2"]].corr(method="spearman").iloc[0, 1]
    f1, f2 = both["f_shape1"], both["f_shape2"]
    cmp_ = pd.DataFrame([
        dict(項目="波形構成比差の順位相関(Spearman)", 値=f"{s_rank:.3f}"),
        dict(項目="案1でP90以上", 値=str(int(f1.sum()))),
        dict(項目="案2でP90以上", 値=str(int(f2.sum()))),
        dict(項目="両案とも該当", 値=str(int((f1 & f2).sum()))),
        dict(項目="案1のみ／案2のみ", 値=f"{int((f1 & ~f2).sum())}／{int((~f1 & f2).sum())}"),
    ])
    shape_by = (ok.assign(f1=f1, f2=f2).groupby("truth_type")[["f1", "f2"]].sum().astype(int)
                .rename(columns={"f1": "案1で該当", "f2": "案2で該当"}).reset_index()
                .rename(columns={"truth_type": "仕込み種別"}))

    # 欠品補正の影響
    lo_b, hi_b = TOTAL_RATIO_BAND
    ok2 = ok.copy()
    ok2["over_nocorr"] = ok2["total_ratio_nocorr"] > hi_b
    ok2["stock_class"] = np.select([~ok2["has_stockout"], ok2["uncorrected_stockout"]],
                                   ["欠品なし", "欠品あり・補正なし"], default="欠品あり・補正あり")
    so = ok2.groupby("stock_class").agg(
        集約数=("plan_agg_cd", "size"), 総量比中央値_補正後=("total_ratio", "median"),
        総量比中央値_補正前=("total_ratio_nocorr", "median"),
        総量過大判定_補正後=("f_over", "sum"), 総量過大判定_補正前=("over_nocorr", "sum")).reset_index()
    so["総量過大判定_補正後"] = so["総量過大判定_補正後"].astype(int)
    so["総量過大判定_補正前"] = so["総量過大判定_補正前"].astype(int)
    n_over_changed = int(so["総量過大判定_補正前"].sum() - so["総量過大判定_補正後"].sum())
    sp_nocorr = int((ok2["spike_max_nocorr"] >= SPIKE_RATIO).sum())
    sp_corr = int(ok2["f_spike"].sum())

    by = d.groupby(["bu", "ssn"]).agg(対象=("plan_agg_cd", "size"), 検出=("flagged", "sum")).reset_index()
    by["検出率"] = by["検出"] / by["対象"]
    miss_wk = int((d["missing_actual_weeks"] > 0).sum())

    txt = f"""# ②-ii CPP波形の予測誤差 モック分析（計画集約 × 週）

> **ダミーデータによる分析手順の動作確認**です。数値は実データの傾向ではありません。閾値は仮置きで、設計書5章のとおり実データの分布確認後に決めます。
> 再現: `python mock/src/run_all.py`（`mock/` で実行）／ 入力: `mock/data/*.csv`／ コード: `mock/src/task_ii_wave_error.py`

設計書: [5章 ②-ii](../../docs/design/01_anomaly_wave_design.md)

## 1. 結論（ダミー上）

- CPP波形と補正後実績の比較（正規化 → 指標 → 分類）は一通り動いた。対象 {n} 集約のうち、算出できたのは {len(ok)}、異常パターンに分類されたのは {flagged}（{pct(flagged/n)}）。
- 総量・形状・ピーク・立上り・単週急増の各指標は、**見ている異常が違う**。単一指標では全パターンを拾えない（7章）。
- 正規化の案1・案2で、該当集約が一部入れ替わる（8章）。実データで採用案を決める前に、両案の差を代表例で確認する。
- 欠品補正を外すと、総量過大の判定が補正ありより {n_over_changed} 件増える（9章）。

## 2. 対象集約の絞り込み（除外理由と件数）

{md_table(r["waterfall"])}

## 3. 算出の可否

{md_table(status)}

- 総量0・対象週不足は、構成比を計算せず別区分として残した。欠損週は0として扱わない。
- 実績欠損のある集約: {miss_wk}（共通週だけで比較）。

## 4. 指標の分布

{md_table(dist)}

{METRIC_DOC}
`mean` は算術平均、`10%`・`50%`・`90%` は各パーセンタイル、`max` は最大値です。これらの分布表は算出可能な166集約を対象とします。構成比差の閾値は各指標のP90を仮採用し、総量比・ピーク差・立上り差・急増比の判定閾値もモック用の仮置きです。

![分布](figures/02_error_distributions.png)

- 構成比差の仮基準: 案2のP90 = {r["th"]["shape2"]:.3f}（案1のP90 = {r["th"]["shape1"]:.3f}）。**分布から機械的に決めた仮置き**で、実データでは代表波形のレビュー後に決める。
- 総量比の帯域 {TOTAL_RATIO_BAND}、ピーク差 {PEAK_DIFF_WEEKS}週以上、立上り構成比差 {RAMP_SHARE_DIFF:.0%}以上、単週急増 近傍中央値の{SPIKE_RATIO:.0f}倍以上（数量{SPIKE_MIN_QTY:.0f}以上）はいずれも仮置き。

## 5. 異常パターンの分類

{md_table(pat)}

- 単週急増は「予測誤差」ではなく「実績波形要確認」に分け、自動除外はしない。
- 数量は評価期間・共通週の補正後実績（件数だけでなく数量規模も併記）。

## 6. 代表波形

灰色帯は評価期間。仕込み種別ごとに、構成比差が大きい例（総量は総量比のずれが大きい例、`none` は構成比差が小さい例）。

![代表波形](figures/02_error_examples.png)

## 7. 指標の動作確認（仕込みとの照合）

{md_table(val)}

- 仕込み種別 `none` の「何らか検出」は**誤検出率**に相当する（P90基準の指標を含むため、一定割合は必ず出る）。
- `noise_high`（ランダム変動が大きいだけの集約）は、検出できても予測誤差とは限らない例。
- 期待指標検出率が低い種別は、現行の指標・閾値では取りこぼす。実データでの追加指標・閾値調整の論点になる。

## 8. 正規化の案1と案2の比較

{md_table(cmp_)}

仕込み種別ごとの構成比差の該当数（各案のP90基準）。

{md_table(shape_by)}

- 案1: 評価期間のみで正規化。案2: 予測・実績が揃う全週で正規化して評価期間でスコア。
- 案2は評価期間外の配分差を持ち込むため、スコアの尺度が案1と異なる（絶対値は比較しない）。

## 9. 欠品補正の影響

{md_table(so, "{:.2f}")}

- 補正なしの総量過大判定は、欠品による実績の目減りを予測過大と誤判定しうる。
- 単週急増の該当数: 補正後 {sp_corr} / 補正なし {sp_nocorr}。
- 欠品ありで補正量が取れない集約（補正なし）は別区分で報告し、判定に使う場合は感度分析を行う。

## 10. 事業・シーズン別

{md_table(by)}

## 11. 実データへの示唆・限界

- 最初に確認するのは、CPP波形の出力テーブル・粒度、補正済み実績の定義、評価断面の週境界。
- 閾値は分布と代表波形のレビューで決める。ダミーの仮置き値は転用しない。
- 指標の検出力・誤検出率は、ダミーの仕込み条件に依存する。
"""
    path.write_text(txt, encoding="utf-8")
