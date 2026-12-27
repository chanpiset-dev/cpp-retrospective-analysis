"""第18章の反例と、残すべき少数品番の実差を検証する。"""

import numpy as np
import pandas as pd
import pytest
from dashboard.data_logic import prepare
from dashboard.logic.pattern_business import build
from dashboard.logic.pattern_clusters import _scale, analyze
from dashboard.sample.pattern_cases import pattern_cases
from report.cpp_report.dummy_data import derive
from sklearn.metrics import pairwise_distances


def boundary_weekly():
    template = pattern_cases().iloc[:8]
    events = [
        {0: 1.2, 1: 1.4},
        {0: 1.2, 1: 1.3, 3: 1.4},
        {1: 1.1, 2: 1.3},
        {4: 0.7, 5: 0.9},
        {5: 0.6, 6: 0.7, 7: 0.8},
        {5: 0.6, 7: 0.8},
        {},
        {0: 1.5, 1: 1.5, 2: 1.5, 6: 1.4},
    ]
    rows = []
    for key, qty, changes in zip(
        "ABCDEFGH", [150, 180, 120, 90, 150, 60, 240, 30], events
    ):
        rows.append(
            template.assign(
                sls_sum_id=key,
                sls_qty=np.array([1, 1, 1, 1, 1, 1, 3, 1]) * qty / 10,
                core_category="UT" if key in "ABD" else "Other",
                adjst_val=[changes.get(j, 1.0) for j in range(8)],
                prom_perd=[int(key == "H" and j in (1, 6)) for j in range(8)],
            )
        )
    return prepare(derive(pd.concat(rows, ignore_index=True)))


def test_decimal_iqr_roundoff():
    weekly = boundary_weekly()
    r = analyze(weekly)
    assert r.diagnostics.loc["dispersion", "decision"] in ("準定数", "定数")
    assert r.correlation.dispersion.isna().all()
    assert list(r.scaled) == ["up_rate", "down_rate", "continuity", "magnitude"]
    expected = np.array(
        [
            [0.5, -0.5, 0, 0],
            [1, -0.5, 0, 0],
            [0.5, -0.5, 0, -4 / 3],
            [-0.5, 0.5, 0, -4 / 3],
            [-0.5, 1, np.sqrt(3), 0],
            [-0.5, 0.5, -np.sqrt(3), 0],
        ]
    )
    np.testing.assert_allclose(
        r.manhattan, pairwise_distances(expected, metric="manhattan"), atol=1e-13
    )
    assert r.selected_k == 2
    assert list(r.items.loc[r.items.is_medoid, "sls_sum_id"]) == ["A", "D"]
    view = build(weekly, r).view(mode="pattern")
    assert list(view.items.loc[view.items.representative, "sls_sum_id"]) == ["A", "D"]


def test_resolution_boundary():
    eps = np.finfo(float).eps
    x = pd.DataFrame(
        {"exact": [1, 1], "below": [1, 1 + 8 * eps], "above": [1, 1 + 9 * eps]}
    )
    z, diag, corr = _scale(x)
    assert list(z) == ["above"]
    assert diag.decision.tolist() == ["定数", "準定数", "使用"]
    assert corr.below.isna().all() and corr.loc["above", "above"] == 1


@pytest.mark.parametrize("delta", [0.0, np.finfo(float).eps])
def test_tiny_iqr_with_real_tail(delta):
    x = pd.DataFrame({"a": [1.0] * 5 + [1 + delta] * 4 + [1.2]})
    z, info, _ = _scale(x)
    assert info.loc["a", "scale_method"] == "母標準偏差"
    assert info.loc["a", "scale"] == pytest.approx(0.06)
    assert z.a.iloc[-1] == 3 and z.a.iloc[:-1].abs().max() < 1e-13


def test_outlier_does_not_set_iqr_tolerance():
    x = pd.DataFrame({"a": [0.0, 1e-9, 2e-9, 3e-9, 1e10]})
    z, info, _ = _scale(x)
    assert info.loc["a", "scale_method"] == "IQR"
    np.testing.assert_allclose(z.a, [-1, -0.5, 0, 0.5, 3], atol=1e-14)


def test_pearson_under_offset_and_permutation():
    a = np.arange(10.0)
    b = np.array([2, 0, 1, 3, 7, 4, 9, 6, 8, 5])
    x = pd.DataFrame({"a": 1 + a * 2**-46, "b": 1 + b * 2**-46, "negative": -a})
    for data in (x, x.iloc[::-1]):
        z, info, corr = _scale(data)
        assert list(z) == ["a", "b"]
        assert info.loc["negative", "decision"] == "相関重複 a"
        assert corr.loc["a", "b"] == pytest.approx(np.corrcoef(a, b)[0, 1], abs=1e-14)
        assert corr.abs().max().max() <= 1
