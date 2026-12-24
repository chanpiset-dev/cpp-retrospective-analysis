"""図6a・12a/d/e。比較母集団の確定後にカテゴリを選ぶ。"""

from report.cpp_report import core_category as report

from ..data_logic import ITEM
from .metrics import category_details

KEY = ["yrssn", "dept_cd_name", "core_category"]


def totals(rows, dims):
    result = report.aggregate(rows, dims)
    result["down_share"] = report.ratio(result.down_n, result.adjusted)
    return result


def product_data(target, peers):
    """図12eの他カテゴリはUT・カテゴリフィルター適用前に計算する。"""
    ref = category_details(peers)
    visible = ref.merge(target[KEY].drop_duplicates(), on=KEY, validate="many_to_one")
    full = visible[visible.period_id.eq(0)]
    points = totals(full, KEY)
    gaps = peer_comparison(full)
    return points, visible, gaps


def peer_comparison(full):
    """同じ事業・季・部門に比較相手がいる行だけを、対象側の週数で加重。"""
    valid = full.loc[full.gap_pt.notna()].copy()
    valid["peer_weighted"] = valid.peer_rate * valid.weeks
    g = valid.groupby(KEY, as_index=False).agg(
        comparable_bu=("bu_cd", "size"),
        comparable_weeks=("weeks", "sum"),
        target_n=("adjusted", "sum"),
        weighted=("peer_weighted", "sum"),
    )
    g["target_rate"] = g.target_n / g.comparable_weeks
    g["other_rate"] = g.weighted / g.comparable_weeks
    g["gap_pt"] = 100 * (g.target_rate - g.other_rate)
    return (
        full[KEY]
        .drop_duplicates()
        .merge(g.drop(columns=["target_n", "weighted"]), how="left", on=KEY)
    )


def scale_for(raw, businesses):
    # 選択事業内で全季共通。カテゴリを絞っても点の面積を変えない。
    qty = raw.loc[raw.bu_cd.isin(businesses)].groupby(KEY).sls_qty.sum()
    return max(1, float(qty.max()))


def focus(x, key):
    season, dept, category = key
    return x.loc[
        x.yrssn.eq(season) & x.dept_cd_name.eq(dept) & x.core_category.eq(category)
    ]


def item_list(x):
    g = x.groupby(
        ITEM + ["bu_name", "dept_cd_name", "core_category"], as_index=False
    ).agg(
        plan_qty=("sls_qty", "sum"),
        weeks=("sales_week", "size"),
        adjusted=("is_adjusted_scenario", "sum"),
        up_n=("up", "sum"),
        down_n=("down", "sum"),
    )
    g["week_rate"] = g.adjusted / g.weeks
    for side in ("up", "down"):
        g[side + "_share"] = report.ratio(g[side + "_n"], g.adjusted)
    return g.sort_values("plan_qty", ascending=False).reset_index(drop=True)
