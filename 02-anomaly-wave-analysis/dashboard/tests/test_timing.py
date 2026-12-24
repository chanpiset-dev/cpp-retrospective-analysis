"""標準時は既存レポートと突合し、感度分析時は独立に週数を確認する。"""

from itertools import product
from pathlib import Path

import numpy as np
import pytest
from dashboard.data_logic import ITEM, prepare
from dashboard.logic.classification import Scenario, classify
from dashboard.logic.timing import AXES, REASONS, additions, compare
from dashboard.sample.dummy_data import synthetic
from report.cpp_report.dummy_data import launch_weeks, peak_statistics
from streamlit.testing.v1 import AppTest


@pytest.fixture(scope="module")
def data():
    return prepare(synthetic(10))


@pytest.mark.parametrize("promo,flat", list(product([False, True], repeat=2)))
def test_timing(data, promo, flat):
    x = classify(data, Scenario(promo, flat))
    periods, frames = compare(x)
    items, weeks = additions(x)
    assert periods.iloc[0].delta_adjusted == len(weeks) == items.added.sum()
    assert not items.duplicated(ITEM).any()
    old = set(map(tuple, x.loc[x.is_adjusted, ITEM].values))
    new = set(map(tuple, x.loc[x.is_adjusted_scenario, ITEM].values))
    assert set(map(tuple, items.loc[items.new_item, ITEM].values)) == new - old
    for name, d in frames.items():
        np.testing.assert_array_equal(d.weeks, x.groupby(AXES[name]).size())
        assert d.weeks.sum() == len(data)
        assert d.delta_adjusted.sum() == len(weeks)
        np.testing.assert_allclose(d.week_rate, d.adjusted / d.weeks)
        np.testing.assert_allclose(
            d.delta_week_rate, d.delta_adjusted / d.weeks, atol=1e-12
        )
        np.testing.assert_allclose(d[[r + "_share" for r in REASONS]].sum(axis=1), 1)
        np.testing.assert_allclose(d.up_n + d.down_n, d.adjusted)
        assert (
            d.loc[
                d.adjusted.eq(0),
                ["up_share", "down_share", "mean_idx", "median_idx", "weighted_idx"],
            ]
            .isna()
            .all()
            .all()
        )


def test_compare_existing_report(data):
    for _, g in data.groupby(["bu_cd", "yrssn"]):
        _, frames = compare(classify(g))
        for name, ref in zip(AXES, [launch_weeks(g), peak_statistics(g)]):
            d = frames[name]
            ref = ref.set_index(AXES[name]).sort_index()
            for metric, col in [
                ("mean_idx", "adjusted_mean"),
                ("median_idx", "adjusted_median"),
                ("weighted_idx", "adjusted_weighted"),
                ("plan_qty", "adjusted_plan_qty_sum"),
            ]:
                np.testing.assert_allclose(d[metric], ref[col], equal_nan=True)


def test_scenario_navigation(monkeypatch):
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    app.button(key="nav_2").click().run()
    app.toggle(key="t_flat").set_value(True).run()
    app.toggle(key="t_promo").set_value(True).run()
    app.radio(key="t_mode").set_value("計画数量・指数").run()
    assert len(app.get("plotly_chart")) == 4 and not app.exception
    app.radio(key="t_mode").set_value("判定区分").run()
    assert len(app.get("plotly_chart")) == 2 and not app.exception
    for n in (1, 3, 4, 2):
        app.button(key=f"nav_{n}").click().run()
        assert not app.exception and app.session_state["scenario"] == Scenario(
            True, True
        )
    assert app.toggle(key="t_flat").value and app.toggle(key="t_promo").value
    next(b for b in app.button if b.label == "標準判定に戻す").click().run()
    assert app.session_state["scenario"] == Scenario()


def test_empty_windows_and_zero_candidates(data):
    x = classify(data)
    sub = x.loc[(~x.is_launch) & (~x.is_near_peak) & (~x.is_adjusted)]
    periods, frames = compare(sub)
    assert periods.iloc[0].week_rate == 0
    assert periods.iloc[1:].week_rate.isna().all()
    for frame in frames.values():
        assert frame.up_share.isna().all()
        assert frame.median_idx.isna().all()
    items, weeks = additions(sub)
    assert items.empty and weeks.empty
