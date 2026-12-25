from itertools import product

import numpy as np
import pandas as pd
import pytest
from dashboard.data_logic import Filters, prepare
from dashboard.logic.classification import Scenario
from dashboard.logic.drilldown import choices
from dashboard.logic.pattern_clusters import _scale, analyze, fit
from dashboard.logic.pattern_features import cluster_input, features
from dashboard.sample.dummy_data import synthetic
from dashboard.sample.pattern_cases import pattern_cases
from sklearn.metrics import pairwise_distances, silhouette_score


@pytest.fixture(scope="module")
def cases():
    return prepare(pattern_cases())


@pytest.mark.parametrize("promo,flat", list(product([True, False], repeat=2)))
def test_filter_and_scenarios(promo, flat):
    w = prepare(synthetic(3))
    s = Scenario(promo, flat)
    result = analyze(w, s, ks=[2, 3], min_items=1)
    d = result.items
    assert d.adjusted.sum() == features(w, s).adjusted.sum()
    assert result.profiles.plan_share.sum() == pytest.approx(1)
    assert result.profiles["items"].sum() == len(d)
    f = Filters(businesses=("01", "03"), seasons=("26Sp",))
    view = result.visible(f)
    assert len(choices(view)) == 6
    assert view.cluster.equals(d.loc[view.index, "cluster"])
    assert view.selected_plan_share.sum() == pytest.approx(1)
    assert result.visible(f, []).empty
    with pytest.raises(ValueError):
        fit(view)


def test_medoid_distance_and_stability(cases):
    rows = features(cases)
    r = fit(rows)
    assert r.selected_k >= 2
    pd.testing.assert_frame_equal(
        r.items, fit(rows.sample(frac=1, random_state=13)).items
    )
    a = r.items.query("adjusted>0")
    z, _, _ = _scale(cluster_input(a))
    dist = pairwise_distances(z, metric="manhattan")
    assert np.allclose(a.distance, dist[:, a.is_medoid].min(axis=1))
    for key in a.cluster.unique():
        idx = a.cluster.eq(key).to_numpy()
        costs = dist[idx][:, idx].sum(axis=1)
        assert costs[a.is_medoid[idx]].item() == pytest.approx(costs.min())
    chosen = r.candidates.query("selected").iloc[0]
    assert chosen.silhouette == pytest.approx(
        silhouette_score(dist, a.cluster, metric="precomputed")
    )
    assert -1 <= chosen.stability <= 1
    assert fit(rows, min_items=100).selected_k == 1
    assert fit(rows, chosen_k=2).selected_k == 2


def test_no_intent_or_no_variation(cases):
    quiet = cases[cases.sls_sum_id.eq("CASE-15")]
    r = analyze(quiet)
    assert r.selected_k == 0 and r.items.distance.isna().all()
    assert r.items.cluster.eq("なし").all() and not r.items.is_medoid.any()
    copies = pd.concat([cases.iloc[:12].assign(sls_sum_id=str(i)) for i in range(5)])
    r = analyze(copies)
    assert (
        r.selected_k == 1
        and r.items.is_medoid.sum() == 1
        and r.items.distance.eq(0).all()
    )


def test_extremes_duplicates():
    x = pd.DataFrame({"a": [0] * 20 + [1e10], "b": [0] * 20 + [1e10], "c": 1})
    z, info, _ = _scale(x)
    assert list(z) == ["a"] and z.a.max() == 3
    assert info.loc["a", "clipped"] == 1
    assert (
        info.loc["b", "decision"] == "相関重複 a"
        and info.loc["c", "decision"] == "定数"
    )


def test_missing_and_independent_group(cases):
    rows = features(cases)
    quiet = rows.adjusted.eq(0)
    result = fit(rows)
    assert result.items.cluster.eq("なし").equals(quiet)
    assert result.items.loc[quiet, "distance"].isna().all()
    assert result.items.loc[~quiet, "distance"].notna().all()
    rows.loc[~quiet, "median_idx"] = np.nan
    with pytest.raises(ValueError, match="欠損"):
        fit(rows)
