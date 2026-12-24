from itertools import product

import pandas as pd
import pytest
from dashboard.data_logic import Filters, populations, prepare
from dashboard.logic.classification import (
    FLAT,
    NORMAL,
    PROMO,
    YES,
    ZERO,
    Scenario,
    classify,
)
from dashboard.logic.metrics import by_period, category_details, period, summary
from dashboard.sample.dummy_data import synthetic
from pandas.testing import assert_frame_equal
from report.cpp_report.dummy_data import derive, period_counts


def fixture(
    indices, qty=None, promo=(), markdown=(), offsets=None, bu="01", category="UT"
):
    days = list(range(len(indices))) if offsets is None else offsets
    raw = pd.DataFrame(
        {
            "bu_cd": bu,
            "bu_name": "事業" + bu,
            "sls_sum_id": "共通ID",
            "yrssn": "季A",
            "dept_cd_name": "12",
            "core_category": category,
            "sales_week": pd.Timestamp("2026-01-05") + pd.to_timedelta(days, unit="W"),
            "snapshot_week": pd.Timestamp("2025-08-25"),
            "eligible_min_sale_st_date": pd.Timestamp("2026-01-14"),
            "adjst_val": indices,
            "sls_qty": qty or [1] * len(indices),
            "prom_perd": [int(i in promo) for i in range(len(indices))],
            "mkdn_rtio": [int(i in markdown) for i in range(len(indices))],
            "weeks_from_start": [d - 1 for d in days],
        }
    )
    return derive(raw)


@pytest.mark.parametrize("promo,flat", list(product([False, True], repeat=2)))
def test_scenarios(promo, flat):
    raw = fixture(
        [0.9, 1.1, 0.9001, 1.0999, 1.2, 1.2, 1.2, 0.7, 0.7, 0.7, 2],
        [1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1],
        promo=[2, 4, 6],
        markdown=[9, 10],
    )
    base = prepare(raw)
    x = classify(base, Scenario(promo, flat))
    assert x.reason_scenario.tolist() == [
        YES,
        YES,
        NORMAL,
        NORMAL,
        ZERO,
        YES if flat else FLAT,
        (YES if promo else PROMO) if flat else FLAT,
        YES if flat else FLAT,
        YES if flat else FLAT,
        (YES if promo else PROMO) if flat else FLAT,
        YES if promo else PROMO,
    ]
    assert x.down.iloc[0] and x.up.iloc[1]
    m = summary(x)
    assert m["weeks"] == 11 and m["items"] == 1
    assert m["adjusted"] == 2 + promo + 3 * flat + 2 * (promo and flat)
    assert m["up_n"] + m["down_n"] == m["adjusted"]
    assert m["week_rate"] == m["adjusted"] / 11
    assert x.added.sum() == m["adjusted"] - 2
    assert_frame_equal(classify(x), classify(base))
    assert "added" not in base


def test_gap_boundary_and_external_run():
    raw = fixture([0.8] * 4, offsets=[0, 1, 3, 4])
    raw.loc[0:1, "reason"] = FLAT
    raw.loc[0:1, "is_adjusted"] = False
    x = classify(prepare(raw))
    assert x.observed_run_length.tolist() == [2] * 4
    assert x.is_adjusted_scenario.tolist() == [False, False, True, True]
    assert classify(x, Scenario(include_flat=True)).is_adjusted_scenario.all()


def test_period_overlap_and_tied_peaks():
    x = classify(prepare(fixture([1, 0.8, 1, 0.9, 1, 1, 1], [2, 6, 1, 6, 1, 1, 1])))
    assert x.weeks_from_peak.tolist() == [-1, 0, 1, 0, 1, 2, 3]
    assert period(x, 1).weeks_from_start.tolist() == [0, 1, 2, 3]
    assert len(period(x, 2)) == 6 and len(x) == 7
    assert summary(x, 1)["adjusted"] == summary(x, 2)["adjusted"] == 2
    assert summary(x)["near_items"] == 1
    with pytest.raises(ValueError):
        period(x, 3)


def test_filters_denominators_and_plan_share():
    raw = pd.concat(
        [
            fixture([0.8, 1], [2, 4], category=" UT "),
            fixture([1] * 4, [1, 1, 1, 1], bu="02", category="CUT"),
        ]
    )
    x = classify(prepare(raw))
    m = summary(x)
    assert m["item_rate"] == 0.5 and m["items"] == 2
    assert m["week_rate"] == 1 / 6 and m["plan_share"] == 0.6
    assert m["median_idx"] == 0.8
    ut, peers = populations(x, Filters(ut=True))
    assert len(ut) == 2 and len(peers) == 6
    assert summary(ut)["week_rate"] == 0.5
    rest, _ = populations(x, Filters(businesses=("02",), ut=False))
    assert summary(rest)["week_rate"] == 0 and summary(rest)["up_share"] is None
    assert_frame_equal(rest, x.loc[x.bu_cd.eq("02")])
    empty, _ = populations(x, Filters(categories=()))
    assert summary(empty)["week_rate"] is None and by_period(empty).empty
    assert category_details(empty).empty


def test_same_department_peers():
    a = fixture([1.1, 1])
    b = fixture([1, 1], category="他").assign(sls_sum_id="別ID")
    x = classify(prepare(pd.concat([a, b])))
    target, peers = populations(x, Filters(categories=("UT",)))
    assert len(target) == 2
    d = category_details(peers)
    assert d.loc[d.core_category.eq("UT") & d.period_id.eq(0), "gap_pt"].item() == 50
    assert category_details(target).peer_rate.isna().all()


def test_synthetic_parity():
    raw = synthetic(n_per_group=8, seed=33)
    x = classify(prepare(raw.sample(frac=1, random_state=2)))
    assert not x.loc[x.yrssn.eq("26Sp"), "is_ut"].any()
    assert x.loc[x.yrssn.eq("26Su"), "is_ut"].any()
    expected = period_counts(raw)
    actual = pd.concat([by_period(x), by_period(x, ("yrssn",)).assign(bu_cd="99")])
    keys = ["bu_cd", "yrssn", "period_id"]
    cols = [
        "items",
        "adjusted_items",
        "weeks",
        "adjusted",
        "up_n",
        "down_n",
        "median_idx",
    ]

    def ordered(d):
        return d.set_index(keys)[cols].sort_index()

    assert_frame_equal(ordered(actual), ordered(expected), check_dtype=False)
    assert (
        classify(x, Scenario(include_promo=True))
        .is_adjusted_scenario.eq(x.is_adjusted | x.reason.eq(PROMO))
        .all()
    )


@pytest.mark.parametrize(
    "col,value",
    [
        ("reason", "不明"),
        ("is_adjusted", True),
        ("sls_qty", float("inf")),
        ("adjst_val", None),
        ("snapshot_week", None),
        ("weeks_from_peak", 88),
        ("weeks_from_start", 3),
        ("bu_cd", ""),
        ("is_peak_week", "False"),
    ],
)
def test_invalid_input(col, value):
    with pytest.raises(ValueError):
        prepare(fixture([1, 1]).assign(**{col: value}))


def test_validation_and_nullable_columns():
    raw = fixture([1, 1.1]).assign(core_category=None, prom_perd=None, mkdn_rtio=None)
    assert prepare(raw).core_category.eq("未設定").all()
    for bad in [
        raw.iloc[:0],
        raw.drop(columns="reason"),
        pd.concat([raw, raw]),
        raw.assign(dept_cd_name=["a", "b"]),
        raw.assign(sls_qty=0),
    ]:
        with pytest.raises(ValueError):
            prepare(bad)


def test_direction_display_does_not_change_denominator():
    from dashboard.logic.classification import direction_mask

    x = classify(prepare(fixture([0.9, 1, 1.1, 1])))
    assert direction_mask(x, "上方").sum() == 1
    assert direction_mask(x, "下方").sum() == 1
    assert direction_mask(x).sum() == 2
    assert summary(x)["up_share"] == 0.5 and summary(x)["weeks"] == 4


def test_reclassification_recomputes_peak_and_quantity_share():
    x = prepare(fixture([1, 1.1, 1], [1, 3, 2], promo=[1]))
    assert summary(classify(x))["near_items"] == 0
    m = summary(classify(x, Scenario(include_promo=True)))
    assert m["near_items"] == 1 and m["plan_share"] == 1 and m["adjusted"] == 1


def test_scenarios_against_independent_flags():
    raw = synthetic(12, seed=71)
    x = prepare(raw)
    for promo, flat in product([False, True], repeat=2):
        keep = raw.sls_qty.ne(0) & (raw.adjst_val.le(0.9) | raw.adjst_val.ge(1.1))
        if not promo:
            keep &= raw.prom_perd.le(0) & raw.mkdn_rtio.le(0)
        if not flat:
            keep &= raw.run_length.lt(3)
        keys = ["bu_cd", "yrssn", "sls_sum_id", "sales_week"]
        actual = classify(x, Scenario(promo, flat)).set_index(keys).is_adjusted_scenario
        expected = raw.assign(keep=keep).set_index(keys).keep
        assert actual.sort_index().equals(expected.sort_index())
