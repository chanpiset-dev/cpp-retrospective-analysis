"""②-i 意思入れケース（販売集約 × 週）のモック分析。

週次データはタスク①の sls_sum_weekly_sales_plan_snapshot を模す。
補正前数量は存在しない前提で、adjst_val と補正後 sls_qty のみを分析する。
"""
import numpy as np
import pandas as pd

from common import (
    AUTO_HIGH, AUTO_LOW, AUTO_RUN_WEEKS, BUS, DATA_DIR, FIG_DIR,
    SNAPSHOT_WK, TASK_I_EVAL_WINDOW, md_table, pct, plt,
)

INDEX_BINS = [-np.inf, 0.5, 0.7, 0.9, 1.1, 1.3, 1.5, np.inf]
INDEX_LABELS = ["<0.5", "[0.5, 0.7)", "[0.7, 0.9)", "[0.9, 1.1)", "[1.1, 1.3)", "[1.3, 1.5)", "≥1.5"]
REASON_ORDER = [
    "通常範囲", "同値3週以上連続", "限定・売変", "意思入れ候補", "指数欠損",
]


def load():
    master = pd.read_csv(
        DATA_DIR / "sales_agg_master.csv",
        parse_dates=["sale_start", "sale_end"],
    )
    snap = pd.read_csv(
        DATA_DIR / "plan_snapshot_weekly.csv",
        parse_dates=["snapshot_wk", "wk_start_dt"],
    )
    return master, snap


def select_task_i_targets(master: pd.DataFrame):
    """既存の中間データで判定可能な条件だけ適用する。"""
    df = master.copy()
    keep = pd.Series(True, index=df.index)
    rows = [("開始時点の集約数", len(df))]
    steps = [
        ("対象6事業以外", ~df["bu"].isin(BUS)),
        ("80番台部門", df["dept_cd"].astype(str).str.startswith("8")),
        ("評価断面で集約波形なし", ~df["has_cpp_wave"]),
        ("評価断面レコードなし", ~df["in_snapshot"]),
    ]
    for label, mask in steps:
        excluded = keep & mask
        rows.append((f"除外: {label}", -int(excluded.sum())))
        keep &= ~mask
    rows.append(("対象集約数", int(keep.sum())))
    return df[keep].copy(), pd.DataFrame(rows, columns=["ステップ", "件数"])


def judge_weeks(snap: pd.DataFrame) -> pd.DataFrame:
    """全指数値を保持し、週ごとに判定区分を付与する。"""
    keys = ["bu", "sls_sum_cd", "snapshot_wk"]
    week_key = keys + ["wk_start_dt"]
    if snap.duplicated(week_key).any():
        raise ValueError(f"週次スナップショットに重複キーがあります: {week_key}")

    d = snap.sort_values(week_key).copy()
    grouped = d.groupby(keys, sort=False, dropna=False)
    previous_value = grouped["adjst_val"].shift()
    previous_week = grouped["wk_start_dt"].shift()
    consecutive = (d["wk_start_dt"] - previous_week).dt.days.eq(7)
    same_value = d["adjst_val"].eq(previous_value)
    new_run = ~(same_value & consecutive)
    run_id = new_run.groupby([d[k] for k in keys], sort=False).cumsum()
    d["run_len"] = d.groupby(keys + [run_id], dropna=False)["adjst_val"].transform("size")

    eval_start = d["ssn"].map(lambda season: TASK_I_EVAL_WINDOW[season][0])
    eval_end = d["ssn"].map(lambda season: TASK_I_EVAL_WINDOW[season][1])
    d["in_eval"] = d["wk_start_dt"].between(eval_start, eval_end, inclusive="both")
    d["excl_prom_mkdn"] = d["prom_perd"].gt(0).fillna(False) | d["mkdn_rtio"].gt(0).fillna(False)
    d["auto_range"] = d["adjst_val"].gt(AUTO_LOW) & d["adjst_val"].lt(AUTO_HIGH)
    d["auto_run"] = d["run_len"].ge(AUTO_RUN_WEEKS) & d["adjst_val"].notna()
    d["index_bin"] = pd.cut(
        d["adjst_val"],
        bins=INDEX_BINS,
        labels=INDEX_LABELS,
        right=False,
        ordered=True,
    ).astype("object").fillna("欠損")
    d["reason"] = np.select(
        [
            ~d["in_eval"],
            d["adjst_val"].isna(),
            d["excl_prom_mkdn"],
            d["auto_range"],
            d["auto_run"],
        ],
        [
            "評価期間外",
            "指数欠損",
            "限定・売変",
            "通常範囲",
            "同値3週以上連続",
        ],
        default="意思入れ候補",
    )
    d["intent_wk"] = d["in_eval"] & d["reason"].eq("意思入れ候補")
    d["index_deviation"] = (d["adjst_val"] - 1).abs()
    d["index_direction"] = np.select(
        [d["adjst_val"].gt(1), d["adjst_val"].lt(1)],
        ["上方", "下方"],
        default="中立",
    )
    return d


def aggregate_weekly(d: pd.DataFrame) -> pd.DataFrame:
    """週×指数区分の集約数・割合。分母はその週に行がある対象集約数。"""
    eval_rows = d[d["in_eval"]].copy()
    if eval_rows.empty:
        return pd.DataFrame(columns=[
            "wk_start_dt", "index_bin", "aggregate_count", "weekly_denominator", "share",
        ])
    counts = (
        eval_rows.groupby(["wk_start_dt", "index_bin"], observed=False)["sls_sum_cd"]
        .nunique()
        .rename("aggregate_count")
        .reset_index()
    )
    denominator = (
        eval_rows.groupby("wk_start_dt")["sls_sum_cd"]
        .nunique()
        .rename("weekly_denominator")
        .reset_index()
    )
    out = counts.merge(denominator, on="wk_start_dt", how="left")
    out["share"] = out["aggregate_count"] / out["weekly_denominator"]
    return out


def _peak_features(g: pd.DataFrame) -> dict:
    """補正後数量のピーク週と、その前後2週の指数候補を記述する。"""
    valid = g[g["sls_qty"].notna()]
    if valid.empty:
        return dict(
            adjusted_plan_peak_week=pd.NaT,
            adjusted_plan_peak_qty=np.nan,
            peak_index=np.nan,
            candidate_near_peak=False,
            peak_candidate_count=0,
            peak_week_count=0,
        )
    peak_qty = valid["sls_qty"].max()
    peak_rows = valid[valid["sls_qty"].eq(peak_qty)]
    peak_dates = peak_rows["wk_start_dt"]
    nearby = g["wk_start_dt"].map(
        lambda week: any(abs((week - peak).days) <= 14 for peak in peak_dates)
    )
    candidates_near = g["intent_wk"] & nearby
    return dict(
        adjusted_plan_peak_week=peak_dates.min(),
        adjusted_plan_peak_qty=peak_qty,
        peak_index=peak_rows["adjst_val"].mean(),
        candidate_near_peak=bool(candidates_near.any()),
        peak_candidate_count=int(candidates_near.sum()),
        peak_week_count=int(len(peak_rows)),
    )


def agg_metrics(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    evaluated = d[d["in_eval"]]
    for (bu, season, sid), g in evaluated.groupby(["bu", "ssn", "sls_sum_cd"]):
        candidates = g[g["intent_wk"]]
        n_weeks = int(len(g))
        deviations = candidates["index_deviation"]
        up_share = candidates["index_direction"].eq("上方").mean() if len(candidates) else np.nan
        peak = _peak_features(g)
        rows.append(dict(
            sls_sum_cd=sid,
            bu=bu,
            ssn=season,
            dept_cd=g["dept_cd"].iat[0],
            target_weeks=n_weeks,
            intent_weeks=int(len(candidates)),
            intent_rate=len(candidates) / n_weeks if n_weeks else np.nan,
            intensity=deviations.mean() if len(deviations) else 0.0,
            net_rate=(candidates["adjst_val"] - 1).mean() if len(candidates) else 0.0,
            max_wk_rate=deviations.max() if len(deviations) else np.nan,
            up_share=up_share,
            **peak,
        ))
    m = pd.DataFrame(rows)
    m["has_intent"] = m["intent_weeks"] > 0
    m["direction"] = np.select(
        [~m["has_intent"], m["up_share"] >= 0.8, m["up_share"] <= 0.2],
        ["なし", "上方", "下方"],
        default="混在",
    )
    return m


def run():
    master, snap = load()
    targets, waterfall = select_task_i_targets(master)
    eligible_ids = set(targets["sls_sum_cd"])
    snapshot = snap[
        snap["sls_sum_cd"].isin(eligible_ids)
        & snap["snapshot_wk"].eq(SNAPSHOT_WK)
    ].copy()
    wk = judge_weeks(snapshot)
    m = agg_metrics(wk)
    wk.to_csv(DATA_DIR / "intent_week.csv", index=False)
    m.to_csv(DATA_DIR / "intent_agg.csv", index=False)
    heatmap = aggregate_weekly(wk)
    heatmap.to_csv(DATA_DIR / "intent_heatmap.csv", index=False)

    has = m[m["has_intent"]]
    sens = []
    for q in (0.75, 0.90, 0.95):
        threshold = has["intensity"].quantile(q) if len(has) else np.nan
        notable = m["intensity"].ge(threshold) if pd.notna(threshold) else pd.Series(False, index=m.index)
        sens.append(dict(
            強度の基準=f"P{int(q * 100)}",
            閾値=threshold,
            顕著件数=int(notable.sum()),
            対象比=notable.mean() if len(m) else np.nan,
        ))
    threshold = has["intensity"].quantile(0.90) if len(has) else np.nan
    m["case_class"] = np.select(
        [~m["has_intent"], m["intensity"].ge(threshold) if pd.notna(threshold) else False],
        ["意思入れなし", "顕著な意思入れ"],
        default="軽微な意思入れ",
    )
    m.to_csv(DATA_DIR / "intent_agg.csv", index=False)

    truth = pd.read_csv(DATA_DIR / "dummy_truth_labels.csv")
    truth = truth[truth["level"].eq("sales")][["agg_cd", "truth_type"]].rename(
        columns={"agg_cd": "sls_sum_cd"}
    )
    mt = m.merge(truth, on="sls_sum_cd", how="left")
    conf = pd.crosstab(
        mt["truth_type"],
        mt["has_intent"].map({True: "判定:意思入れ候補あり", False: "判定:候補なし"}),
    ).reset_index().rename(columns={"truth_type": "仕込み種別"})
    conf = conf.reindex(
        columns=["仕込み種別", "判定:意思入れ候補あり", "判定:候補なし"],
        fill_value=0,
    )

    figs(wk, m, mt, threshold)
    return dict(
        master=master,
        targets=targets,
        waterfall=waterfall,
        n_target=len(targets),
        n_in_snap=len(m),
        wk=wk,
        m=m,
        heatmap=heatmap,
        sens=pd.DataFrame(sens),
        th=threshold,
        conf=conf,
        mt=mt,
    )


def figs(wk, m, mt, threshold):
    FIG_DIR.mkdir(exist_ok=True, parents=True)
    eval_rows = wk[wk["in_eval"]].copy()
    heatmap = aggregate_weekly(eval_rows)
    weeks = sorted(eval_rows["wk_start_dt"].unique())

    bins = pd.Categorical(eval_rows["index_bin"], categories=INDEX_LABELS + ["欠損"], ordered=True)
    eval_rows["index_bin"] = bins
    weekly_den = eval_rows.groupby("wk_start_dt")["sls_sum_cd"].nunique()
    pivot_count = eval_rows.pivot_table(
        index="index_bin", columns="wk_start_dt", values="sls_sum_cd",
        aggfunc="nunique", observed=False, fill_value=0,
    ).reindex(INDEX_LABELS + ["欠損"], fill_value=0)
    pivot_count = pivot_count.reindex(columns=weeks, fill_value=0)
    pivot_share = pivot_count.divide(weekly_den.reindex(weeks), axis=1).fillna(0)
    fig, ax = plt.subplots(figsize=(15, 5))
    image = ax.imshow(pivot_share.values, aspect="auto", cmap="YlOrRd", vmin=0)
    ax.set_yticks(range(len(pivot_share.index)))
    ax.set_yticklabels(pivot_share.index)
    ax.set_xticks(range(len(weeks)))
    ax.set_xticklabels([pd.Timestamp(w).strftime("%m/%d") for w in weeks], rotation=60, ha="right", fontsize=7)
    for row in range(pivot_count.shape[0]):
        for col in range(pivot_count.shape[1]):
            count = int(pivot_count.iat[row, col])
            if count:
                ax.text(
                    col, row,
                    f"{count}\n{pivot_share.iat[row, col] * 100:.0f}%",
                    ha="center", va="center", fontsize=5,
                    color="white" if pivot_share.iat[row, col] > 0.25 else "black",
                )
    ax.set_title("週 × adjst_val区分（集約数・週内割合）")
    ax.set_xlabel("月曜始まりの販売週")
    fig.colorbar(image, ax=ax, label="その週の対象集約に占める割合")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "01_intent_heatmap.png", dpi=150)
    plt.close(fig)

    reason_counts = (
        eval_rows.groupby(["wk_start_dt", "reason"])["sls_sum_cd"]
        .nunique().unstack(fill_value=0)
        .reindex(index=weeks, columns=REASON_ORDER, fill_value=0)
    )
    reason_share = reason_counts.div(weekly_den.reindex(weeks), axis=0).fillna(0)
    fig, ax = plt.subplots(figsize=(15, 4))
    image = ax.imshow(reason_share.T.values, aspect="auto", cmap="Blues", vmin=0)
    ax.set_yticks(range(len(REASON_ORDER)))
    ax.set_yticklabels(REASON_ORDER)
    ax.set_xticks(range(len(weeks)))
    ax.set_xticklabels([pd.Timestamp(w).strftime("%m/%d") for w in weeks], rotation=60, ha="right", fontsize=7)
    for row in range(reason_counts.shape[1]):
        for col in range(reason_counts.shape[0]):
            count = int(reason_counts.iloc[col, row])
            if count:
                ax.text(
                    col, row, f"{count}\n{reason_share.iloc[col, row] * 100:.0f}%",
                    ha="center", va="center", fontsize=5,
                )
    ax.set_title("週 × 判定区分（集約数・週内割合）")
    ax.set_xlabel("月曜始まりの販売週")
    fig.colorbar(image, ax=ax, label="その週の対象集約に占める割合")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "01_intent_reason_heatmap.png", dpi=150)
    plt.close(fig)

    piv = m.groupby(["bu", "ssn"])["has_intent"].mean().unstack().reindex(BUS)
    fig, ax = plt.subplots(figsize=(6, 3.5))
    image = ax.imshow(piv.values, cmap="Blues", vmin=0, vmax=max(piv.max().max(), 0.01))
    ax.set_xticks(range(len(piv.columns)))
    ax.set_xticklabels(piv.columns)
    ax.set_yticks(range(len(piv.index)))
    ax.set_yticklabels(piv.index)
    ax.set_title("事業・シーズン別 意思入れ候補あり集約率")
    for row in range(piv.shape[0]):
        for col in range(piv.shape[1]):
            if pd.notna(piv.iat[row, col]):
                ax.text(col, row, f"{piv.iat[row, col] * 100:.0f}%", ha="center", va="center", fontsize=8)
    fig.colorbar(image, ax=ax, label="集約割合")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "01_intent_business_heatmap.png", dpi=130)
    plt.close(fig)

    picks = []
    for direction in ("上方", "下方", "混在"):
        subset = m[m["direction"].eq(direction)].sort_values("intensity", ascending=False)
        if len(subset):
            picks.append((direction, subset.iloc[0]["sls_sum_cd"]))
    if not picks:
        return
    fig, axes = plt.subplots(1, len(picks), figsize=(4.5 * len(picks), 3.6), squeeze=False)
    for ax, (label, sid) in zip(axes[0], picks):
        g = eval_rows[eval_rows["sls_sum_cd"].eq(sid)].sort_values("wk_start_dt")
        ax.plot(g["wk_start_dt"], g["sls_qty"], label="補正後計画数量", color="#4C78A8")
        index_ax = ax.twinx()
        index_ax.plot(g["wk_start_dt"], g["adjst_val"], label="adjst_val", color="#E45756", alpha=0.8)
        index_ax.axhline(1.0, color="#E45756", lw=0.7, ls=":")
        peak = g[g["sls_qty"].eq(g["sls_qty"].max())]
        ax.scatter(peak["wk_start_dt"], peak["sls_qty"], marker="*", color="black", label="補正後計画のピーク")
        candidates = g[g["intent_wk"]]
        ax.scatter(candidates["wk_start_dt"], candidates["sls_qty"], s=18, color="#F2CF5B", label="意思入れ候補週")
        ax.set_title(f"{label}: {sid}", fontsize=9)
        ax.tick_params(axis="x", labelrotation=45, labelsize=7)
        ax.legend(loc="upper left", fontsize=6)
        index_ax.legend(loc="upper right", fontsize=6)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "01_intent_examples.png", dpi=130)
    plt.close(fig)


def write_report(r: dict, path):
    m, wk = r["m"], r["wk"]
    n = len(m)
    has = int(m["has_intent"].sum())
    candidate_rows = wk[wk["intent_wk"]]
    eval_rows = wk[wk["in_eval"]]
    reason = (
        eval_rows.groupby("reason").size().rename("週次レコード数").reset_index()
        .sort_values("週次レコード数", ascending=False)
    )
    dirc = m[m["has_intent"]].groupby("direction").size().rename("集約数").reset_index()
    by_bu = m.groupby(["bu", "ssn"]).agg(
        対象集約数=("sls_sum_cd", "size"),
        意思入れ候補あり=("has_intent", "sum"),
        候補週率中央値=("intent_rate", "median"),
        補正後ピーク近傍に候補あり=("candidate_near_peak", "sum"),
    ).reset_index()
    candidate_medians = (
        m[m["has_intent"]].groupby(["bu", "ssn"])["intensity"]
        .median().rename("指数乖離中央値（候補ありのみ）").reset_index()
    )
    by_bu = by_bu.merge(candidate_medians, on=["bu", "ssn"], how="left")
    by_bu["候補あり率"] = by_bu["意思入れ候補あり"] / by_bu["対象集約数"]
    by_dept = m.groupby("dept_cd").agg(
        対象集約数=("sls_sum_cd", "size"),
        意思入れ候補あり=("has_intent", "sum"),
        候補あり率=("has_intent", "mean"),
        補正後ピーク近傍に候補あり=("candidate_near_peak", "sum"),
    ).reset_index()
    stats_all = m[["intent_rate"]].describe(percentiles=[.5, .9, .95]).T
    stats_candidates = m.loc[m["has_intent"], ["intensity", "net_rate", "max_wk_rate"]].describe(
        percentiles=[.5, .9, .95]
    ).T
    stats = pd.concat([stats_all, stats_candidates])
    stats.index.name = "指標"
    stats = stats.reset_index()
    stats = stats[["指標", "count", "mean", "50%", "90%", "95%", "max"]]
    stats["指標"] = stats["指標"].replace({
        "intent_rate": "候補週率（全対象集約）",
        "intensity": "候補週の平均|adjst_val-1|（候補あり集約）",
        "net_rate": "候補週の平均(adjst_val-1)（候補あり集約）",
        "max_wk_rate": "候補週の最大|adjst_val-1|（候補あり集約）",
    })
    stats["count"] = stats["count"].astype(int).astype(str)
    heatmap_counts = (
        r["heatmap"].groupby("wk_start_dt")["weekly_denominator"].first()
        if len(r["heatmap"]) else pd.Series(dtype=int)
    )
    peak_total = int(m["candidate_near_peak"].sum())
    peak_eligible = int(m["adjusted_plan_peak_week"].notna().sum())
    truth_summary = r["conf"]

    txt = f"""# ②-i 意思入れケース モック分析（販売集約 × 週）

> **固定シードのダミーデータによる手順確認**です。実データの傾向や人手の意思入れを証明する結果ではありません。調整前数量は存在しない前提で、`adjst_val`と補正後の`sls_qty`のみを使います。
> 再現: `python mock/src/run_all.py`（`mock/`で実行）／SQL案: [sql/01_task_i_intent.sql](../../sql/01_task_i_intent.sql)

## 1. 分析対象・期間

- 評価断面: **2025-08-25（月曜週）**に限定。
- 対象事業: JP・KR・CN・TW・US・EU、26Sp・26Su。
- 評価期間: 26Spは2025年11月〜2026年4月、26Suは2025年12月〜2026年5月。各月に重なる月曜始まりの週を含む（例: 26Spの初週は2025-10-27）。
- 適用した除外: 対象6事業以外、80番台部門、断面波形なし、断面週レコードなし。
- **適用していない条件**: MDカテゴリ4除外は今回保留。オフィシャル販売開始・終了月条件も中間テーブルに該当列がないため未適用。複数商品条件も適用しない。

{md_table(r["waterfall"])}

評価断面で週次レコードを持つ対象販売集約は **{n}**。対象条件に使用できる既存属性の範囲に限ったモックです。

## 2. 週×意思入れ指数ヒートマップ

各セルは「集約数（その週にレコードがある対象集約に対する割合）」です。指数は削除せず、通常範囲・同値連続・限定/売変・意思入れ候補を別区分にしています。週ごとの分母は週次レコードが存在する対象集約数です。指数区間は下端を含み、上端を含みません（例：0.9は`[0.9, 1.1)`）。

![週×adjst_val区分](figures/01_intent_heatmap.png)

![週×判定区分](figures/01_intent_reason_heatmap.png)

- 意思入れ候補: `adjst_val`が0.9〜1.1の範囲外で、同値3週以上の自動調整・限定/売変週・欠損ではない週。
- 通常範囲は厳密に `0.9 < adjst_val < 1.1`。境界値0.9/1.1は通常範囲外。
- 同値連続は同一販売集約・同一断面内で、値が同じかつ週が7日間隔で3週以上連続する場合。
- 「意思入れ候補」はルール上の候補であり、人が操作したことの確定ラベルではありません。

週次の判定結果:

{md_table(reason)}

## 3. 集約別の特徴

{md_table(stats)}

- 意思入れ候補あり集約: **{has}/{n}（{pct(has/n) if n else "—"}）**。
- 候補週率は、各販売集約の評価期間内レコードを分母として算出。指数欠損・限定/売変週・自動扱いの週も分母に含み、候補週だけを分子にします。
- 指数乖離指標は候補週における`abs(adjst_val - 1)`。数量加重ではありません。

### 方向

{md_table(dirc)}

上方は候補週の`adjst_val > 1`が80%以上、下方は20%以下、それ以外を混在とするモック用の区分です。

## 4. ピーク周辺の候補調整

- ピーク週: 評価期間内で補正後計画数量`sls_qty`が最大の週。最大値が同じ週はすべてピーク週として扱います。
- ピーク近傍: いずれかのピーク週の前後2週（±14日）。
- 候補調整あり: ピーク近傍に意思入れ候補週が1週以上ある集約。
- 算出可能なピークを持つ{peak_eligible}集約のうち、ピーク近傍に候補週がある集約は{peak_total}。

この分析で言えるのは、**最終的な補正後計画のピーク近傍に、どの指数・方向の候補調整が存在するか**です。補正前数量がないため、補正によってピークの高さ・位置がどう変わったか、また「ピークの高さが足りなかったから」調整したかは判定できません。

![補正後数量とadjst_valの代表例](figures/01_intent_examples.png)

## 5. 事業・シーズン・部門別

{md_table(by_bu)}

![事業・シーズン別候補率](figures/01_intent_business_heatmap.png)

{md_table(by_dept)}

各セルは対象数も合わせて解釈します。小さい母数の比率差から事業差・原因を断定しません。

## 6. ダミー仕込みとの照合

{md_table(truth_summary)}

仕込み種別との一致は、判定ロジックを試すためのダミー内チェックです。実データ上の精度・再現率を表しません。

## 7. 制約・本番データ適用時の確認点

- 本番SQLはタスク①と同じ週次中間テーブル・属性付与ロジックを参照し、断面を`2025-08-25`に固定します。
- MDカテゴリ4条件と販売開始・終了月条件は適用していません。現行の中間テーブル/タスク①SQLに必要な項目がないためです。SQL内に未適用理由をコメントしています。
- `adjst_val`から補正前数量は復元しません。指数と補正後数量だけで、補正前後の波形差や業務意図は断定できません。
- `sls_qty`は補正後計画数量として扱います。ピーク周辺分析は補正後波形の記述であり、調整の因果・適否評価ではありません。
- 同値3週以上を自動扱いとするルールは元設計に基づく暫定判定。自動補正と人手補正をデータだけで完全に識別できるとは限りません。
- 指数区分・判定境界・同値連続ルールは業務レビューで確定してください。
"""
    path.write_text(txt, encoding="utf-8")
