from pathlib import Path
from unittest.mock import patch

from dashboard.components.pattern_charts import matrix, weekly_map
from dashboard.data_logic import prepare
from dashboard.logic.classification import classify
from dashboard.logic.pattern_features import features
from dashboard.sample.pattern_cases import pattern_cases
from dashboard.views import patterns
from streamlit.testing.v1 import AppTest


def test_pattern_charts():
    x = prepare(pattern_cases())
    d = features(x)
    d["group"] = d.pattern
    assert (matrix(d, "集約数") == 1).all().all()
    assert abs(matrix(d, "計画数量シェア").values.sum() - 1) < 1e-9
    for peak in [True, False]:
        fig, _, w = weekly_map(classify(x), d, peak)
        assert len(w) == len(x) and len(fig.data[0].z) == len(d)
    other = x.copy()
    other.loc[1, "adjst_val"] = 4
    assert patterns.fingerprint(x) != patterns.fingerprint(other)


def test_no_refit(monkeypatch):
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    patterns.models.clear()
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=45
    ).run()
    with patch.object(
        patterns.clusters, "analyze", wraps=patterns.clusters.analyze
    ) as fit:
        app.button(key="nav_5").click().run()
        assert not app.exception and fit.call_count == 1
        app.multiselect(key="filter_bu").set_value(["01", "03"]).run()
        app.multiselect(key="filter_season").set_value(["26Su"]).run()
        assert not app.exception and fit.call_count == 1
        app.toggle(key="t_flat").set_value(True).run()
        assert not app.exception and fit.call_count == 2
        app.multiselect(key="filter_bu").set_value([]).run()
        assert not app.exception and not app.get("plotly_chart")
    patterns.models.clear()
