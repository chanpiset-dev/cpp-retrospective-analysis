import sys
from pathlib import Path
import unittest
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cpp_report import report_tables as rt


class TestTables(unittest.TestCase):
    def setUp(self):
        self.summary = pd.DataFrame({"bu_name": ["UQJP", "UQJP", "FRLK"],
                                     "yrssn": ["26Sp","26Su","26Sp"], "sls_sum_cnt": [5, 15, 20]})
        self.raw = rt.synthetic_counts(self.summary)

    def test_counts(self):
        data = rt.prepare_counts(self.raw, self.summary)
        self.assertTrue((data.drop_md + data.drop_start + data.drop_end == data.drop_total).all())
        total = data[(data.bu_name == "ALL") & (data.yrssn == "ALL")].iloc[0]
        self.assertAlmostEqual(total.keep_rate, 40/67)

    def test_reject_mismatch(self):
        with self.assertRaisesRegex(ValueError, "表F"):
            rt.prepare_counts(self.raw, self.summary.assign(sls_sum_cnt=1))

    def test_reject_bad_rollup(self):
        self.raw.loc[self.raw.bu_name == "ALL","base_n"] += 1
        with self.assertRaisesRegex(ValueError, "合計"):
            rt.prepare_counts(self.raw, self.summary)
