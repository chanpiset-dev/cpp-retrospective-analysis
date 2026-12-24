from pathlib import Path

import pytest
from dashboard.data_logic import prepare
from dashboard.logic.classification import Scenario, classify
from dashboard.logic.metrics import period, summary
from dashboard.logic.overview import comparisons, distribution
from dashboard.sample.dummy_data import synthetic
from streamlit.testing.v1 import AppTest


@pytest.fixture(scope="module")
def weekly():
    return classify(prepare(synthetic(5)))


@pytest.mark.parametrize("pid", [0, 1, 2])
def test_overview(weekly, pid):
    data = comparisons(weekly)
    bands = distribution(weekly, pid)
    for season, part in weekly.groupby("yrssn"):
        m = summary(part, pid)
        group = data[data.yrssn.eq(season) & data.period_id.eq(pid)]
        total = group[group.bu_cd.isna()].iloc[0]
        for key in ["items", "adjusted_items", "weeks", "adjusted", "up_n", "down_n"]:
            assert total[key] == m[key] == group[group.bu_cd.notna()][key].sum()
        b = bands[bands.yrssn.eq(season)]
        assert b["count"].sum() == m["adjusted"]
        if m["adjusted"]:
            assert b.share.sum() == pytest.approx(1)
            a = period(part, pid)
            for band, values in a[a.is_adjusted_scenario].groupby("index_band"):
                assert (
                    b.loc[b.index_band.eq(band), "median_idx"].item()
                    == values.adjst_val.median()
                )


def test_no_candidates(weekly):
    d = distribution(weekly[~weekly.is_adjusted_scenario])
    assert d.share.isna().all() and d["count"].eq(0).all()


def test_navigation(monkeypatch):
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    assert not app.exception and len(app.get("plotly_chart")) == 4
    app.radio(key="filter_ut").set_value("UT").run()
    assert "26Sp" in app.info[0].value
    for i in [2, 3, 4, 1]:
        app.button(key=f"nav_{i}").click().run()
        assert not app.exception and app.radio(key="filter_ut").value == "UT"
    app.multiselect(key="filter_season").set_value([]).run()
    assert not app.get("plotly_chart") and "対象なし" in app.info[0].value
    app.session_state["scenario"] = Scenario(True, False)
    next(b for b in app.button if b.label == "条件を初期化").click().run()
    assert not app.exception and len(app.get("plotly_chart")) == 4
    assert app.radio(key="filter_ut").value == "すべて"
    assert app.session_state["scenario"] == Scenario()
    for state in [[], ["01"]]:
        app.multiselect(key="filter_bu").set_value(state).run()
        assert app.radio(key="filter_ut").value == "すべて"
        assert not app.exception
    assert app.radio(key="overview_rate").value == "意思入れあり集約率"
