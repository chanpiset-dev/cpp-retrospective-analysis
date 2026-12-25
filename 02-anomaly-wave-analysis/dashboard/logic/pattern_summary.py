"""全体で生成した特徴量を表示範囲に集計する。"""

from ..data_logic import ITEM, Filters, populations

ALL = Filters()


def compare(standard, selected):
    base = standard.set_index(ITEM, verify_integrity=True)
    current = selected.set_index(ITEM, verify_integrity=True)
    if (
        not base.index.sort_values().equals(current.index.sort_values())
        or base[["include_flat", "include_promo"]].any().any()
    ):
        raise ValueError("標準判定と同一母集団が必要です")
    result = current.join(base[["pattern", "week_rate"]].add_prefix("standard_"))
    return result.assign(
        changed=result.pattern.ne(result.standard_pattern),
        rate_delta=result.week_rate - result.standard_week_rate,
    ).reset_index()


def select(items, filters=ALL):
    if (
        items.duplicated(ITEM).any()
        or len(
            items[["include_flat", "include_promo", "snapshot_week"]].drop_duplicates()
        )
        > 1
    ):
        raise ValueError("シナリオごとに1集約1行で指定してください")
    x, _ = populations(items, filters)
    x["selected_plan_share"] = x.plan_qty / x.plan_qty.sum()
    return x


def summarize(items, filters=ALL, dims=(), transition=False):
    """全体を渡す。空の結果は対象なし。パターン選択は集計後に行う。"""
    x = select(items, filters)
    keys = list(dims) + (["standard_pattern"] if transition else []) + ["pattern"]
    t = x.groupby(keys, observed=True, as_index=False).agg(
        items=("sls_sum_id", "size"), plan_qty=("plan_qty", "sum")
    )
    for col in ["items", "plan_qty"]:
        t["base_" + col] = (
            t.groupby(list(dims), observed=True)[col].transform("sum")
            if dims
            else t[col].sum()
        )
        t[col + "_share"] = t[col] / t["base_" + col]
    return t.assign(
        global_items=len(items),
        global_qty=items.plan_qty.sum(),
        global_item_share=t["items"] / len(items),
        global_plan_share=t.plan_qty / items.plan_qty.sum(),
    )
