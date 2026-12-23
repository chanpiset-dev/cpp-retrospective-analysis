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
    @classmethod
    def setUpClass(cls):
        cls.frames = dd.make_frames(top_n=3, n_per_group=12)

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

    def test_sql_templates_format(self):
        for file, _ in rl.QUERIES.values():
            sql = rl.read_sql(file, table="p.d.t", rank_expr="SUM(sls_qty)")
            self.assertNotIn("{", sql)


if __name__ == "__main__":
    unittest.main()
