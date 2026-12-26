"""画面④・⑤の共通抽出と比較用の相対週。"""

import pandas as pd

from ..data_logic import ITEM

ALL = "すべて"
FLAGS = {
    "意思入れなし": "none",
    "低頻度": "rare",
    "数量大・指数安定": "stable_high_qty",
    "除外が多い": "many_exclusions",
}
SORT = {
    "計画数量順": "plan_qty",
    "意思入れ率順": "week_rate",
    "指数乖離順": "max_abs_gap",
    "代表に近い順": "distance",
    "代表から遠い順": "distance",
}


def candidates(view, top, thresholds):
    d = view.screen(**thresholds)
    reasons = view.interviews(top).groupby(ITEM).reason.agg(tuple).rename("reasons")
    d = d.join(reasons, on=ITEM)
    d["reasons"] = d.reasons.map(lambda x: x if isinstance(x, tuple) else ())
    return d


def queue(d, rule, cluster, reason, order):
    if rule != ALL:
        d = d.loc[d.pattern.eq(rule)]
    if cluster != ALL:
        d = d.loc[d.cluster.eq(cluster)]
    if reason in FLAGS:
        d = d.loc[d[FLAGS[reason]]]
    elif reason == "全ヒアリング候補":
        d = d.loc[d.reasons.map(bool)]
    elif reason != ALL:
        d = d.loc[d.reasons.map(lambda x: reason in x)]
    return d.sort_values(
        [SORT[order], *ITEM],
        ascending=[order == "代表に近い順", *[True] * len(ITEM)],
        na_position="last",
    )


def align(d, peak=None):
    """ピークを一つ指定して全週を平行移動し、同率ピークと欠週を保持する。"""
    x = d.sort_values("sales_week").copy()
    x["relative"] = (
        x.weeks_from_start
        if peak is None
        else (x.sales_week - pd.Timestamp(peak)).dt.days // 7
    )
    x["normalized"] = x.sls_qty / x.sls_qty.max()
    return x


def condition(scenario):
    return (
        "限定・売変"
        + ("含む" if scenario.include_promo else "除外")
        + " ／ 同値3週以上"
        + ("含む" if scenario.include_flat else "除外")
    )
