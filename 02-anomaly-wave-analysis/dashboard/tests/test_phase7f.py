"""全体モデルと絞り込み後の集計を、元の週次行から独立に照合する。"""

from itertools import combinations, product

import numpy as np
import pytest
from dashboard.data_logic import ITEM, Filters, populations
from dashboard.data_source import load_data
from dashboard.logic import medoids
from dashboard.logic import pattern_clusters as clusters
from dashboard.logic.classification import Scenario, classify
from dashboard.logic.pattern_business import AXES, build
from dashboard.logic.pattern_features import cluster_input
from sklearn.metrics import adjusted_rand_score, pairwise_distances, silhouette_score


@pytest.fixture(scope="module")
def weekly():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATA_SOURCE", "synthetic")
        mp.setenv("CPP_LOAD_TEST", "1")
        w = load_data(refresh=True)
        assert w.groupby(ITEM).ngroups == 852
        return w


@pytest.mark.parametrize("promo,flat", list(product([False, True], repeat=2)))
def test_population_audit(weekly, promo, flat):
    scenario = Scenario(promo, flat)
    model = clusters.analyze(weekly, scenario)
    pop = build(weekly, model)
    w = classify(weekly, scenario)
    if not promo and not flat:
        assert w.is_adjusted_scenario.eq(w.is_adjusted).all()
    active = model.items.query("adjusted > 0")
    z, _, _ = clusters._scale(cluster_input(active))
    assert z.abs().max().max() <= 3
    dist = pairwise_distances(z, metric="manhattan")
    assert np.allclose(dist[:, active.is_medoid].min(axis=1), active.distance)
    valid = model.candidates.query("eligible")
    if len(valid):
        near = valid[valid.silhouette >= valid.silhouette.max() - 0.02]
        k = near.sort_values(["stability", "k"], ascending=[False, True]).iloc[0].k
        assert k == model.selected_k
        chosen = model.candidates.query("selected").iloc[0]
        assert chosen.silhouette == pytest.approx(
            silhouette_score(dist, active.cluster, metric="precomputed")
        )
        labels = [
            medoids._fit(dist, int(k), np.random.default_rng([42, int(k), i]))[1]
            for i in range(6)
        ]
        assert chosen.stability == pytest.approx(
            np.mean([adjusted_rand_score(a, b) for a, b in combinations(labels, 2)])
        )
    else:
        assert model.selected_k == 1
    for f in [
        Filters(),
        Filters(("01",)),
        Filters(seasons=("26Su",)),
        Filters(("01",), ("26Sp",)),
        Filters(("01", "03"), ("26Sp", "26Su")),
    ]:
        x, _ = populations(w, f)
        for mode in ("cluster", "pattern"):
            v = pop.view(f, mode)
            p = v.impact()
            assert p["items"].sum() == x.groupby(ITEM).ngroups
            assert p.plan_qty.sum() == pytest.approx(x.sls_qty.sum())
            assert p.item_share.sum() == pytest.approx(1)
            assert p.plan_share.sum() == pytest.approx(1)
            assert p.adjusted.sum() == x.is_adjusted_scenario.sum()
            assert p.weeks.sum() == len(x)
            cells = v.attributes(["yrssn", "is_ut"])
            assert cells.lift[~cells.available].isna().all()
            t = cells[cells.available]
            assert np.allclose(t.lift, t.cell_n * len(v.items) / (t.attr_n * t.group_n))
            rows = p.dropna(subset=list(AXES))
            values = rows[list(AXES)].to_numpy()
            for a, front in zip(values, rows.frontier):
                assert front == (
                    not ((values >= a).all(axis=1) & (values > a).any(axis=1)).any()
                )


def test_report_table_f(weekly):
    from dashboard.logic.metrics import summary
    from report.cpp_report.dummy_data import make_frames
    from report.cpp_report.report_logic import summarize

    reference = summarize(make_frames(n_per_group=71)["summary"])
    assert len(reference) == 12
    for _, row in reference.iterrows():
        x = weekly[weekly.bu_name.eq(row.bu_name) & weekly.yrssn.eq(row.yrssn)]
        m = summary(classify(x))
        for field, name in [
            ("items", "sls_sum_cnt"),
            ("item_rate", "意思入れあり集約率"),
            ("week_rate", "意思入れ率"),
            ("plan_share", "意思入れあり数量シェア"),
            ("near_item_rate", "ピーク近傍の意思入れあり集約率"),
        ]:
            assert m[field] == pytest.approx(row[name])


def test_shortlist_quantity_control():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string(
        """
import streamlit as st
from dashboard.views.patterns import shortlist
from dashboard.logic.pattern_clusters import analyze
from dashboard.logic.pattern_business import build
from dashboard.data_logic import Filters, prepare
from dashboard.sample.dummy_data import synthetic
w = prepare(synthetic(3))
v = build(w, analyze(w)).view(Filters(ut=False if st.checkbox("絞り込み",key="limit") else None))
st.session_state.expected = v.items.plan_qty.quantile(0.75)
shortlist(v,"テスト","cluster")
""",
        default_timeout=30,
    ).run()
    assert not app.exception
    assert app.number_input(key="p5_qty").value == app.session_state.expected
    app.checkbox(key="limit").check().run()
    assert app.number_input(key="p5_qty").value == app.session_state.expected
    app.checkbox(key="p5_auto_qty").uncheck().run()
    app.number_input(key="p5_qty").set_value(123.45).run()
    app.checkbox(key="limit").uncheck().run()
    assert not app.exception
    assert app.number_input(key="p5_qty").value == 123.45
