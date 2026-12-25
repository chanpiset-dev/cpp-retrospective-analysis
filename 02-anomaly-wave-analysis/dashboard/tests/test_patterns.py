from itertools import product

import numpy as np
import pandas as pd
import pytest
from dashboard.data_logic import ITEM, Filters, prepare
from dashboard.logic.classification import Scenario, classify
from dashboard.logic.drilldown import choices
from dashboard.logic.metrics import summary
from dashboard.logic.pattern_features import cluster_input, features
from dashboard.logic.pattern_rules import PATTERNS, quiet_candidates
from dashboard.logic.pattern_summary import compare, select, summarize
from dashboard.sample.dummy_data import synthetic
from dashboard.sample.pattern_cases import pattern_cases
from report.cpp_report.dummy_data import derive


@pytest.fixture(scope="module")
def raw():
    return pattern_cases()


def test_matrix(raw):
    d = features(prepare(raw))
    assert tuple(d.pattern) == PATTERNS
    assert d.iloc[0].up_n == 2 and d.iloc[5].down_n == 2
    assert (
        d.iloc[-1][["median_idx", "index_iqr", "up_share", "concentration"]]
        .isna()
        .all()
    )
    assert d.iloc[-1].clean_run == 12
    assert (
        len(
            quiet_candidates(
                d, min_qty=160, min_run=12, min_normal_share=1, max_adjusted_rate=0
            )
        )
        == 1
    )
    assert cluster_input(d).index.names == ITEM
    assert set(cluster_input(d)) == {
        "up_rate",
        "down_rate",
        "continuity",
        "timing",
        "magnitude",
        "dispersion",
    }


@pytest.mark.parametrize("promo,flat", list(product([False, True], repeat=2)))
def test_reference(promo, flat):
    x = prepare(synthetic(3))
    s = Scenario(promo, flat)
    d = features(x, s)
    for i, p in enumerate(["", "launch_", "peak_"]):
        ref = summary(classify(x, s), i)
        for col in ["weeks", "adjusted", "up_n", "down_n"]:
            assert d[p + col].sum() == ref[col]
        assert d[p + "adjusted"].sum() / d[p + "weeks"].sum() == pytest.approx(
            ref["week_rate"]
        )
    assert d.plan_qty.sum() == pytest.approx(x.sls_qty.sum())
    assert np.allclose(d.filter(regex="^excluded_").sum(axis=1) + d.week_rate, 1)
    t = summarize(compare(features(x), d), transition=True)
    assert t["items"].sum() == len(d)
    assert t.plan_qty_share.sum() == pytest.approx(1)


def test_overlap(raw):
    x = raw.iloc[:5].copy()
    x["sls_qty"] = [0, 10, 20, 20, 10]
    x["adjst_val"] = [1, 2, 2, 2, 0.9]
    x["prom_perd"] = [0, 1, 1, 1, 0]
    w = prepare(derive(x))
    std = features(w)
    assert std.iloc[0].overlap_weeks == 4
    assert std.iloc[0].peak_weeks == 5
    assert std.iloc[0].excluded_flat_share == std.iloc[0].is_promo_share == 0.6
    assert std.iloc[0].excluded_zero_share == 0.2
    for s in [Scenario(True, False), Scenario(False, True), Scenario()]:
        assert not compare(std, features(w, s)).changed.any()
    change = compare(std, features(w, Scenario(True, True))).iloc[0]
    assert change.changed and change.pattern == "上方のみ × 混在"
    assert change.rate_delta == pytest.approx(0.6)


def test_gap_and_missing(raw):
    x = raw.iloc[[5, 6, 8]].copy()
    x["adjst_val"] = [0.9, 1.1, 1e8]
    d = features(prepare(derive(x)))
    r = d.iloc[0]
    assert r.launch_direction == "対象なし" and pd.isna(r.launch_week_rate)
    assert r.intent_run == 2 and r.median_idx == 1.1
    assert np.isfinite(cluster_input(d).values).all()
    with pytest.raises(ValueError):
        prepare(x.assign(adjst_val=np.nan))


def test_scope(raw):
    d = features(
        prepare(
            pd.concat(
                [
                    raw.assign(bu_cd=b, bu_name=b, yrssn=s, sls_qty=raw.sls_qty * k)
                    for b, k in [("X", 1), ("Y", 2)]
                    for s in ["A", "B"]
                ]
            )
        )
    )
    f = Filters(businesses=("X", "Y"), seasons=("A",))
    view = select(d, f)
    assert len(choices(view)) == 32
    assert view.global_plan_share.sum() == pytest.approx(0.5)
    assert view.selected_plan_share.sum() == pytest.approx(1)
    for dims in [(), ("bu_cd",), ("yrssn",), ("bu_cd", "yrssn")]:
        t = summarize(d, f, dims)
        assert t["items"].sum() == 32 and t.global_items.eq(64).all()
        assert t.global_plan_share.sum() == pytest.approx(0.5)
        assert t.plan_qty_share.sum() == pytest.approx(2 if "bu_cd" in dims else 1)
    assert summarize(d, Filters(seasons=())).empty


def test_nullable_and_partial_population(raw):
    x = prepare(raw.convert_dtypes())
    d = features(x)
    with pytest.raises(ValueError):
        compare(d, d.iloc[1:])
    with pytest.raises(ValueError):
        select(pd.concat([d.iloc[:1], features(x, Scenario(True)).iloc[1:]]))
    assert select(d, Filters(categories=("不存在",))).empty
    assert d.iloc[-1].week_rate == 0
