from pathlib import Path

import numpy as np
import pytest
from dashboard.components.review_chart import comparison
from dashboard.data_logic import ITEM, prepare
from dashboard.logic.classification import classify
from dashboard.logic.drilldown import choices, weekly
from dashboard.logic.pattern_business import build
from dashboard.logic.pattern_clusters import analyze
from dashboard.logic.review import ALL, FLAGS, SORT, align, candidates, queue
from dashboard.sample.dummy_data import demo_cases
from dashboard.sample.pattern_cases import pattern_cases
from streamlit.testing.v1 import AppTest


@pytest.fixture(scope="module")
def items():
    w = prepare(pattern_cases())
    v = build(w, analyze(w)).view()
    return candidates(v, 2, {"min_qty": 1})


@pytest.mark.parametrize("order", list(SORT))
def test_queue(items, order):
    d = queue(items, ALL, ALL, ALL, order)
    assert len(d) == 16 and not d.duplicated(ITEM).any()
    vals = d[SORT[order]].dropna()
    assert (
        vals.is_monotonic_increasing
        if order == "代表に近い順"
        else vals.is_monotonic_decreasing
    )
    r = d.iloc[0]
    assert len(queue(d, r.pattern, r.cluster, ALL, order)) == 1


def test_reasons(items):
    for label, col in FLAGS.items():
        assert len(queue(items, ALL, ALL, label, "計画数量順")) == items[col].sum()
    assert len(queue(items, ALL, ALL, "代表", "計画数量順")) == items.is_medoid.sum()
    assert queue(items, ALL, "なし", "代表", "計画数量順").empty


def test_peak_comparison():
    raw = demo_cases()
    x = classify(prepare(raw[raw.sls_sum_id.str.startswith("DEMO-")]))
    parts = []
    for key in choices(x):
        w = weekly(x, key)
        peaks = w.loc[w.is_peak_week, "sales_week"].tolist()
        assert len(peaks) == 2
        for peak in peaks:
            d = align(w, peak)
            assert (
                d.relative.is_unique
                and d.loc[d.relative == 0, "sales_week"].item() == peak
            )
            assert d.normalized.max() == 1
        parts.append(d.drop(index=6))
    fig = comparison(parts, "対称対数", True, "計画ピーク週")
    assert len(fig.data) == 4
    assert np.isnan(fig.data[0].y[6])
    assert max(np.nanmax(fig.data[i].customdata) for i in [1, 3]) == 1250


def test_walk(monkeypatch):
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=45
    )
    app.session_state["page"] = "個別集約分析"
    app.run()
    assert not app.exception
    first = app.session_state["drill_key"]
    next(b for b in app.button if b.label == "次の品番 →").click().run()
    assert app.session_state["drill_key"] != first
    next(b for b in app.button if b.label == "← 前の品番").click().run()
    assert app.session_state["drill_key"] == first
    app.selectbox(key="drill_cluster").set_value("C01").run()
    app.toggle(key="t_promo").set_value(True).run()
    assert not app.exception and app.selectbox(key="drill_cluster").value == ALL
