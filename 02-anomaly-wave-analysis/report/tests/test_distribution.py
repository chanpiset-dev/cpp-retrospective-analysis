import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from index_distribution import export_bins, synthetic_distribution


class DistributionTest(unittest.TestCase):
    def test_boundaries_and_tail(self):
        values = [-1, 0, .5, .9, .95, 1, 1.01, 1.1, 2, 5, 10, 50, 100, 500, 1000, 2000, 5000, 10000, 12345]
        w = pd.DataFrame(dict(bu_cd="01", bu_name="JP", yrssn="26Su", sls_sum_id="A",
                              sales_week=pd.date_range("2025-12-01", periods=len(values), freq="7D"),
                              sls_qty=10, adjst_val=values))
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
