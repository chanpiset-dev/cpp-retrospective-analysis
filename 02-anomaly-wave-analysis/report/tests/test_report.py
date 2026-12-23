import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cpp_report import dummy_data as dd  # noqa: E402
from cpp_report import report_logic as rl  # noqa: E402


def _weekly(qty, idx):
    weeks = pd.date_range("2025-11-03", periods=len(qty), freq="7D")
    return dd.derive(pd.DataFrame(dict(
        bu_cd="01", bu_name="UQJP", sls_sum_id="A", yrssn="26Sp", dept_cd_name="11: X",
        snapshot_week=pd.Timestamp("2025-08-25"), sales_week=weeks, adjst_val=idx, sls_qty=qty,
        prom_perd=0.0, mkdn_rtio=0.0)))


class PeakTest(unittest.TestCase):
    def test_multiple_peaks_and_two_week_window(self):
        # ピーク週は0週目と8週目の2つ。意思入れあり（指数1.6）は8週目から+3週のため近傍外
        qty = [10, 5, 5, 5, 5, 5, 5, 5, 10, 5, 5, 5]
        idx = [1.0] * 11 + [1.6]
        d = _weekly(qty, idx)
        self.assertEqual(d.peak_week_count.iloc[0], 2)
        self.assertEqual(d.weeks_from_peak.tolist(), [0, 1, 2, 3, 4, -3, -2, -1, 0, 1, 2, 3])
        self.assertFalse(d.is_adjusted_near_peak.iloc[0])
        idx[10] = 1.6  # ピーク+2週は近傍内
        self.assertTrue(_weekly(qty, idx).is_adjusted_near_peak.iloc[0])


    def test_task1_boundaries_and_zero(self):
        w = _weekly([0, 10, 10, 10, 10], [1.4, .9, 1.1, .91, 1.09])
        self.assertEqual(w.is_adjusted.tolist(), [False, True, True, False, False])
        self.assertEqual(w.reason.iloc[0], "計画数量ゼロ")
        self.assertEqual(w.index_band.iloc[1:3].tolist(), ["[0.7,0.9]", "1.1-1.3"])
        self.assertTrue(w.loc[w.is_adjusted, "index_band"].isin(rl.ADJST_BANDS).all())

    def test_priority_and_nonpositive_total(self):
        w = _weekly([0, 5, 4, 3, 2], [1.2, 1.2, 1.2, 1, .8])
        w["prom_perd"] = 1
        self.assertEqual(dd.derive(w).reason.tolist(),
                         ["計画数量ゼロ", "同値3週以上連続", "同値3週以上連続", "通常範囲", "限定・売変"])
        self.assertTrue(_weekly([0, 0], [1.5, .8]).empty)

    def test_expected_task1_flags(self):
        w = dd.make_weekly(n_per_group=12)
        expected = ~((w.sls_qty == 0) | w.adjst_val.between(.9, 1.1, inclusive="neither")
                     | (w.run_length >= 3) | (w.prom_perd > 0) | (w.mkdn_rtio > 0))
        self.assertTrue((w.is_adjusted == expected).all())
        keys = [w.bu_cd, w.yrssn, w.sls_sum_id]
        self.assertTrue(expected.groupby(keys).any().equals(w.is_adjusted.groupby(keys).any()))


class LogicTest(unittest.TestCase):
    def test_weekly_trends_from_raw(self):
        raw = dd.make_weekly(8, 1)
        bands = dd.make_frames(n_per_group=8, seed=1)["index_band"]
        keys = ["bu_name", "yrssn", "sales_week"]
        trends = rl.weekly_trends(bands).set_index(keys)
        for prefix, qty, subset in [("", "sls_qty_sum", raw),
                                    ("adjusted_", "adjusted_plan_qty_sum", raw[raw.is_adjusted])]:
            group = subset.assign(product=subset.sls_qty * subset.adjst_val).groupby(keys)
            q = group.sls_qty.sum()
            for col, expected in [(qty, q.reindex(trends.index, fill_value=0)),
                                  (prefix + "mean", group.adjst_val.mean()),
                                  (prefix + "weighted", group["product"].sum() / q.where(q > 0))]:
                pd.testing.assert_series_equal(trends[col], expected.reindex(trends.index),
                                               check_names=False, check_dtype=False)

    def test_cohort_keeps_inactive_weeks_and_excludes_never_adjusted(self):
        weeks = pd.date_range("2025-12-01", periods=3, freq="7D")
        raw = pd.DataFrame(dict(bu_cd="01", bu_name="UQJP", yrssn="26Sp",
            sls_sum_id=list("AAABBBCCC"), sales_week=list(weeks)*3,
            eligible_min_sale_st_date=weeks[0], is_adjusted=[True,False,False,False,False,True]+[False]*3,
            sls_qty=[100,200,300,400,600,800,900,900,900],
            adjst_val=[2,1.05,1,1,.95,.8,1,1,1]))
        other = raw.iloc[:3].assign(yrssn="26Su", is_adjusted=False)
        data = dd.cohort_weeks(pd.concat([raw, other], ignore_index=True))
        self.assertTrue(data.loc[data.yrssn == "26Su", "cohort_mean"].isna().all())
        for axis in ["sales_week", "weeks_from_start"]:
            part = data[data.yrssn == "26Sp"].dropna(subset=[axis]).sort_values(axis)
            self.assertEqual(part.cohort_count.tolist(), [2,2,2])
            self.assertEqual(part.adjusted_count.tolist(), [1,0,1])
            self.assertEqual(part.cohort_plan_qty_sum.tolist(), [500,800,1100])
            self.assertAlmostEqual(part.cohort_mean.iloc[1], 1)
            self.assertAlmostEqual(part.cohort_median.iloc[1], 1)
            self.assertAlmostEqual(part.cohort_weighted.iloc[1], .975)

    def test_cohort_plots(self):
        from cpp_report import report_plots as plots
        import matplotlib.pyplot as plt
        plots.setup_font()
        for relative, label in [(False, "図1k"), (True, "図1l")]:
            fig = plots.page_weekly_trend(self.frames["cohort"], cohort=True, relative=relative)
            try:
                fig.canvas.draw()
                self.assertTrue(fig._suptitle.get_text().startswith(label))
                self.assertTrue({"N", "n"}.issubset({t.get_text() for t in fig.axes[0].texts}))
            finally:
                plt.close(fig)

    def test_calendar_median(self):
        w = dd.make_weekly(12)
        keys = ["bu_name", "yrssn", "sales_week"]
        expected = w[w.is_adjusted].groupby(keys).adjst_val.median()
        actual = rl.weekly_trends(self.frames["index_band"]).set_index(keys)
        pd.testing.assert_series_equal(actual.adjusted_median, expected.reindex(actual.index), check_names=False)

    def test_launch_offsets_and_statistics(self):
        # 年末の日曜に発売したAと翌月曜に発売したBは別の暦週で相対週0になる。
        raw = pd.DataFrame(dict(bu_cd="01", bu_name="UQJP", yrssn="26Su",
            sls_sum_id=list("AABCDA"), is_adjusted=[False, True, True, True, False, False],
            adjst_val=[1, .9, 1.1, 3000, 1, 1], sls_qty=[0,10,20,1,25,0],
            eligible_min_sale_st_date=pd.to_datetime(["2025-12-28"]*2 + ["2025-12-29"]*3 + ["2025-12-28"]),
            sales_week=pd.to_datetime(["2025-12-15","2025-12-22"] + ["2025-12-29"]*4)))
        g = dd.launch_weeks(raw).set_index("weeks_from_start")
        self.assertEqual(list(g.index), [-1,0,1])
        self.assertEqual(g.at[0, "sls_sum_cnt"], 4)
        self.assertEqual(g.at[0, "adjusted_count"], 3)
        self.assertEqual(g.at[0, "adjusted_median"], 1.1)
        self.assertAlmostEqual(g.at[0, "adjusted_weighted"], 3031/31)
        self.assertEqual(g.at[0, "up_count"], 2)
        self.assertEqual(g.at[0, "down_count"], 1)
        self.assertTrue(pd.isna(g.at[-1, "adjusted_median"]))
        self.assertEqual(dd.launch_weeks(raw.drop(index=3)).query("weeks_from_start == 0").adjusted_median.iloc[0], 1)

    def test_launch_views(self):
        from cpp_report import report_plots as plots
        import matplotlib.pyplot as plt
        plots.setup_font()
        data = self.frames["launch"]
        for fig in [plots.page_launch_rates(data), plots.page_weekly_trend(data, relative=True)]:
            try:
                fig.canvas.draw()
                self.assertTrue(any(t.get_text() == "n" for t in fig.axes[0].texts))
                self.assertIn(0, fig.axes[0].get_xticks())
            finally:
                plt.close(fig)

    def test_extreme_index_plot(self):
        from cpp_report import report_plots as plots
        import matplotlib.pyplot as plt
        plots.setup_font()
        weekly = pd.DataFrame(dict(bu_name=["UQJP"]*2, yrssn="26Sp",
                                   sales_week=pd.date_range("2025-11-03", periods=2, freq="7D"),
                                   sls_qty_sum=[100, 120], adjusted_plan_qty_sum=[10, 20],
                                   mean=[1, 2300], adjusted_mean=[.7, 3000],
                                   adjusted_median=[.7, 120], adjusted_count=[1,3],
                                   weighted=[1, 1.5], adjusted_weighted=[.8, 2]))
        for adjusted in [False, True]:
            fig = plots.page_weekly_trend(weekly, adjusted_only=adjusted)
            try:
                fig.canvas.draw()
                left, right = fig.axes[0], fig.axes[-1]
                self.assertEqual(right.get_yscale(), "symlog")
                self.assertGreaterEqual(right.get_ylim()[1], 3000 if adjusted else 2300)
                labels = [tick.get_text() for tick in right.get_yticklabels()]
                self.assertEqual(labels[:6], ["0", "1", "10", "100", "1,000", "10,000"])
                self.assertEqual(left.get_yscale(), "linear")
                self.assertEqual(len(right.get_legend().texts), 5 if adjusted else 4)
                self.assertEqual(left.lines[0].get_ydata()[-1], 20 if adjusted else 120)
                self.assertEqual(right.lines[1].get_ydata()[-1], 3000 if adjusted else 2300)
                self.assertEqual(right.lines[2].get_ydata()[-1], 2 if adjusted else 1.5)
            finally:
                plt.close(fig)

    def test_weekly_trends_zero_and_extreme(self):
        b = pd.DataFrame(dict(bu_name=["UQJP"]*2, yrssn="26Sp", sales_week=[1,2],
                              sls_qty_sum=[100,0], sls_sum_cnt=[2,1], index_sum=[1001,1],
                              qty_index_sum=[1099,0], adjusted_count=[1,0], adjusted_median=[1000,None],
                              adjusted_plan_qty_sum=[1,0], adjusted_index_sum=[1000,0],
                              adjusted_qty_index_sum=[1000,0]))
        w = rl.weekly_trends(b)
        self.assertEqual(w.loc[0, "weighted"], 10.99)
        self.assertEqual(w.loc[0, "mean"], 500.5)
        self.assertEqual(w.loc[0, "adjusted_weighted"], 1000)
        self.assertTrue(w.loc[1, ["weighted", "adjusted_weighted", "adjusted_mean"]].isna().all())
        self.assertEqual(w.loc[1, "mean"], 1)


    @classmethod
    def setUpClass(cls):
        cls.frames = dd.make_frames(top_n=3, n_per_group=12)

    def test_dept_layout(self):
        from cpp_report import report_plots as plots
        import matplotlib.pyplot as plt
        plots.setup_font()
        data = self.frames["summary"].copy()
        first = sorted(data.dept_cd_name.unique())[0]
        data = data[~((data.dept_cd_name == first) & (data.yrssn == "26Su"))]
        heights = []
        for render in (plots.page_dept_heatmaps, plots.page_dept_direction):
            fig = render(data)
            try:
                fig.canvas.draw()
                heights.append(fig.get_figheight())
                for ax in fig.axes[:2]:
                    self.assertEqual(len(ax.get_yticks()), data.dept_cd_name.nunique())
                    row = ax.bbox.height / fig.dpi / len(ax.get_yticks())
                    self.assertAlmostEqual(row, .46)
                    if ax.containers:
                        self.assertLess(ax.containers[0][0].get_height(), .75)
                        self.assertLess(ax.get_legend().get_window_extent().y1, fig.bbox.height)
            finally:
                plt.close(fig)
        self.assertEqual(*heights)

    def test_rate_palette_and_missing(self):
        import matplotlib.pyplot as plt
        from matplotlib.colors import to_hex
        from cpp_report import heatmap_style as hm, report_plots as plots
        plots.setup_font()
        data = self.frames["index_band"].copy()
        data.loc[data.sales_week == data.sales_week.min(), "total_adjusted_count"] = 0
        for fig in [plots.page_index_adjusted_heatmaps(data, "adjusted"),
                    plots.page_reason_heatmaps(self.frames["reason"]),
                    plots.page_summary(self.frames["summary"]),
                    plots.page_dept_heatmaps(self.frames["summary"]),
                    plots.page_dept_weekly(self.frames["dept_reason"])]:
            try:
                images = [im for ax in fig.axes for im in ax.images]
                self.assertTrue(images)
                for im in images:
                    self.assertEqual(im.get_clim(), (0, 1))
                    self.assertEqual(im.norm(.5), .5)
                    self.assertEqual(im.cmap.name, "YlGnBu")
                    self.assertEqual(to_hex(im.cmap.get_bad()), hm.MISSING)
                    self.assertNotEqual(to_hex(im.cmap(0.0)), hm.MISSING)
                if fig._suptitle.get_text().startswith("図1d"):
                    self.assertTrue(images[0].get_array().mask[:, 0].all())
            finally:
                plt.close(fig)

    def test_weekly_layout(self):
        from cpp_report import report_plots as plots
        import matplotlib.pyplot as plt
        plots.setup_font()
        data = self.frames["dept_reason"]
        for fig in (plots.page_dept_weekly(data), plots.page_dept_weekly(data, min_sls_sum=1, business="UQJP")):
            try:
                fig.canvas.draw()
                for ax in fig.axes[:2]:
                    self.assertAlmostEqual(ax.bbox.height / fig.dpi / len(ax.get_yticks()), .46)
                    self.assertEqual([t.get_text() for t in ax.get_yticklabels()],
                                     [t.get_text() for t in fig.axes[0].get_yticklabels()])
            finally:
                plt.close(fig)

    def test_histogram_one_week_bins(self):
        from cpp_report import report_plots as plots
        import matplotlib.pyplot as plt
        plots.setup_font()
        data = pd.DataFrame(dict(bu_name="UQJP", yrssn="26Sp",
                                 adjusted_week_count=[1,3,4,5,12], adjusted_count=[4,1,2,2,1]))
        fig = plots.page_adjusted_weeks(data)
        try:
            ax = fig.axes[0]
            self.assertEqual(list(ax.get_xticks()), list(range(1,13)))
            self.assertEqual([b.get_height() for b in ax.patches],
                             [.4,0,.1,.2,.2,0,0,0,0,0,0,.1])
            self.assertEqual([t.get_text() for t in ax.texts], ["4","1","2","2","1"])
        finally:
            plt.close(fig)

    def test_histogram_matches_raw(self):
        raw = dd.make_weekly(12)
        keys = ["bu_name","yrssn"]
        counts = raw.groupby(keys + ["sls_sum_id"]).is_adjusted.sum()
        expected = counts[counts > 0].reset_index(name="adjusted_week_count")
        by = keys + ["adjusted_week_count"]
        actual = self.frames["weeks_dist"]
        pd.testing.assert_series_equal(actual[actual.bu_name != rl.TOTAL].groupby(by).adjusted_count.sum(),
                                       expected.groupby(by).size(), check_names=False)

    def test_panel_keys(self):
        from cpp_report import report_plots as plots
        import matplotlib.pyplot as plt
        plots.setup_font()
        for render, key, n in [(plots.page_adjusted_direction, "direction", 2),
                               (plots.page_peak_offset, "peak_offset", 3),
                               (plots.page_peak_offset_reason, "peak_offset", 6),
                               (plots.page_dept_direction, "summary", 3)]:
            fig = render(self.frames[key])
            try:
                panels = [ax for ax in fig.axes if ax.containers]
                self.assertTrue(panels)
                for ax in panels:
                    self.assertEqual(len(ax.get_legend().texts), n)
            finally:
                plt.close(fig)

    def test_separate_peak_windows(self):
        from cpp_report import report_plots as plots
        import matplotlib.pyplot as plt
        plots.setup_font()
        g = next(iter(self.frames["detail"].groupby(["bu_name", "yrssn", "sls_sum_id"])))[1].copy()
        g = g.sort_values("sales_week").reset_index(drop=True)
        g["is_near_peak"] = (g.index < 5) | (g.index >= 10)
        fig = plots.page_top_n(g, g.bu_name.iloc[0], g.yrssn.iloc[0])
        try:
            self.assertEqual(len(fig.axes[0].patches), 2)
            self.assertEqual(len(fig.legends[0].texts), 7)
        finally:
            plt.close(fig)

    def test_all_checks_pass(self):
        self.assertTrue(all(rl.check_frames(self.frames).values()))

    def test_total_ratio_adds_counts_before_dividing(self):
        out = rl.with_total_ratio(self.frames["reason"], "reason", rl.REASON_LABELS)
        wk = out[(out.bu_name == rl.TOTAL) & (out.yrssn == "26Sp")]
        self.assertTrue(((wk.groupby("sales_week").ratio.sum() - 1).abs() < 1e-9).all())

    def test_top_n_per_bu_and_season(self):
        d = self.frames["detail"]
        groups = d.groupby(["bu_name", "yrssn", "sls_sum_id"])
        self.assertTrue(groups.is_adjusted.any().all())
        self.assertTrue((groups.size() == dd.N_WEEKS).all())
        source = dd.make_weekly(n_per_group=12)
        keys = ["bu_name", "yrssn"]
        eligible = source[source.is_adjusted].groupby(keys).dept_cd_name.nunique()
        self.assertDictEqual(d.groupby(keys).sls_sum_id.nunique().to_dict(), eligible.clip(upper=3).to_dict())

    def test_top_n_distinct_departments(self):
        f = dd.make_frames(top_n=4, n_per_group=40, top_n_per_dept=1)["detail"]
        ids = f.drop_duplicates("sls_sum_id")
        self.assertTrue((ids.groupby(["bu_name", "yrssn"]).dept_cd_name.nunique()
                         == ids.groupby(["bu_name", "yrssn"]).sls_sum_id.nunique()).all())

    def test_peak_offset_reason_counts_add_up(self):
        p = self.frames["peak_offset"]
        parts = p.promo_week_cnt + p.normal_week_cnt + p.flat_week_cnt + p.adjusted_week_count + p.zero_week_cnt
        self.assertTrue((parts == p.plan_week_count).all())
        self.assertTrue((p.unadjusted_week_count == p.promo_week_cnt + p.normal_week_cnt + p.flat_week_cnt + p.zero_week_cnt).all())
        self.assertTrue((p.plan_week_count == p.unadjusted_week_count + p.adjusted_week_count).all())
        self.assertTrue((p.adjusted_week_count == p.adjusted_up_cnt + p.adjusted_down_cnt).all())

    def test_peak_plot_preserves_count_columns(self):
        from cpp_report import report_plots as plots
        p = self.frames["peak_offset"]
        g = plots._offset_data(p, rl.TOTAL, "26Sp", [0])
        at_peak = p[(p.yrssn == "26Sp") & (p.weeks_from_peak == 0)]
        self.assertEqual(g.loc[0, "plan_week_count"], at_peak.plan_week_count.sum())
        self.assertEqual(g.loc[0, "adjusted_week_count"], at_peak.adjusted_week_count.sum())

    def test_period_overlap_and_zero_denominator(self):
        w = _weekly([0,10,20,20,30,10], [1,1.1,.9,100,1,1])
        w["eligible_min_sale_st_date"] = w.sales_week.iloc[1]
        w.loc[1, "prom_perd"] = 1
        w = dd.derive(w)
        f = dd.period_counts(w).query("bu_cd == '01'").set_index("period_id")
        self.assertEqual(f.weeks.tolist(), [6,4,4])
        self.assertEqual(f.eligible_n.tolist(), [4,3,4])
        self.assertEqual(f.adjusted.tolist(), [2,2,2])
        self.assertEqual(f.up_n.tolist(), [1,1,1])
        self.assertEqual(f.down_n.tolist(), [1,1,1])
        self.assertEqual(f.extreme_n.tolist(), [1,1,1])
        self.assertEqual(f.median_idx.tolist(), [50.45]*3)
        only = dd.period_counts(w.iloc[:1])
        self.assertTrue(only.eligible_n.eq(0).all())
        self.assertTrue(only.median_idx.isna().all())

    def test_period_totals_and_matched_axes(self):
        from cpp_report import report_plots as rp
        import matplotlib.pyplot as plt
        frames = self.frames
        self.assertTrue(all(rl.check_frames(frames).values()))
        for reason in (False, True):
            left = rp.page_launch_rates(frames["launch"], reasons=reason)
            right = (rp.page_peak_offset_reason if reason else rp.page_peak_offset)(frames["peak_offset"])
            try:
                self.assertEqual(len(left.axes),len(right.axes))
                for a,b in zip(left.axes,right.axes):
                    self.assertEqual(a.get_ylim(),b.get_ylim())
                    self.assertEqual(list(a.get_xticks()),list(range(-8,9)))
                    self.assertEqual(a.get_xlim(),b.get_xlim())
                    self.assertIn("n",[t.get_text() for t in b.texts])
            finally:
                plt.close(left)
                plt.close(right)

    def test_sql_templates_format(self):
        for file, _ in rl.QUERIES.values():
            sql = rl.read_sql(file, table="p.d.t", rank_expr="SUM(sls_qty)")
            self.assertNotIn("{", sql)


if __name__ == "__main__":
    unittest.main()
