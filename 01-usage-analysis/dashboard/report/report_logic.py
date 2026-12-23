"""PDFレポート用の集計。率は分子・分母を合算して再計算する（率の平均は使わない）。"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from data_logic import (  # noqa: E402
    ADDITIVE, CATEGORY_KEYS, DATE, DEPARTMENT, METRICS, aggregate,
)

METRIC_LABELS = {
    "発注あり・個数": "発注あり（個数ベース）",
    "発注あり・数量": "発注あり（数量ベース）",
    "全体・個数": "全体（個数ベース）",
    "全体・数量": "全体（数量ベース）",
}
ROW = "事業・シーズン"
STATE_MISSING, STATE_ZERO_DENOM, STATE_VALUE = 0, 1, 2
POPULATION = {
    "count": ["total_count", "ordered_count", "unadjusted_count", "ordered_unadjusted_count"],
    "plan_qty": ["total_plan_qty", "ordered_plan_qty", "unadjusted_plan_qty", "ordered_unadjusted_plan_qty"],
}


def _with_row(df):
    return df.assign(**{ROW: df["bu_name"] + "・" + df["yr_ssn"]})


def trend(df):
    """断面ごとに全事業・シーズンを合算した率。"""
    return aggregate(df, [DATE]).sort_values(DATE).reset_index(drop=True)


def period_total(df):
    return aggregate(df, []).iloc[0]


def kpi(df):
    """全期間合算の率と分子・分母。"""
    return period_total(df)


def trend_highlights(df):
    """期間内の最大・最小（事実のみ）。"""
    t = trend(df).set_index(DATE)
    out = []
    for m, label in METRIC_LABELS.items():
        s = t[m].dropna()
        if s.empty:
            continue
        out.append(
            f"{label}：最大 {s.max():.1%}（{s.idxmax():%Y/%m/%d}）、最小 {s.min():.1%}（{s.idxmin():%Y/%m/%d}）"
        )
    return out


def season_group_order(seasons):
    """同じシーズン種別をまとめ、Sp全事業→Su全事業の順にする。"""
    season_rank = {"Sp": 0, "Su": 1, "Wi": 2, "Au": 3}

    def key(value):
        value = str(value)
        suffix = value[-2:]
        year = value[:-2]
        return season_rank.get(suffix, 99), year, suffix

    return sorted(seasons, key=key)


def season_comparison(df):
    """事業×シーズンの期間合算率と、対象期間・断面数。"""
    y = aggregate(df, ["bu_name", "yr_ssn"])
    span = df.groupby(["bu_name", "yr_ssn"])[DATE].agg(start="min", end="max", sections="nunique").reset_index()
    return y.merge(span, on=["bu_name", "yr_ssn"])


def season_spans(df):
    return df.groupby("yr_ssn")[DATE].agg(start="min", end="max", sections="nunique")


def season_gap_highlights(df, top=3):
    """シーズン間の差が大きい事業（シーズンが2つ以上ある事業のみ）。"""
    c = season_comparison(df)
    out = []
    for m, label in METRIC_LABELS.items():
        p = c.pivot(index="bu_name", columns="yr_ssn", values=m).dropna(thresh=2)
        if p.empty:
            continue
        gap = (p.max(axis=1) - p.min(axis=1)).sort_values(ascending=False).head(top)
        items = [
            f"{b}（{p.loc[b].idxmax()} {p.loc[b].max():.1%} / {p.loc[b].idxmin()} {p.loc[b].min():.1%}、差 {g * 100:.1f}pt）"
            for b, g in gap.items()
        ]
        out.append(f"{label}：" + "、".join(items))
    return out


def heatmap_frame(df, metric, by=ROW):
    """行×週次断面の率と状態（データなし／分母0／値あり）。"""
    d = _with_row(df) if by == ROW else df
    y = aggregate(d, [by, DATE])
    weeks = pd.date_range(y[DATE].min(), y[DATE].max(), freq="W-MON")
    rate = y.pivot(index=by, columns=DATE, values=metric).reindex(columns=weeks)
    denom = y.pivot(index=by, columns=DATE, values=METRICS[metric][1]).reindex(index=rate.index, columns=weeks)
    state = np.where(denom.isna(), STATE_MISSING, np.where(rate.isna(), STATE_ZERO_DENOM, STATE_VALUE))
    state = pd.DataFrame(state, index=rate.index, columns=weeks)
    if by == ROW:
        businesses = sorted(df["bu_name"].unique())
        seasons = season_group_order(df["yr_ssn"].unique())
        present = set(rate.index)
        order = [f"{business}・{season}" for season in seasons for business in businesses
                 if f"{business}・{season}" in present]
        rate, state = rate.reindex(order), state.reindex(order)
    else:
        rate, state = rate.sort_index(), state.sort_index()
    return rate, state


def composition(df, basis):
    """断面ごとの4分類の件数（またはplan_qty）と構成比。basisは count / plan_qty。"""
    y = aggregate(df, [DATE]).set_index(DATE).sort_index()
    amounts = y[[f"{k}_{basis}" for k in CATEGORY_KEYS.values()]].set_axis(list(CATEGORY_KEYS), axis=1)
    share = amounts.div(amounts.sum(axis=1).replace(0, np.nan), axis=0)
    return amounts, share


def population(df, basis):
    return aggregate(df, [DATE]).set_index(DATE).sort_index()[POPULATION[basis]]


def department_ranking(df, scope):
    y = aggregate(df, [DEPARTMENT])
    return y[[DEPARTMENT] + [m for m in METRICS if m.startswith(scope)]]


def check_consistency(df):
    """レポートの前提チェック。すべてTrueであることを確認する。"""
    t = aggregate(df, [DATE])
    ok = {}
    for suffix, total in (("count", "total_count"), ("plan_qty", "total_plan_qty")):
        parts = t[[f"{k}_{suffix}" for k in CATEGORY_KEYS.values()]].sum(axis=1)
        ok[f"4分類の合計 = 全体（{suffix}）"] = bool(np.allclose(parts, t[total]))
    ok["意思入れなし ≤ 全体"] = bool((df["unadjusted_count"] <= df["total_count"]).all())
    ok["発注あり ≤ 全体"] = bool((df["ordered_count"] <= df["total_count"]).all())
    ok["発注あり・意思入れなし ≤ 発注あり"] = bool((df["ordered_unadjusted_count"] <= df["ordered_count"]).all())
    ok["事業・シーズン・部門・断面の重複なし"] = not df.duplicated(["bu_name", "yr_ssn", DATE, DEPARTMENT]).any()
    ok["加算列に欠損・負数なし"] = bool(df[ADDITIVE].notna().all().all() and (df[ADDITIVE] >= 0).all().all())
    return ok
