import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import dummy_data as dd  # noqa: E402
import report_logic as rl  # noqa: E402


def _weekly(qty, idx):
    weeks = pd.date_range("2025-11-03", periods=len(qty), freq="7D")
    return dd.derive(pd.DataFrame(dict(
        bu_cd="01", bu_name="JP", sls_sum_id="A", yrssn="26Sp", dept_cd_name="11: X",
        snapshot_week=pd.Timestamp("2025-08-25"), sales_week=weeks, adjst_val=idx, sls_qty=qty,
        prom_perd=0.0, mkdn_rtio=0.0)))


class PeakTest(unittest.TestCase):
    def test_multiple_peaks_and_two_week_window(self):
        # ピーク週は0週目と8週目の2つ。候補（指数1.6）は8週目から+3週のため近傍外
        qty = [10, 5, 5, 5, 5, 5, 5, 5, 10, 5, 5, 5]
        idx = [1.0] * 11 + [1.6]
        d = _weekly(qty, idx)
        self.assertEqual(d.peak_week_count.iloc[0], 2)
        self.assertEqual(d.weeks_from_peak.tolist(), [0, 1, 2, 3, 4, -3, -2, -1, 0, 1, 2, 3])
        self.assertFalse(d.candidate_near_adjusted_peak.iloc[0])
        idx[10] = 1.6  # ピーク+2週は近傍内
        self.assertTrue(_weekly(qty, idx).candidate_near_adjusted_peak.iloc[0])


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
        self.assertTrue((d.groupby(["bu_name", "yrssn"]).sls_sum_id.nunique() == 3).all())

    def test_top_n_distinct_departments(self):
        f = dd.make_frames(top_n=4, n_per_group=40, top_n_per_dept=1)["detail"]
        ids = f.drop_duplicates("sls_sum_id")
        self.assertTrue((ids.groupby(["bu_name", "yrssn"]).dept_cd_name.nunique()
                         == ids.groupby(["bu_name", "yrssn"]).sls_sum_id.nunique()).all())

    def test_peak_offset_reason_counts_add_up(self):
        p = self.frames["peak_offset"]
        parts = p.promo_week_cnt + p.normal_week_cnt + p.flat_week_cnt + p.candidate_week_cnt + p.missing_week_cnt
        self.assertTrue((parts == p.total_week_cnt).all())
        self.assertTrue((p.noncandidate_week_cnt == p.promo_week_cnt + p.normal_week_cnt + p.flat_week_cnt).all())
        self.assertTrue((p.classified_week_cnt == p.noncandidate_week_cnt + p.candidate_week_cnt).all())
        self.assertTrue((p.classified_week_cnt == p.total_week_cnt - p.missing_week_cnt).all())
        self.assertTrue((p.candidate_week_cnt == p.candidate_up_cnt + p.candidate_down_cnt).all())

    def test_sql_templates_format(self):
        for file, _ in rl.QUERIES.values():
            sql = rl.read_sql(file, table="p.d.t", rank_expr="SUM(sls_qty)")
            self.assertNotIn("{", sql)


if __name__ == "__main__":
    unittest.main()
