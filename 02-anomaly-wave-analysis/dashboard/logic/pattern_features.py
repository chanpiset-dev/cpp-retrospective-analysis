"""prepare 済み全週からシナリオごとに1集約1行を生成。"""

import numpy as np
import pandas as pd

from ..data_logic import ITEM, WEEK
from .classification import FLAT, NORMAL, PROMO, ZERO, Scenario, classify
from .metrics import period
from .pattern_rules import direction


def _rates(x, index):
    counts = (
        x.groupby(ITEM)
        .agg(
            weeks=("sales_week", "size"),
            adjusted=("is_adjusted_scenario", "sum"),
            up_n=("up", "sum"),
            down_n=("down", "sum"),
        )
        .reindex(index, fill_value=0)
        .astype("int64")
    )
    n = counts.weeks.replace(0, np.nan)
    a = counts.adjusted.replace(0, np.nan)
    return counts.assign(
        week_rate=counts.adjusted / n,
        up_rate=counts.up_n / n,
        down_rate=counts.down_n / n,
        up_share=counts.up_n / a,
        down_share=counts.down_n / a,
        direction=direction(counts),
    )


def _runs(x, flag):
    # 連続週は同一集約かつ7日間隔。方向の反転では切らない。
    reset = ~flag | x.groupby(ITEM).sales_week.diff().dt.days.ne(7)
    return flag.astype(int).groupby(reset.cumsum()).cumsum()


STANDARD = Scenario()


def features(prepared, scenario=STANDARD):
    if (
        prepared.empty
        or prepared.snapshot_week.nunique() != 1
        or prepared.duplicated(WEEK).any()
    ):
        raise ValueError("単一断面の重複のない全週が必要です")
    x = classify(prepared.sort_values(WEEK).reset_index(drop=True), scenario)
    yes = x.is_adjusted_scenario
    x["index_yes"] = x.adjst_val.astype(float).where(yes)
    x["normal"] = x.adjst_val.between(0.9, 1.1, inclusive="neither")
    x["flat_observed"] = x.observed_run_length.ge(3)
    x["clean"] = x.normal & ~x.is_promo & x.sls_qty.gt(0)
    x["clean_run"] = _runs(x, x.clean)
    x["intent_run"] = _runs(x, yes)
    x["overlap"] = x.is_launch & x.is_near_peak
    for col, reason in zip(
        ("zero", "normal", "flat", "promo"), (ZERO, NORMAL, FLAT, PROMO)
    ):
        x["excluded_" + col] = x.reason_scenario.eq(reason)
    g = x.groupby(ITEM)
    out = g[["bu_name", "dept_cd_name", "core_category", "is_ut"]].first()
    out["plan_qty"] = g.sls_qty.sum()
    out["global_plan_share"] = out.plan_qty / out.plan_qty.sum()
    out["median_idx"] = g.index_yes.median()
    out["index_iqr"] = g.index_yes.quantile(0.75) - g.index_yes.quantile(0.25)
    out[["intent_run", "clean_run"]] = g[["intent_run", "clean_run"]].max()
    out["overlap_weeks"] = g.overlap.sum()
    for col in [
        "normal",
        "is_promo",
        "flat_observed",
        "clean",
        "excluded_zero",
        "excluded_normal",
        "excluded_flat",
        "excluded_promo",
    ]:
        out[col + "_share"] = g[col].mean()
    for i, prefix in enumerate(("", "launch_", "peak_")):
        out = out.join(_rates(period(x, i), out.index).add_prefix(prefix))
    out["pattern"] = out.launch_direction + " × " + out.peak_direction
    # 集中時期は販売開始基準で重複のない区分。最大件数の同率を保持。
    x["phase"] = np.select(
        [x.weeks_from_start.lt(0).to_numpy(bool), x.is_launch.to_numpy(bool)],
        ["開始前", "初期4週"],
        default="5週目以降",
    )
    phases = ["開始前", "初期4週", "5週目以降"]
    n = (
        x.groupby(ITEM + ["phase"])
        .is_adjusted_scenario.sum()
        .unstack()
        .reindex(index=out.index, columns=phases)
        .fillna(0)
    )
    out["concentration"] = [
        "・".join(p for p, v in zip(phases, row) if v and v == max(row)) or pd.NA
        for row in n.to_numpy()
    ]
    for col, p in zip(("before", "initial", "later"), phases):
        out[col + "_share"] = n[p] / out.adjusted.replace(0, np.nan)
    return out.assign(
        include_flat=scenario.include_flat, include_promo=scenario.include_promo
    ).reset_index()


def cluster_input(items):
    """全体で一度計算。方向別率で頻度を表し合計率を重ねない。"""
    d = items.set_index(ITEM, verify_integrity=True)
    m = d[["up_rate", "down_rate"]].copy()
    m["continuity"] = d.intent_run / d.weeks
    m["timing"] = d.initial_share - d.later_share
    m["magnitude"] = np.log1p((d.median_idx - 1).abs())
    m["dispersion"] = np.log1p(d.index_iqr)
    return m
