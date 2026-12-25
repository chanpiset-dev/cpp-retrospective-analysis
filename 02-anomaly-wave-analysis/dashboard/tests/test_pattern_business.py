from itertools import product

import numpy as np
import pandas as pd
import pytest
from dashboard.data_logic import Filters, prepare
from dashboard.logic.classification import Scenario, classify
from dashboard.logic.drilldown import choices
from dashboard.logic.metrics import summary
from dashboard.logic.pattern_business import AXES, _priority, build
from dashboard.logic.pattern_clusters import analyze
from dashboard.sample.dummy_data import synthetic
from dashboard.sample.pattern_cases import pattern_cases


@pytest.fixture(scope="module")
def cases():
    x = prepare(pattern_cases())
    return build(x, analyze(x))


@pytest.mark.parametrize("promo,flat", list(product([True, False], repeat=2)))
def test_totals(promo, flat):
    w = prepare(synthetic(3).convert_dtypes())
    s = Scenario(promo, flat)
    pop = build(w, analyze(w, s, ks=[2, 3], restarts=2))
    f = Filters(businesses=("01", "03"), seasons=("26Sp", "26Su"))
    base = classify(w.loc[w.bu_cd.isin(f.businesses)], s)
    for mode in ["pattern", "cluster"]:
        v = pop.view(f, mode)
        p = v.impact()
        assert p["items"].sum() == len(choices(v.items)) == 12
        assert p.plan_share.sum() == pytest.approx(1)
        assert p.plan_qty.sum() == pytest.approx(base.sls_qty.sum())
        for i, prefix in enumerate(["", "launch_", "peak_"]):
            ref = summary(base, i)
            for col in ["weeks", "adjusted", "up_n", "down_n"]:
                assert p[prefix + col].sum() == ref[col]
        for dims in [
            ("bu_cd",),
            ("yrssn",),
            ("bu_cd", "yrssn"),
            ("dept_cd_name",),
            ("core_category",),
            ("yrssn", "is_ut"),
        ]:
            t = v.attributes(dims)
            assert t.cell_n.sum() == 12
            assert np.allclose(t.groupby("group").group_share.sum(), 1)
        for row in p.itertuples():
            a = v.adjusted.loc[v.adjusted.group.eq(row.group), "adjst_val"]
            if len(a):
                assert row.median_idx == pytest.approx(a.median())
                assert row.index_iqr == pytest.approx(
                    a.quantile(0.75) - a.quantile(0.25)
                )
            else:
                assert pd.isna(row.frontier) and pd.isna(row.up_share)


def test_lift_and_no_data(cases):
    v = cases.view(mode="pattern")
    v.items["is_ut"] = v.items.index < 4
    t = v.attributes(["is_ut"])
    assert t.loc[t.is_ut, "lift"].max() == 4
    assert t.loc[t.is_ut, "lift"].min() == 0
    assert t.small.all()
    v.items["is_ut"] = False
    t = v.attributes(["is_ut"])
    assert t.loc[t.is_ut, ["base_share", "group_share", "lift"]].isna().all().all()
    empty = cases.view(Filters(seasons=()))
    assert (
        empty.impact().empty
        and empty.attributes(["is_ut"]).empty
        and empty.interviews().empty
    )


def test_no_intent_and_thresholds(cases):
    v = cases.view(mode="pattern")
    d = v.screen(min_qty=160)
    assert d["none"].sum() == 1 and d.stable_high_qty.sum() == 5
    assert (d.rare & d.stable_high_qty).sum() == 4
    assert v.screen(min_qty=160, max_adjusted_rate=0).stable_high_qty.sum() == 1
    assert not (d["none"] & d.rare).any()
    assert not v.screen(min_qty=161).stable_high_qty.any()
    assert d.rule_medoid.sum() == 15
    assert d.loc[d.rule_medoid, "gap"].eq(0).all()
    assert v.interviews().query("adjusted==0").reason.tolist() == ["計画数量大"]


def test_representatives(cases):
    v = cases.view()
    candidates = v.interviews()
    assert len(candidates.query("reason=='代表'")) == v.items.is_medoid.sum()
    assert candidates.query("reason=='代表から遠い'").gap.gt(0).all()
    v.items = v.items[~v.items.is_medoid]
    t = v.interviews()
    assert not t.reason.eq("代表").any() and t.reason.eq("選択内の近似例").any()


def test_frontier():
    p = pd.DataFrame(
        [[2] * 5, [1] * 5, [3, 1, 1, 1, 1], [np.nan] * 5],
        columns=AXES,
        index=list("abcd"),
    )
    _priority(p)
    assert p.frontier.tolist()[:3] == [True, False, True]
    assert p.loc["b", "dominated_by"] == "a / c" and pd.isna(p.loc["d", "frontier"])


def test_all_quiet_and_inconsistent_input():
    x = prepare(pattern_cases().iloc[-12:])
    r = analyze(x)
    v = build(x, r).view()
    assert v.items.rule_distance.isna().all()
    assert v.impact().median_idx.isna().all()
    with pytest.raises(ValueError):
        build(x.assign(sls_qty=x.sls_qty * 2), r)


def test_promos_and_extreme_index():
    from report.cpp_report.dummy_data import derive

    raw = pattern_cases().iloc[:12].copy()
    raw["adjst_val"] = [1.2, 1.2, 1.2, 2, 3, 4, 1000, 1, 1, 1, 1, 1]
    raw["prom_perd"] = [1] * 6 + [0] * 6
    x = prepare(derive(raw))
    for s, expected in [
        (Scenario(), 0.5),
        (Scenario(True, False), 0.25),
        (Scenario(False, True), 0.5),
        (Scenario(True, True), 0),
    ]:
        v = build(x, analyze(x, s)).view()
        row = v.screen(min_qty=1).iloc[0]
        assert row.exclusion_share == expected
        assert row.many_exclusions == (expected >= 0.5)
        assert row.extreme_index == 1000 and row.extreme_week == x.sales_week.iloc[6]
