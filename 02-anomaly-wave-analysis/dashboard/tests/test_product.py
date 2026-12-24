"""図12a・12d・12e の重み、表示条件と集約キーの検証。"""

import pandas as pd
import pytest
from dashboard.components.product_charts import bubbles
from dashboard.data_logic import ITEM, Filters, populations, prepare
from dashboard.logic.classification import Scenario, classify
from dashboard.logic.metrics import summary
from dashboard.logic.product import (
    KEY,
    focus,
    item_list,
    product_data,
    scale_for,
    totals,
)
from dashboard.sample.dummy_data import synthetic


@pytest.fixture(scope="module")
def weekly():
    return prepare(synthetic(12))


@pytest.mark.parametrize(
    "scenario",
    [Scenario(), Scenario(True), Scenario(False, True), Scenario(True, True)],
)
def test_totals_and_filtered_peers(weekly, scenario):
    x = classify(weekly, scenario)
    target, peers = populations(x, Filters(ut=True))
    points, rows, gaps = product_data(target, peers)
    assert set(points.yrssn) == {"26Su"} and set(points.core_category) == {"UT"}
    assert points["items"].sum() == target.groupby(ITEM).ngroups
    assert points.weeks.sum() == len(target)
    assert points.adjusted.sum() == target.is_adjusted_scenario.sum()
    assert gaps.other_rate.notna().any()
    for key in points[KEY].itertuples(index=False, name=None):
        selected = focus(x, key)
        items = item_list(selected)
        assert len(items) == selected.groupby(ITEM).ngroups
        assert items.adjusted.sum() == selected.is_adjusted_scenario.sum()
        for r in totals(focus(rows, key), ["period_id"]).itertuples():
            m = summary(selected, r.period_id)
            assert m["week_rate"] == r.week_rate and m["item_rate"] == r.item_rate


def test_unequal_weights_and_absent_peers():
    # 事業A 2週で+50pt、B 6週で−50pt、C は他カテゴリなし。差は−25pt。
    rows = []
    for bu, cat, n, a in [
        ("A", "UT", 2, 1),
        ("A", "CUT", 4, 0),
        ("B", "UT", 6, 0),
        ("B", "他", 2, 1),
        ("C", "UT", 10, 10),
    ]:
        for w in range(n):
            rows.append(
                {
                    "bu_cd": bu,
                    "bu_name": bu,
                    "yrssn": "季",
                    "dept_cd_name": "12",
                    "core_category": cat,
                    "sls_sum_id": cat,
                    "sales_week": w,
                    "is_launch": w < 4,
                    "is_near_peak": w <= 2,
                    "sls_qty": 1,
                    "is_adjusted_scenario": w < a,
                    "up": w < a,
                    "down": False,
                }
            )
    x = pd.DataFrame(rows)
    ut = x[x.core_category.eq("UT")]
    _, _, g = product_data(ut, x)
    r = g.iloc[0]
    assert (r.comparable_bu, r.comparable_weeks) == (2, 8)
    assert r.target_rate == 0.125 and r.other_rate == 0.375 and r.gap_pt == -25
    assert product_data(ut, ut)[2].gap_pt.isna().all()
    # 非UTについても、そのカテゴリ以外が比較相手。
    assert focus(product_data(x, x)[2], ("季", "12", "CUT")).gap_pt.item() == -50


def test_scale_lines_and_small_groups(weekly):
    x = classify(weekly)
    for codes in [list(x.bu_cd.unique()), [x.bu_cd.iloc[0]]]:
        selected = x[x.bu_cd.isin(codes)]
        points, _, _ = product_data(selected, selected)
        scale = scale_for(x, codes)
        assert scale == pytest.approx(points.plan_qty.max())
        for _, g in points.groupby("yrssn"):
            fig = bubbles(g, "test", scale, sorted(x.dept_cd_name.unique()), None, 1)
            assert sum(len(t.x) for t in fig.data) == len(g)
            assert all(
                t.marker.sizemode == "area" and t.marker.sizeref == 2 * scale / 48**2
                for t in fig.data
            )
            assert fig.layout.shapes[0].x0 == g.adjusted_items.sum() / g["items"].sum()
            assert fig.layout.shapes[1].y0 == g.adjusted.sum() / g.weeks.sum()
