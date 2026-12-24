"""図5の週次レコードと表示座標。数量・指数の元値は変更しない。"""

import numpy as np
import pandas as pd

from ..data_logic import ITEM

AXES = ("自動", "線形", "対数")


def choices(target):
    labels = {}
    for row in target.drop_duplicates(ITEM).itertuples(index=False):
        key = tuple(getattr(row, k) for k in ITEM)
        labels[key] = (
            f"{row.sls_sum_id}　｜　{row.bu_name} ・ {row.yrssn} ・ {row.dept_cd_name} ・ {row.core_category}"
        )
    return labels


def weekly(target, key):
    d = (
        target.loc[target[ITEM].eq(list(key)).all(axis=1)]
        .sort_values("sales_week")
        .copy()
    )
    d["direction"] = np.select(
        [d.up.to_numpy(bool), d.down.to_numpy(bool)], ["上方", "下方"], default="—"
    )
    d["changed"] = d.reason.ne(d.reason_scenario)
    return d.reset_index(drop=True)


def axis_mode(index, requested):
    if requested not in AXES:
        raise ValueError("指数軸が不正です")
    if requested == "自動":
        return "対称対数" if index.max() > 5 else "線形"
    if requested == "対数" and index.min() <= 0:
        return "対称対数"
    return requested


def symlog(values):
    """図5の Matplotlib symlog と同じ linthresh=1, linscale=1, base=10。"""
    x = np.asarray(values, dtype=float)
    a = np.abs(x)
    return np.sign(x) * (np.minimum(a, 1) / 0.9 + np.log10(np.maximum(a, 1)))


def spans(d, mask):
    """半週ずつ広げる。評価期間内で観測されない週は塗らない。"""
    half = pd.Timedelta(days=3.5)
    dates = d.loc[mask, "sales_week"]
    for _, group in dates.groupby(dates.diff().ne(pd.Timedelta(weeks=1)).cumsum()):
        yield group.min() - half, group.max() + half


def export_frame(d, scenario):
    columns = {
        "snapshot_week": "評価断面",
        "bu_cd": "事業コード",
        "bu_name": "事業",
        "yrssn": "シーズン",
        "dept_cd_name": "部門",
        "core_category": "コアカテゴリ",
        "sls_sum_id": "販売集約ID",
        "sales_week": "対象週",
        "weeks_from_start": "開始相対週",
        "weeks_from_peak": "ピーク相対週",
        "sls_qty": "補正後計画数量",
        "adjst_val": "意思入れ指数",
        "direction": "判定方向",
        "is_adjusted": "標準あり",
        "is_adjusted_scenario": "選択あり",
        "reason": "標準判定理由",
        "reason_scenario": "選択判定理由",
        "changed": "理由変更",
        "added": "追加あり",
        "is_promo": "限定・売変",
        "observed_run_length": "期間内連続週数",
        "is_launch": "初期4週",
        "is_peak_week": "ピーク週",
        "is_near_peak": "ピーク周辺",
        "eligible_min_sale_st_date": "販売開始日",
    }
    out = d[list(columns)].copy()
    for col in ("snapshot_week", "sales_week", "eligible_min_sale_st_date"):
        out[col] = out[col].dt.date
    return out.rename(columns=columns).assign(
        限定売変を含む=scenario.include_promo, 同値連続を含む=scenario.include_flat
    )
