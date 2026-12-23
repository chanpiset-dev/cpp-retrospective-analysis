import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "report"))
import numpy as np
import pandas as pd
import pytest
from data_logic import ADDITIVE, DATE, DEPARTMENT, aggregate, generate, summarize
import report_logic as rl


def frame(rows):
    """rows: (bu_name, yr_ssn, date, dept, total, unadjusted, ordered, ordered_unadjusted)"""
    out = []
    for bu, ssn, d, dept, total, una, od, odu in rows:
        r = dict.fromkeys(ADDITIVE, 0)
        r.update(bu_name=bu, yr_ssn=ssn, **{DATE: pd.Timestamp(d), DEPARTMENT: dept},
                 total_count=total, unadjusted_count=una, ordered_count=od, ordered_unadjusted_count=odu)
        out.append(r)
    return aggregate(pd.DataFrame(out), ["bu_name", "yr_ssn", DATE, DEPARTMENT])


def test_trend_sums_numerators_and_denominators():
    df = frame([("A", "26Su", "2026-01-05", "MEN", 10, 5, 4, 2), ("B", "26Su", "2026-01-05", "MEN", 90, 45, 6, 5)])
    assert rl.trend(df).iloc[0]["全体・個数"] == pytest.approx(50 / 100)
    assert rl.trend(df).iloc[0]["発注あり・個数"] == pytest.approx(7 / 10)  # 率の平均なら0.6


def test_season_comparison_period_total_and_span():
    df = frame([("A", "26Su", "2026-01-05", "MEN", 10, 10, 0, 0), ("A", "26Su", "2026-01-12", "MEN", 30, 0, 0, 0),
                ("A", "26Wi", "2026-01-12", "MEN", 10, 5, 0, 0)])
    c = rl.season_comparison(df).set_index("yr_ssn")
    assert c.loc["26Su", "全体・個数"] == pytest.approx(10 / 40)
    assert c.loc["26Su", "sections"] == 2 and c.loc["26Wi", "sections"] == 1
    assert rl.season_gap_highlights(df)[0].startswith("全体（個数ベース）")


def test_heatmap_distinguishes_missing_zero_denominator_and_zero_rate():
    df = frame([("A", "26Su", "2026-01-05", "MEN", 10, 0, 0, 0), ("A", "26Su", "2026-01-19", "MEN", 0, 0, 0, 0),
                ("B", "26Su", "2026-01-05", "MEN", 10, 5, 0, 0)])
    rate, state = rl.heatmap_frame(df, "全体・個数")
    a = "A・26Su"
    assert state.loc[a].tolist() == [rl.STATE_VALUE, rl.STATE_MISSING, rl.STATE_ZERO_DENOM]
    assert rate.loc[a].iloc[0] == 0 and np.isnan(rate.loc[a].iloc[2])
    assert state.loc["B・26Su"].tolist() == [rl.STATE_VALUE, rl.STATE_MISSING, rl.STATE_MISSING]


def test_business_heatmap_groups_all_spring_rows_before_summer_rows():
    df = frame([
        ("A", "26Su", "2026-01-05", "MEN", 10, 5, 0, 0),
        ("B", "26Sp", "2026-01-05", "MEN", 10, 5, 0, 0),
        ("A", "26Sp", "2026-01-05", "MEN", 10, 5, 0, 0),
    ])
    rate, _ = rl.heatmap_frame(df, "全体・個数")
    assert rate.index.tolist() == ["A・26Sp", "B・26Sp", "A・26Su"]


def test_composition_shares_sum_to_one_and_checks_pass():
    df = summarize(generate(), by_department=True)
    for basis in ("count", "plan_qty"):
        _, share = rl.composition(df, basis)
        assert np.allclose(share.sum(axis=1), 1)
    assert all(rl.check_consistency(df).values())


def test_comparison_hides_value_labels_when_business_season_bars_are_dense():
    import matplotlib.pyplot as plt
    import report_plots as rp

    base = summarize(generate(), by_department=True)
    businesses = sorted(base["bu_name"].unique())
    expanded = []
    for i in range(20):
        part = base[base["bu_name"] == businesses[i % len(businesses)]].copy()
        part["bu_name"] = f"BU{i + 1:02d}"
        expanded.append(part)
    dense = aggregate(pd.concat(expanded), ["bu_name", "yr_ssn", DATE, DEPARTMENT])

    fig = rp.page4_comparison(dense)
    assert all(not ax.texts for ax in fig.axes)
    assert "値ラベルは過密のため省略" in " ".join(text.get_text() for text in fig.texts)
    plt.close(fig)


def test_consistency_detects_broken_composition():
    df = summarize(generate(), by_department=True)
    df.loc[df.index[0], "adjusted_unordered_count"] += 1
    assert not all(rl.check_consistency(df).values())


def test_pdf_has_five_body_pages_and_two_department_appendix_pages(tmp_path):
    plt = pytest.importorskip("matplotlib.pyplot")
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.backends.backend_pdf import PdfPages
    import report_plots as rp
    rp.FONT_CANDIDATES.append("DejaVu Sans")
    rp.setup_font()
    df = summarize(generate(), by_department=True)
    source = "fr-dev-age.dev_tdse_cpp_retrospective.usage_rate"
    figs = [
        rp.page1_summary(df, 7, source),
        rp.page2_business_trends(df, 7, source),
        rp.page3_heatmaps(df, 7, source),
        rp.page4_comparison(df, 7, source),
        rp.page5_composition(df, 7, source),
        rp.appendix_department_rankings(df, 7, 6, source),
        rp.appendix_department_heatmaps(df, 7, 7, source),
    ]
    assert any("%" in ax.get_title(loc="left") for ax in figs[1].axes)
    summary_text = " ".join(
        text.get_text()
        for text in [*figs[0].texts, *(text for ax in figs[0].axes for text in ax.texts)]
    )
    assert "事業：UQAU、UQEU、UQHK、UQJP、UQUS" in summary_text
    assert "シーズン：25Su、25Wi、26Su、26Wi" in summary_text
    assert "期間合算（分子/分母）" in summary_text
    business_text = " ".join(text.get_text() for text in figs[1].texts)
    assert "発注あり・意思入れなし集約数 ÷ 発注あり集約数の期間合算率" in business_text
    assert any(line.get_color() == rp.BUSINESS_TOTAL_COLOR for line in figs[1].axes[0].lines)
    assert any(ax.texts for ax in figs[3].axes)
    assert {
        text.get_text()
        for fig in figs
        for text in fig.texts
        if re.fullmatch(r"\d+ / \d+", text.get_text())
    } == {"1 / 7", "2 / 7", "3 / 7", "4 / 7", "5 / 7", "6 / 7", "7 / 7"}
    for f in figs:
        assert tuple(np.round(f.get_size_inches(), 2)) == rp.A3_LANDSCAPE
    assert "最新断面" not in " ".join(text.get_text() for text in figs[0].texts)
    assert "データ最終日" not in " ".join(text.get_text() for text in figs[0].texts)
    assert source in " ".join(text.get_text() for text in figs[0].texts)
    with PdfPages(tmp_path / "r.pdf") as pdf:
        for f in figs:
            pdf.savefig(f)
        assert pdf.get_pagecount() == 7
    plt.close("all")
