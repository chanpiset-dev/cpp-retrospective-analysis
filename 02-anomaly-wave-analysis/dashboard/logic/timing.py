"""図1i・1j・1m／4a・4b・4c。全週を保ったまま標準判定と比較する。"""

import pandas as pd

from ..data_logic import ITEM
from .classification import FLAT, NORMAL, PROMO, YES, ZERO, classify
from .metrics import PERIODS, summary

REASONS = (YES, PROMO, FLAT, NORMAL, ZERO)
AXES = {"販売開始週": "weeks_from_start", "計画ピーク週": "weeks_from_peak"}
COMPARE = (
    "adjusted_items",
    "item_rate",
    "adjusted",
    "week_rate",
    "up_share",
    "down_share",
    "median_idx",
    "mean_idx",
)


def _weekly(x, axis):
    """同率ピークで同一集約が同じ相対週に複数回現れても、集約×週を数える。"""
    mask = x.is_adjusted_scenario
    tmp = x.assign(
        idx=x.adjst_val.where(mask),
        qty=x.sls_qty.where(mask, 0),
        weighted=(x.adjst_val * x.sls_qty).where(mask, 0),
    )
    grouped = tmp.groupby(axis, sort=True)
    out = grouped.agg(
        weeks=("sales_week", "size"),
        adjusted=("is_adjusted_scenario", "sum"),
        up_n=("up", "sum"),
        down_n=("down", "sum"),
        plan_qty=("qty", "sum"),
        median_idx=("idx", "median"),
        mean_idx=("idx", "mean"),
        weighted_idx=("weighted", "sum"),
    )
    out["weighted_idx"] = out.weighted_idx / out.plan_qty.where(out.plan_qty.ne(0))
    out["week_rate"] = out.adjusted / out.weeks
    for side in ("up", "down"):
        out[side + "_share"] = out[side + "_n"] / out.adjusted.where(out.adjusted.gt(0))
    counts = (
        grouped.reason_scenario.value_counts()
        .unstack(fill_value=0)
        .reindex(columns=REASONS, fill_value=0)
    )
    return out.join(counts.div(out.weeks, axis=0).add_suffix("_share"))


def compare(x):
    """選択母集団の全期間・初期・ピークと相対週ごとの標準値、選択値、差。"""
    if x.empty:
        raise ValueError("対象週がありません")
    base = classify(x)
    periods = []
    for i, label in enumerate(PERIODS):
        a, b = summary(base, i), summary(x, i)
        row = {"period": label, "items": b["items"], "weeks": b["weeks"]}
        for key in COMPARE:
            row[key] = b[key]
            row["base_" + key] = a[key]
            row["delta_" + key] = (
                b[key] - a[key] if None not in (a[key], b[key]) else None
            )
        periods.append(row)
    frames = {}
    for name, col in AXES.items():
        a, b = _weekly(base, col), _weekly(x, col)
        if not a.weeks.equals(b.weeks):
            raise ValueError("判定変更で対象週数が変化しました")
        metrics = b.columns.drop("weeks")
        frames[name] = pd.concat(
            [
                b,
                a[metrics].add_prefix("base_"),
                (b[metrics] - a[metrics]).add_prefix("delta_"),
            ],
            axis=1,
        ).rename_axis("offset")
    return pd.DataFrame(periods), frames


def additions(x):
    """追加週を持つ集約と、標準では一度も該当しなかった集約を区別する。"""
    added = x.loc[x.added].copy()
    original = x.groupby(ITEM).is_adjusted.transform("any")
    added["new_item"] = ~original.loc[added.index]
    columns = ITEM + ["bu_name", "dept_cd_name", "core_category", "new_item"]
    items = added.groupby(columns, as_index=False).agg(
        added=("sales_week", "size"),
        up_n=("up", "sum"),
        down_n=("down", "sum"),
        first_week=("sales_week", "min"),
        last_week=("sales_week", "max"),
    )
    weeks = added[
        columns
        + [
            "sales_week",
            "weeks_from_start",
            "weeks_from_peak",
            "sls_qty",
            "adjst_val",
            "reason",
            "is_promo",
            "observed_run_length",
            "reason_scenario",
        ]
    ]
    return items.sort_values("added", ascending=False), weeks
