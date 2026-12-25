"""画面⑤の全体計算と表示用集計。学習済みの分類を固定する。"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import pairwise_distances

from ..data_logic import ITEM, Filters
from .classification import Scenario, classify
from .pattern_clusters import _scale
from .pattern_features import cluster_input, features
from .pattern_rules import quiet_candidates
from .pattern_summary import select

ALL = Filters()
MODES = ("pattern", "cluster")
AXES = ("week_rate", "affected_share", "plan_share", "median_abs_gap", "median_run")


def _rule_centers(d):
    """全体で標準化し、ルール群ごとに意思入れあり集約のMedoidを固定。"""
    active = d.loc[d.adjusted.gt(0)]
    z, _, _ = _scale(cluster_input(active).astype(float))
    z.index = active.index
    d["rule_medoid"] = False
    d["rule_distance"] = np.nan
    for ids in active.groupby("pattern").groups.values():
        dist = (
            pairwise_distances(z.loc[ids], metric="manhattan")
            if z.shape[1]
            else np.zeros((len(ids), len(ids)))
        )
        j = dist.sum(axis=1).argmin()
        d.loc[ids[j], "rule_medoid"] = True
        d.loc[ids, "rule_distance"] = dist[:, j]


@dataclass
class Population:
    items: pd.DataFrame
    adjusted: pd.DataFrame

    def view(self, filters=ALL, mode="cluster"):
        if mode not in MODES:
            raise ValueError("pattern または cluster を指定してください")
        d = select(self.items, filters)
        d["group"] = d[mode]
        d["representative"] = d.is_medoid if mode == "cluster" else d.rule_medoid
        d["gap"] = d.distance if mode == "cluster" else d.rule_distance
        a = self.adjusted.merge(d[ITEM + ["group"]], on=ITEM, validate="many_to_one")
        return View(d, a)


def build(weekly, result):
    """全週と7B結果を照合。断面・判定設定ごとに一度呼ぶ。"""
    d = select(result.items).sort_values(ITEM).reset_index(drop=True)
    first = d.iloc[0]
    s = Scenario(bool(first.include_promo), bool(first.include_flat))
    expected = features(weekly, s).sort_values(ITEM).reset_index(drop=True)
    if not expected.equals(d[expected.columns]):
        raise ValueError("週次データと分類結果の母集団・特徴量が一致しません")
    w = classify(weekly, s)
    a = w.loc[w.is_adjusted_scenario, ITEM + ["sales_week", "adjst_val"]].copy()
    a["adjst_val"] = a.adjst_val.astype(float)
    a["abs_gap"] = (a.adjst_val - 1).abs()
    extreme = a.sort_values(
        ["abs_gap", "sales_week"], ascending=[False, True]
    ).drop_duplicates(ITEM)
    d = d.merge(extreme, on=ITEM, how="left", validate="one_to_one").rename(
        columns={
            "sales_week": "extreme_week",
            "adjst_val": "extreme_index",
            "abs_gap": "max_abs_gap",
        }
    )
    _rule_centers(d)
    return Population(d, a)


def _priority(p):
    # 同一表示範囲の他群が全軸で同等以上かつ1軸以上で上回るか。
    valid = p[list(AXES)].dropna()
    for col in AXES:
        p[col + "_rank"] = valid[col].rank(method="min", ascending=False)
    p["dominated_by"] = pd.Series(index=p.index, dtype="string")
    for key, row in valid.iterrows():
        better = valid.ge(row).all(axis=1) & valid.gt(row).any(axis=1)
        p.loc[key, "dominated_by"] = " / ".join(valid.index[better])
    p["frontier"] = p.dominated_by.eq("")


@dataclass
class View:
    items: pd.DataFrame
    adjusted: pd.DataFrame

    def impact(self, min_count=5):
        d = self.items
        g = d.groupby("group", observed=True)
        p = g.agg(
            items=("weeks", "size"),
            plan_qty=("plan_qty", "sum"),
            median_run=("intent_run", "median"),
            max_run=("intent_run", "max"),
        )
        p["base_items"] = len(d)
        p["base_qty"] = d.plan_qty.sum()
        p["item_share"] = p["items"] / len(d)
        p["plan_share"] = p.plan_qty / p.base_qty
        p["small"] = p["items"].lt(min_count)
        for prefix in ("", "launch_", "peak_"):
            for col in ("weeks", "adjusted", "up_n", "down_n"):
                p[prefix + col] = g[prefix + col].sum()
            weeks = p[prefix + "weeks"].replace(0, np.nan)
            count = p[prefix + "adjusted"]
            p[prefix + "week_rate"] = count / weeks
            for direction in ("up", "down"):
                p[prefix + direction + "_share"] = p[
                    prefix + direction + "_n"
                ] / count.replace(0, np.nan)
        p["affected_items"] = d.adjusted.gt(0).groupby(d.group).sum()
        p["affected_share"] = p.affected_items / len(d)
        p["affected_rate"] = p.affected_items / p["items"]
        a = self.adjusted.groupby("group", observed=True)
        p["median_idx"] = a.adjst_val.median()
        p["index_iqr"] = a.adjst_val.quantile(0.75) - a.adjst_val.quantile(0.25)
        p["median_abs_gap"] = a.abs_gap.median()
        _priority(p)
        return p.reset_index()

    def attributes(self, dims, min_count=5):
        """表示母集団で観測された属性組合せのみ展開。UTは対象なしも明示。"""
        dims = list(dims)
        if not dims or not set(dims) <= {
            "bu_cd",
            "yrssn",
            "dept_cd_name",
            "core_category",
            "is_ut",
        }:
            raise ValueError("比較する商品属性を指定してください")
        d = self.items
        attrs = d[dims].drop_duplicates()
        if "is_ut" in dims:
            rest = [c for c in dims if c != "is_ut"]
            scope = (
                d[rest].drop_duplicates()
                if rest
                else pd.DataFrame(index=range(int(bool(len(d)))))
            )
            attrs = scope.merge(pd.DataFrame({"is_ut": [True, False]}), how="cross")
        groups = d.groupby("group", observed=True).size().reset_index(name="group_n")
        table = groups.merge(attrs, how="cross")
        for keys, name in [(dims, "attr_n"), (["group", *dims], "cell_n")]:
            counts = d.groupby(keys, observed=True).size().reset_index(name=name)
            table = table.merge(counts, on=keys, how="left")
            table[name] = table[name].fillna(0).astype(int)
        table["base_n"] = len(d)
        table["available"] = table.attr_n.gt(0)
        table["small"] = table.available & table[["cell_n", "attr_n", "group_n"]].min(
            axis=1
        ).lt(min_count)
        table["base_share"] = (table.attr_n / len(d)).where(table.available)
        table["group_share"] = (table.cell_n / table.group_n).where(table.available)
        table["lift"] = table.group_share / table.base_share
        return table

    def screen(
        self,
        *,
        min_qty,
        min_run=4,
        min_normal_share=0.8,
        max_adjusted_rate=0.1,
        min_excluded_share=0.5,
    ):
        if not 0 < min_excluded_share <= 1:
            raise ValueError("除外率の閾値を確認してください")
        d = self.items.copy()
        quiet = quiet_candidates(
            d,
            min_qty=min_qty,
            min_run=min_run,
            min_normal_share=min_normal_share,
            max_adjusted_rate=max_adjusted_rate,
        )
        d["none"] = d.adjusted.eq(0)
        d["rare"] = ~d["none"] & d.week_rate.le(max_adjusted_rate)
        d["stable_high_qty"] = d.index.isin(quiet.index)
        d["exclusion_share"] = d.excluded_promo_share + d.excluded_flat_share
        d["many_exclusions"] = d.exclusion_share.ge(min_excluded_share)
        return d

    def interviews(self, top=1):
        """候補理由ごとに1行。同一品番の複数理由を保持する。"""
        if not isinstance(top, int) or top < 1:
            raise ValueError("候補件数は正の整数です")
        d = self.items
        rows = [d.loc[d.representative].assign(reason="代表")]
        for _, group in d.groupby("group", observed=True):
            if not group.representative.any() and group.gap.notna().any():
                rows.append(group.nsmallest(1, "gap").assign(reason="選択内の近似例"))
            for col, label in [
                ("plan_qty", "計画数量大"),
                ("week_rate", "高頻度"),
                ("max_abs_gap", "指数乖離大"),
                ("gap", "代表から遠い"),
            ]:
                chosen = group.loc[group[col].gt(0)].nlargest(top, col)
                rows.append(chosen.assign(reason=label))
        return pd.concat(rows, ignore_index=True)
