"""01_task_i_intent.sql の優先順位を保った感度分析。"""

from dataclasses import dataclass

import pandas as pd

ZERO, NORMAL, FLAT, PROMO, YES = (
    "計画数量ゼロ",
    "通常範囲",
    "同値3週以上連続",
    "限定・売変",
    "意思入れあり",
)


@dataclass(frozen=True)
class Scenario:
    include_promo: bool = False
    include_flat: bool = False

    def __post_init__(self):
        if not all(
            isinstance(v, bool) for v in (self.include_promo, self.include_flat)
        ):
            raise TypeError("判定条件には bool を指定してください")


def classify(weekly: pd.DataFrame, scenario: Scenario = Scenario()) -> pd.DataFrame:
    """常に標準 reason を起点にする。標準列は上書きしない。"""
    x = weekly.copy()
    base = x.reason.astype("string")
    reason = base.copy()
    # 数量ゼロ・通常範囲を解除しない限り、同値除外の候補は FLAT で尽くせる。
    # 同値除外を解除した週には、隠れていた限定・売変を改めて適用する。
    if scenario.include_flat:
        reason.loc[base.eq(FLAT)] = YES
        reason.loc[base.eq(FLAT) & x.is_promo] = PROMO
    if scenario.include_promo:
        reason.loc[reason.eq(PROMO)] = YES
    x["reason_scenario"] = reason
    x["is_adjusted_scenario"] = reason.eq(YES).astype(bool)
    x["added"] = x.is_adjusted_scenario & ~x.is_adjusted
    x["up"] = x.is_adjusted_scenario & x.adjst_val.ge(1.1)
    x["down"] = x.is_adjusted_scenario & x.adjst_val.le(0.9)
    return x


def direction_mask(x: pd.DataFrame, direction: str = "両方向") -> pd.Series:
    """表示用。率の集計には絞り込み前の全週を渡す。"""
    columns = {"両方向": "is_adjusted_scenario", "上方": "up", "下方": "down"}
    if direction not in columns:
        raise ValueError("方向は両方向・上方・下方から選択してください")
    return x[columns[direction]].copy()
