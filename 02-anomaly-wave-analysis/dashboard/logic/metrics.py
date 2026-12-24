"""表F・図3a・図12の集計。率は件数を合算してから算出する。"""

import pandas as pd
from report.cpp_report import core_category

from ..data_logic import ITEM

PERIODS = ("全期間", "初期4週", "ピーク±2週")


def period(x, period_id=0):
    if period_id == 0:
        return x
    if period_id == 1:
        return x.loc[x.is_launch]
    if period_id == 2:
        return x.loc[x.is_near_peak]
    raise ValueError("period_id は 0, 1, 2 のいずれかです")


def _ratio(n, d):
    return n / d if d else None


def summary(weekly, period_id=0):
    """classify 済みの全週を受け、指定期間に観測のある集約を数える。"""
    x = period(weekly, period_id)
    a = x.loc[x.is_adjusted_scenario]
    groups = x.groupby(ITEM, sort=False)
    has = groups.is_adjusted_scenario.transform("any")
    items = groups.ngroups
    adjusted_items = a.groupby(ITEM).ngroups
    near = a.loc[a.is_near_peak].groupby(ITEM).ngroups
    qty = x.sls_qty.sum()
    adjusted_qty = x.loc[has, "sls_qty"].sum()
    up, down = int(a.up.sum()), int(a.down.sum())
    return {
        "items": items,
        "adjusted_items": adjusted_items,
        "near_items": near,
        "weeks": len(x),
        "adjusted": len(a),
        "up_n": up,
        "down_n": down,
        "item_rate": _ratio(adjusted_items, items),
        "near_item_rate": _ratio(near, items),
        "week_rate": _ratio(len(a), len(x)),
        "up_share": _ratio(up, len(a)),
        "down_share": _ratio(down, len(a)),
        "median_idx": a.adjst_val.median() if len(a) else None,
        "mean_idx": a.adjst_val.mean() if len(a) else None,
        "plan_qty": qty,
        "adjusted_plan_qty": adjusted_qty,
        "plan_share": _ratio(adjusted_qty, qty),
    }


def by_period(weekly, dims=("bu_cd", "yrssn")):
    """例: dims=('yrssn',) で事業合算。重複する期間は独立に計算。"""
    rows = []
    groups = (
        weekly.groupby(list(dims), sort=False, observed=True)
        if dims
        else [((), weekly)]
    )
    for key, group in groups:
        labels = dict(zip(dims, key if isinstance(key, tuple) else (key,)))
        for i in range(len(PERIODS)):
            rows.append(dict(**labels, period_id=i, **summary(group, i)))
    return pd.DataFrame(rows, columns=[*dims, "period_id", *summary(weekly.iloc[:0])])


def category_details(peers):
    """カテゴリ絞り込み前の比較元から q14 と同じ粒度を作り、図12の既存処理に渡す。"""
    dims = ["bu_cd", "bu_name", "yrssn", "dept_cd_name", "core_category"]
    parts = []
    for i in range(len(PERIODS)):
        x = period(peers, i)
        tmp = x.assign(candidate=x.sls_sum_id.where(x.is_adjusted_scenario))
        counts = tmp.groupby(dims, observed=True, as_index=False).agg(
            items=("sls_sum_id", "nunique"),
            adjusted_items=("candidate", "nunique"),
            weeks=("sales_week", "size"),
            adjusted=("is_adjusted_scenario", "sum"),
            up_n=("up", "sum"),
            down_n=("down", "sum"),
            plan_qty=("sls_qty", "sum"),
        )
        parts.append(counts.assign(period_id=i))
    return core_category.details(pd.concat(parts, ignore_index=True))
