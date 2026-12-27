"""Phase 7B。評価断面・判定条件別に全体で学習し、表示には結果を渡す。"""

from dataclasses import dataclass
from itertools import combinations

import numpy as np
import pandas as pd
from sklearn.metrics import pairwise_distances

from ..data_logic import ITEM
from .classification import Scenario
from .medoids import evaluate
from .pattern_features import cluster_input, features
from .pattern_summary import select


@dataclass
class Result:
    items: pd.DataFrame
    profiles: pd.DataFrame
    diagnostics: pd.DataFrame
    correlation: pd.DataFrame
    candidates: pd.DataFrame
    selected_k: int
    status: str
    # 座標表示用に学習時の行順と距離をそのまま保持する。
    scaled: pd.DataFrame
    manhattan: np.ndarray

    def visible(self, filters, clusters=None):
        """共通条件内の数量シェアを固定し、画面④に渡せる行を返す。"""
        view = select(self.items, filters)
        return (
            view if clusters is None else view.loc[view.cluster.isin(clusters)].copy()
        )


def _scale(x):
    corr = x.corr()
    info = x.describe(percentiles=[0.01, 0.25, 0.5, 0.75, 0.99]).T
    info["scale"] = np.nan
    info["clipped"] = 0
    z = pd.DataFrame(index=x.index)
    for col in x:
        v = x[col]
        info.loc[col, "unique"] = v.nunique()
        if v.nunique() < 2:
            info.loc[col, "decision"] = "定数"
            continue
        linked = next((c for c in z if abs(corr.loc[col, c]) >= 0.95), None)
        if linked:
            info.loc[col, "decision"] = "相関重複 " + linked
            continue
        scale = v.quantile(0.75) - v.quantile(0.25) or v.std(ddof=0)
        raw = (v - v.median()) / scale
        info.loc[col, "scale"] = scale
        info.loc[col, "clipped"] = raw.abs().gt(3).sum()
        info.loc[col, "decision"] = "使用"
        z[col] = raw.clip(-3, 3)
    return z, info, corr


def _profiles(items):
    g = items.groupby("cluster")
    p = g.agg(
        items=("weeks", "size"),
        plan_qty=("plan_qty", "sum"),
        avg_distance=("distance", "mean"),
        max_distance=("distance", "max"),
    )
    p["item_share"] = p["items"] / len(items)
    p["plan_share"] = p.plan_qty / items.plan_qty.sum()
    cols = [
        "week_rate",
        "up_rate",
        "down_rate",
        "intent_run",
        "median_idx",
        "index_iqr",
        "launch_week_rate",
        "peak_week_rate",
        "initial_share",
        "later_share",
    ]
    p = p.join(g[cols].median())
    inputs = cluster_input(items)
    p = p.join(inputs.groupby(items.cluster.to_numpy()).median().add_prefix("feature_"))
    p["launch_observed"] = g.launch_week_rate.count()
    p["peak_observed"] = g.peak_week_rate.count()
    p["direction_balance"] = g.up_n.sum() - g.down_n.sum()
    p = p.join(items.loc[items.is_medoid].set_index("cluster")[ITEM])
    p["hint"] = "意思入れなし（除外理由を確認）"
    for key, row in p.drop(index="なし", errors="ignore").iterrows():
        direction = (
            "上方優勢"
            if row.direction_balance > 0
            else "下方優勢"
            if row.direction_balance < 0
            else "方向同程度"
        )
        timing = "時期比較不可"
        if pd.notna(row.launch_week_rate) and pd.notna(row.peak_week_rate):
            diff = row.launch_week_rate - row.peak_week_rate
            timing = (
                "初期の率が高い"
                if diff > 0
                else "ピーク周辺の率が高い"
                if diff < 0
                else "初期・ピーク同率"
            )
        p.loc[key, "hint"] = direction + " / " + timing
    return p.reset_index()


DEFAULT = Scenario()


def analyze(weekly, scenario=DEFAULT, **options):
    return fit(features(weekly, scenario), **options)


def fit(items, *, ks=range(2, 9), seed=42, restarts=6, min_items=None, chosen_k=None):
    """全事業・全シーズンを渡す。分類済みの items は select だけで絞り込む。"""
    if items.empty or not np.isclose(
        items.global_plan_share.sum(), 1, rtol=0, atol=1e-12
    ):
        raise ValueError("フィルター前の全体が必要です")
    if restarts < 2 or (min_items is not None and min_items < 1):
        raise ValueError("初期値は2通り以上、最小件数は1以上です")
    d = select(items).sort_values(ITEM).reset_index(drop=True)
    active = d.adjusted.gt(0)
    x = cluster_input(d).loc[active.to_numpy()].astype(float)
    if not np.isfinite(x.to_numpy()).all():
        raise ValueError("意思入れあり集約の特徴量に欠損または無限値があります")
    z, info, corr = _scale(x)
    n = len(x)
    floor = min_items if min_items is not None else max(2, int(np.ceil(0.03 * n)))
    distinct = len(z.drop_duplicates()) if z.shape[1] else int(n > 0)
    distance = (
        pairwise_distances(z, metric="manhattan") if distinct > 1 else np.zeros((n, n))
    )
    rows = []
    fits = {}
    for k in sorted(set(ks)):
        if not isinstance(k, (int, np.integer)) or not 2 <= k < n or k > distinct:
            continue
        centers, labels, stats = evaluate(distance, k, seed, restarts)
        # 方向・時期を説明し分けられるか。類似する群があれば自動選択を控える。
        med = z.groupby(labels).median().to_numpy()
        separation = min(np.max(abs(a - b)) for a, b in combinations(med, 2))
        rows.append(
            dict(
                **stats,
                separation=separation,
                minimum=floor,
                eligible=stats["min_items"] >= floor and separation >= 0.25,
            )
        )
        fits[k] = (centers, labels)
    table = pd.DataFrame(
        rows,
        columns=[
            "k",
            "loss",
            "min_items",
            "silhouette",
            "stability",
            "separation",
            "minimum",
            "eligible",
        ],
    )
    status = "候補なし" if n else "意思入れあり集約なし"
    k = int(n > 0)
    if chosen_k is not None:
        if chosen_k not in fits:
            raise ValueError("評価済みの候補から選択してください")
        k = chosen_k
        status = "手動指定"
    elif rows:
        valid = table.loc[table.eligible]
        if not valid.empty:
            shortlist = valid.loc[valid.silhouette >= valid.silhouette.max() - 0.02]
            k = int(
                shortlist.sort_values(["stability", "k"], ascending=[False, True])
                .iloc[0]
                .k
            )
            status = "自動候補"
        else:
            status = "件数または特徴差が不足・分割保留"
    table["selected"] = table.k.eq(k)
    d["cluster"] = "なし"
    d["is_medoid"] = False
    d["distance"] = np.nan
    if n:
        centers, labels = (
            fits[k]
            if k > 1
            else (np.array([distance.sum(axis=1).argmin()]), np.zeros(n, dtype=int))
        )
        d.loc[active, "cluster"] = [f"C{i + 1:02}" for i in labels]
        d.loc[d.index[active][centers], "is_medoid"] = True
        d.loc[active, "distance"] = distance[np.arange(n), centers[labels]]
    return Result(d, _profiles(d), info, corr, table, k, status, z, distance)
