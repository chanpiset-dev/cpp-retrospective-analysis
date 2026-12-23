import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cpp_report.index_distribution import _overview, tail_summary, export_bins, synthetic_distribution


class DistributionTest(unittest.TestCase):
    def test_notebook_and_pdf_order(self):
        import matplotlib.pyplot as plt
        from cpp_report import dummy_data, index_distribution
        figs = index_distribution.pages(dummy_data.make_frames()['distribution'], lambda fig: None)
        try:
            self.assertEqual([f._suptitle.get_text().split()[0] for f in figs], ['図0a', '図0b', '図0c'])
            self.assertLess(figs[0].number, figs[1].number)
            self.assertLess(figs[1].number, figs[2].number)
        finally:
            for fig in figs:
                plt.close(fig)

    def test_boundaries_and_tail(self):
        values = [-1, 0, .5, .9, .95, 1, 1.01, 1.1, 2, 5, 10, 50, 100, 500, 1000, 2000, 5000, 10000, 12345]
        w = pd.DataFrame(dict(bu_cd="01", bu_name="UQJP", yrssn="26Su", sls_sum_id="A",
                              sales_week=pd.date_range("2025-12-01", periods=len(values), freq="7D"),
                              eligible_min_sale_st_date=pd.Timestamp("2025-12-10"), sls_qty=10, adjst_val=values))
        w.loc[0, "sls_qty"] = 0
        w["is_adjusted"] = (w.sls_qty > 0) & ~w.adjst_val.between(.9, 1.1, inclusive="neither")
        d = export_bins(synthetic_distribution(w)).set_index("bin_id")
        self.assertEqual(list(d.index), list(range(17)))
        self.assertEqual(d.loc[2, "plan_week_count"], 2)
        self.assertEqual(d.loc[2, "total_count"], 1)
        self.assertEqual(d.loc[16, "max_index"], 12345)
        self.assertEqual(d.loc[13:, "adjusted_week_count"].sum(), 5)
        self.assertEqual(d.early_count.sum(), 3)
        self.assertEqual(d.later_count.sum(), 12)
        self.assertEqual(d.zero_count.sum(), 1)
        self.assertEqual(d.index_interval.nunique(), 17)
        tails = tail_summary(d.reset_index()).set_index("population")
        self.assertEqual(tails.loc["adjusted_week_count", "n_ge_1000"], 5)
        self.assertEqual(tails.loc["later_count", "n_ge_5000"], 3)
        self.assertTrue(pd.isna(tails.loc["pre_count", "pct_ge_5"]))

    def test_prelaunch_and_monday(self):
        w = pd.DataFrame(dict(bu_cd="01", bu_name="UQJP", yrssn="26Su", sls_sum_id="A",
                              sales_week=pd.date_range("2025-12-01", periods=6, freq="7D"),
                              eligible_min_sale_st_date=pd.Timestamp("2025-12-14"),
                              sls_qty=12, adjst_val=1000, is_adjusted=True))
        t = tail_summary(synthetic_distribution(w)).set_index("population")
        self.assertEqual(t.loc[["pre_count","early_count","later_count"], "n"].tolist(), [1,4,1])
        self.assertEqual(t.loc["pre_count", "pct_ge_1000"], 100)

    def test_overview_includes_both_boundaries(self):
        w = pd.DataFrame(dict(bu_cd="01", bu_name="UQJP", yrssn="26Su", sls_sum_id="A",
                              sales_week=pd.date_range("2025-12-01", periods=6, freq="7D"),
                              eligible_min_sale_st_date=pd.Timestamp("2025-12-01"),
                              sls_qty=12, adjst_val=[.9, 1.1, 5, 100, .9, 1.1], is_adjusted=True))
        row = _overview(synthetic_distribution(w))[0]
        self.assertEqual(row[6:11], ["4", "25.0%", "75.0%", "50.0%", "25.0%"])
        self.assertEqual(row[11:], ["2", "50.0%", "50.0%", "0.0%", "0.0%"])
        self.assertEqual(_overview(synthetic_distribution(w.iloc[:4]))[0][11:], ["0", "—", "—", "—", "—"])
