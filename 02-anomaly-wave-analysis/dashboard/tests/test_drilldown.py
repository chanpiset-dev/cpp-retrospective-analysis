from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from dashboard.components.drilldown_charts import LAYERS, waveform
from dashboard.data_logic import ITEM, prepare
from dashboard.logic.classification import FLAT, Scenario, classify
from dashboard.logic.drilldown import (
    axis_mode,
    choices,
    export_frame,
    spans,
    symlog,
    weekly,
)
from dashboard.sample.dummy_data import demo_cases
from streamlit.testing.v1 import AppTest


@pytest.fixture(scope="module")
def sample():
    data = demo_cases()
    return prepare(data[data.sls_sum_id.str.startswith("DEMO-")])


@pytest.mark.parametrize(
    "promo,flat,added",
    [(False, False, 0), (True, False, 2), (False, True, 6), (True, True, 9)],
)
def test_reasons_and_export(sample, promo, flat, added):
    rule = Scenario(promo, flat)
    x = classify(sample, rule)
    d = weekly(x, next(k for k in choices(x) if k[-1] == "DEMO-EXTREME"))
    assert len(d) == 26 and d.added.sum() == added
    assert d.is_adjusted.sum() == 8 and d.is_adjusted_scenario.sum() == 8 + added
    assert d.is_peak_week.sum() == 2
    assert len(list(spans(d, d.is_near_peak))) == 2
    assert d.weeks_from_peak.iloc[11] == 3
    assert d.observed_run_length.iloc[12] == 3 and d.reason.iloc[12] == FLAT
    csv = export_frame(d, rule)
    assert csv["意思入れ指数"].max() == 1250
    assert not any("補正前" in c for c in csv)
    assert csv["追加あり"].sum() == added


def test_period_boundary_preserves_source(sample):
    raw = sample[sample.sls_sum_id.eq("DEMO-PEAK")].copy()
    raw.loc[raw.index[-1], "adjst_val"] = 1.6
    raw.loc[raw.index[-1], ["reason", "is_adjusted"]] = [FLAT, False]
    x = classify(prepare(raw))
    d = weekly(x, next(iter(choices(x))))
    assert d.iloc[-1].observed_run_length == 1
    assert d.iloc[-1].reason_scenario == FLAT


def test_item_identity_and_layer_controls(sample):
    d = classify(sample)
    other = d.assign(bu_cd="99", bu_name="別事業")
    both = pd.concat([d, other], ignore_index=True)
    assert len(choices(both)) == 4
    part = weekly(both, next(iter(choices(both))))
    assert part[ITEM].drop_duplicates().shape[0] == 1
    fig = waveform(part, "線形", [])
    assert len(fig.data) == 2 and not fig.layout.shapes
    marks = waveform(part, "対称対数", LAYERS)
    assert len(next(t for t in marks.data if t.name == "計画ピーク週").x) == 2
    assert len(marks.data[1].customdata) == 26
    assert np.allclose(marks.data[1].customdata, part.adjst_val)
    gap = waveform(part.drop(index=4), "線形", [])
    assert np.isnan(gap.data[1].y[4])


@pytest.mark.parametrize(
    "values,axis,expected",
    [
        ([1, 5], "自動", "線形"),
        ([1, 5.1], "自動", "対称対数"),
        ([1, 1250], "線形", "線形"),
        ([0.8, 1250], "対数", "対数"),
        ([0, 2], "対数", "対称対数"),
        ([-2, 1], "対数", "対称対数"),
    ],
)
def test_axis(values, axis, expected):
    assert axis_mode(pd.Series(values), axis) == expected
    t = symlog([-10, -1, 0, 0.5, 1, 10, 100])
    assert np.isfinite(t).all() and (np.diff(t) > 0).all()
    assert t[-1] - t[-2] == pytest.approx(1)


def test_navigation(monkeypatch):
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    monkeypatch.setenv("CPP_DEMO_CASES", "1")
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20
    )
    app.session_state["page"] = "個別集約分析"
    app.session_state["drill_key"] = (
        pd.Timestamp("2025-08-25"),
        "01",
        "26Su",
        "DEMO-EXTREME",
    )
    app.run()
    assert not app.exception and len(app.get("plotly_chart")) == 1
    app.radio(key="drill_axis").set_value("線形").run()
    assert not app.exception and len(app.dataframe[0].value) == 26
    app.multiselect(key="filter_season").set_value(["26Sp"]).run()
    assert not app.exception and len(app.get("plotly_chart")) == 0


def test_png_title(sample):
    from html import unescape

    from dashboard.views.drilldown import chart_title

    row = sample.iloc[0].copy()
    row["core_category"] = "A&B <試験>" + "長い商品属性" * 10
    title = chart_title(row, "対数")
    assert title.count("<br>") >= 2
    assert "A&amp;B &lt;試験&gt;" in title
    plain = unescape(title.replace("<br>", ""))
    for value in (
        row.sls_sum_id,
        row.bu_name,
        row.yrssn,
        row.dept_cd_name,
        row.core_category,
        "対数",
    ):
        assert value in plain
