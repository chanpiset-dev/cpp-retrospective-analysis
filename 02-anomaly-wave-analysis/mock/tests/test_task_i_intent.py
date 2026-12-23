import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from task_i_intent import aggregate_weekly, judge_weeks


def weekly_rows(indices, weeks=None, promos=None):
    if weeks is None:
        weeks = pd.date_range("2025-11-03", periods=len(indices), freq="W-MON")
    if promos is None:
        promos = [0] * len(indices)
    return pd.DataFrame({
        "bu": ["JP"] * len(indices),
        "ssn": ["Sp"] * len(indices),
        "sls_sum_cd": ["S-1"] * len(indices),
        "snapshot_wk": [pd.Timestamp("2025-08-25")] * len(indices),
        "wk_start_dt": weeks,
        "adjst_val": indices,
        "sls_qty": [10.0] * len(indices),
        "prom_perd": promos,
        "mkdn_rtio": [0.0] * len(indices),
    })


class TaskIIntentTests(unittest.TestCase):
    def test_retains_index_and_separates_candidate_reasons(self):
        data = weekly_rows([0.9, 1.2, 1.2, 1.2, 1.4], promos=[0, 0, 0, 0, 1])
        result = judge_weeks(data)
        self.assertEqual(
            result["reason"].tolist(),
            ["意思入れ候補", "同値3週以上連続", "同値3週以上連続", "同値3週以上連続", "限定・売変"],
        )
        self.assertEqual(result["adjst_val"].tolist(), [0.9, 1.2, 1.2, 1.2, 1.4])
        self.assertEqual(result["intent_wk"].tolist(), [True, False, False, False, False])

    def test_same_index_with_missing_week_does_not_count_as_continuous(self):
        weeks = pd.to_datetime(["2025-11-03", "2025-11-17", "2025-11-24"])
        result = judge_weeks(weekly_rows([1.2, 1.2, 1.2], weeks=weeks))
        self.assertEqual(result["reason"].tolist(), ["意思入れ候補"] * 3)

    def test_weekly_share_uses_week_specific_denominator(self):
        first_week = pd.Timestamp("2025-11-03")
        rows = weekly_rows([0.8, 1.2], weeks=[first_week, first_week])
        rows.loc[1, "sls_sum_cd"] = "S-2"
        rows = pd.concat([rows, weekly_rows([1.0], weeks=[pd.Timestamp("2025-11-10")])], ignore_index=True)
        judged = judge_weeks(rows)
        summary = aggregate_weekly(judged)
        first_week = summary[summary["wk_start_dt"].eq(pd.Timestamp("2025-11-03"))]
        self.assertEqual(first_week["weekly_denominator"].unique().tolist(), [2])
        self.assertAlmostEqual(first_week["share"].sum(), 1.0)


if __name__ == "__main__":
    unittest.main()
