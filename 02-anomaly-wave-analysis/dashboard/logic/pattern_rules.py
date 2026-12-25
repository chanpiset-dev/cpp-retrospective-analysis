"""初期とピークを独立に分類する。"""

from itertools import product

import pandas as pd

DIRECTIONS = ("上方のみ", "下方のみ", "混在", "意思入れなし")
PATTERNS = tuple(f"{a} × {b}" for a, b in product(DIRECTIONS, repeat=2))


def direction(counts):
    up, down = counts.up_n.gt(0), counts.down_n.gt(0)
    result = pd.Series(DIRECTIONS[3], index=counts.index, dtype="string")
    result.loc[up] = DIRECTIONS[0]
    result.loc[down] = DIRECTIONS[1]
    result.loc[up & down] = DIRECTIONS[2]
    return result.mask(counts.weeks.eq(0), "対象なし")


def quiet_candidates(items, *, min_qty, min_run, min_normal_share, max_adjusted_rate):
    """業務閾値を明示して候補を選ぶ。精度評価ではない。"""
    if not (
        0 < min_qty < float("inf")
        and isinstance(min_run, int)
        and min_run >= 1
        and 0 < min_normal_share <= 1
        and 0 <= max_adjusted_rate <= 1
    ):
        raise ValueError("数量・連続週数・比率の閾値を確認してください")
    return items.loc[
        items.plan_qty.ge(min_qty)
        & items.clean_run.ge(min_run)
        & items.clean_share.ge(min_normal_share)
        & items.week_rate.le(max_adjusted_rate)
    ].copy()
