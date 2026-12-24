"""評価期間全体で一度だけ検証・固定する属性。"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from report.cpp_report.report_logic import PEAK_NEAR_WEEKS

from .logic.classification import FLAT, NORMAL, PROMO, YES, ZERO

ITEM = ["snapshot_week", "bu_cd", "yrssn", "sls_sum_id"]
WEEK = ITEM + ["sales_week"]
ATTR = ["bu_name", "dept_cd_name", "core_category", "eligible_min_sale_st_date"]
NUM = ["sls_qty", "adjst_val", "weeks_from_peak", "peak_week_count", "weeks_from_start"]
FLAGS = ["is_adjusted", "is_near_peak", "is_peak_week"]
REQUIRED = (
    WEEK + ATTR + NUM + FLAGS + ["prom_perd", "mkdn_rtio", "reason", "index_band"]
)


def prepare(raw: pd.DataFrame) -> pd.DataFrame:
    missing = sorted(set(REQUIRED) - set(raw))
    if missing:
        raise ValueError(f"週次データの必須列不足: {missing}")
    x = raw[REQUIRED].copy().reset_index(drop=True)
    if x.empty:
        raise ValueError("指定断面の週次データがありません")
    nullable = ["prom_perd", "mkdn_rtio", "core_category"]
    if x.drop(columns=nullable).isna().any().any():
        raise ValueError(
            "必須値の欠損があります。指数・数量・開始日・キーを確認してください"
        )
    for col in ["sales_week", "snapshot_week", "eligible_min_sale_st_date"]:
        x[col] = pd.to_datetime(x[col], errors="raise")
        if x[col].isna().any() or not x[col].eq(x[col].dt.normalize()).all():
            raise ValueError(f"{col} は日付で指定してください")
    for col in ["bu_cd", "bu_name", "yrssn", "sls_sum_id", "dept_cd_name"]:
        if x[col].astype(str).str.strip().eq("").any():
            raise ValueError(f"{col} が空です")
    if x.snapshot_week.nunique() != 1 or x.duplicated(WEEK).any():
        raise ValueError("評価断面の混在または販売集約×週の重複があります")
    x["core_category"] = (
        x.core_category.astype("string").str.strip().fillna("").replace("", "未設定")
    )
    for col in NUM + ["prom_perd", "mkdn_rtio"]:
        values = pd.to_numeric(x[col], errors="raise")
        if (col in NUM and values.isna().any()) or not np.isfinite(
            values.dropna()
        ).all():
            raise ValueError(f"{col} に無効な数値があります")
        x[col] = values
    for col in FLAGS:
        if not pd.api.types.is_bool_dtype(x[col]):
            raise ValueError(f"{col} は真偽値で指定してください")
        x[col] = x[col].astype(bool)

    x = x.sort_values(WEEK).reset_index(drop=True)
    groups = x.groupby(ITEM, sort=False)
    if (
        groups[ATTR].nunique().gt(1).any().any()
        or x.groupby("bu_cd").bu_name.nunique().gt(1).any()
    ):
        raise ValueError("集約属性または事業名が一意ではありません")
    if groups.sls_qty.sum().le(0).any():
        raise ValueError("評価期間の計画数量合計が正でない集約があります")
    start = x.eligible_min_sale_st_date.dt.to_period("W-SUN").dt.start_time
    if (
        x.sales_week.dt.weekday.ne(0).any()
        or not x.weeks_from_start.eq((x.sales_week - start).dt.days // 7).all()
    ):
        raise ValueError("販売開始の相対週が月曜基準と一致しません")
    x["is_launch"] = x.weeks_from_start.between(0, 3)
    x["is_promo"] = x.prom_perd.fillna(0).gt(0) | x.mkdn_rtio.fillna(0).gt(0)
    x["is_ut"] = x.core_category.eq("UT")
    _check_peaks(x, groups)
    # 観測連続週数は期間外を含まない。判定用 run_length の代用にはしない。
    new_run = groups.sales_week.diff().dt.days.ne(7) | groups.adjst_val.shift().ne(
        x.adjst_val
    )
    x["observed_run_length"] = x.groupby(
        new_run.fillna(True).cumsum()
    ).sales_week.transform("size")
    _check_baseline(x)
    return x


def _check_peaks(x, groups):
    peak = x.sls_qty.eq(groups.sls_qty.transform("max"))
    dates = x.sales_week.where(peak).groupby([x[k] for k in ITEM])
    before = (x.sales_week - dates.ffill()).dt.days
    after = (x.sales_week - dates.bfill()).dt.days
    # 同距離なら早いピークを採用する。
    offset = before.where(after.isna() | before.le(-after), after) // 7
    if not (
        peak.eq(x.is_peak_week).all()
        and groups.is_peak_week.transform("sum").eq(x.peak_week_count).all()
        and offset.eq(x.weeks_from_peak).all()
        and offset.abs().le(PEAK_NEAR_WEEKS).eq(x.is_near_peak).all()
    ):
        raise ValueError("計画ピーク情報が評価期間の数量と一致しません")


def _check_baseline(x):
    zero = x.sls_qty.eq(0)
    normal = x.adjst_val.between(0.9, 1.1, inclusive="neither")
    flat = x.reason.eq(FLAT) | x.observed_run_length.ge(3)
    expected = np.select(
        [v.to_numpy(dtype=bool) for v in (zero, normal, flat, x.is_promo)],
        [ZERO, NORMAL, FLAT, PROMO],
        default=YES,
    )
    if not (x.reason.eq(expected).all() and x.is_adjusted.eq(x.reason.eq(YES)).all()):
        raise ValueError("標準判定の優先順位または意思入れフラグが不整合です")


@dataclass(frozen=True)
class Filters:
    businesses: tuple | None = None  # bu_cd
    seasons: tuple | None = None
    departments: tuple | None = None
    categories: tuple | None = None
    ut: bool | None = None


def populations(weekly: pd.DataFrame, f: Filters = Filters()):
    """対象・同部門比較元の順に返す。None は全件、空タプルは全解除。"""
    mask = pd.Series(True, index=weekly.index)
    for col, selected in [
        ("bu_cd", f.businesses),
        ("yrssn", f.seasons),
        ("dept_cd_name", f.departments),
    ]:
        if selected is not None:
            mask &= weekly[col].isin(selected)
    peers = weekly.loc[mask].copy()
    if f.categories is not None:
        mask &= weekly.core_category.isin(f.categories)
    if f.ut is not None:
        mask &= weekly.is_ut.eq(f.ut)
    return weekly.loc[mask].copy(), peers
