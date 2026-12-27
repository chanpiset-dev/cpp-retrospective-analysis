"""2次元表示は全体モデルの読み取りだけを行う。"""

from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from dashboard.components.projection_chart import BY, scatter
from dashboard.data_logic import ITEM, prepare
from dashboard.logic.classification import Scenario
from dashboard.logic.pattern_clusters import analyze
from dashboard.logic.projection import METHODS, project
from dashboard.sample.pattern_cases import pattern_cases
from dashboard.views import projection
from sklearn.metrics import pairwise_distances


@pytest.fixture(scope="module")
def model():
    return analyze(prepare(pattern_cases()))


@pytest.mark.parametrize("method", METHODS)
def test_frozen(model, method):
    before = model.items.copy()
    distances = model.manhattan.copy()
    projection = project(model, method)
    frame = projection.visible(before)
    active = frame.adjusted.gt(0)
    assert frame.loc[~active, ["x", "y"]].isna().all().all()
    assert np.isfinite(frame.loc[active, ["x", "y"]]).all().all()
    part = before.iloc[::2].copy()
    pd.testing.assert_frame_equal(
        projection.visible(part), frame.iloc[::2].reset_index(drop=True)
    )
    pd.testing.assert_frame_equal(project(model, method).points, projection.points)
    pd.testing.assert_frame_equal(model.items, before)
    assert np.array_equal(distances, model.manhattan)
    assert model.scaled.index.equals(before.loc[active].set_index(ITEM).index)
    if method == "PCA":
        assert projection.ratios.iloc[-1, 1] == pytest.approx(1)
        for col in model.scaled:
            assert projection.loadings.loc[col, "PC1"] == pytest.approx(
                model.scaled[col].corr(projection.points.x)
            )
    if method == "MDS":
        dist = pairwise_distances(projection.points[["x", "y"]])
        assert projection.stress == pytest.approx(
            np.sqrt(((dist - distances) ** 2).sum() / (dist**2).sum())
        )


def test_plot_and_cache(model):
    projection.coordinates.clear()
    with patch.object(projection, "project", wraps=project) as call:
        for by in BY:
            p = projection.coordinates("synthetic", Scenario(), "PCA", model)
            shown = p.visible(model.items).dropna(subset=["x"])
            fig = scatter(shown, shown, "PCA", by, True, p)
            assert (
                sum(len(t.x) for t in fig.data if t.marker.symbol == "star")
                == model.selected_k
            )
            assert sorted(int(i[0]) for t in fig.data for i in t.customdata) == sorted(
                shown.index
            )
        assert call.call_count == 1
        projection.coordinates("synthetic", Scenario(True), "PCA", model)
        assert call.call_count == 2
    projection.coordinates.clear()


def test_no_variation():
    w = prepare(pattern_cases())
    for key in ("CASE-15", "CASE-00"):
        model = analyze(w.loc[w.sls_sum_id.eq(key)])
        for method in METHODS:
            with pytest.raises(ValueError):
                project(model, method)


def test_projection_demo_is_opt_in(monkeypatch):
    from dashboard.data_source import load_data

    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    monkeypatch.setenv("CPP_LOAD_TEST", "1")
    monkeypatch.setenv("CPP_MAP_DEMO", "1")
    demo = load_data(refresh=True)
    assert demo.groupby(ITEM).ngroups == 852
    monkeypatch.delenv("CPP_MAP_DEMO")
    normal = load_data(refresh=True)
    assert len(demo) == len(normal)
    assert demo.adjst_val.nunique() > normal.adjst_val.nunique()
