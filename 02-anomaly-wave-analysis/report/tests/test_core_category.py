import unittest

import pandas as pd
from matplotlib import pyplot as plt

from cpp_report import core_category as cc


def sample():
    rows = [
        ("01", "UQJP", "11", "UT", 1, 1, 4, 3),
        ("01", "UQJP", "11", "OUTER", 10, 5, 40, 10),
        ("01", "UQJP", "12", "OTHER", 8, 0, 32, 0),
        ("03", "FRCN", "11", "UT", 2, 1, 8, 1),
    ]
    d = pd.DataFrame(
        rows,
        columns="bu_cd bu_name dept_cd_name core_category items adjusted_items weeks adjusted".split(),
    )
    return d.assign(yrssn="26Su", period_id=0, up_n=d.adjusted, down_n=0, plan_qty=10)


class CoreTests(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_exact_focus_and_complete_export(self):
        d, figs = cc.build(sample(), limit=1)
        self.assertEqual(len(d), 4)
        self.assertEqual(set(d[d.focus].core_category), {"UT"})
        self.assertTrue(d.focus.equals(d.display_order.notna()))
        self.assertEqual([fig.texts[0].get_text()[:4] for fig in figs], ["図12" + c for c in "abcde"])

    def test_peers_and_zero_denominator(self):
        d = cc.details(sample())
        self.assertEqual(d.set_index(["bu_cd", "core_category"]).loc[("01", "UT"), "gap_pt"], 50)
        self.assertTrue(pd.isna(d.set_index("core_category").loc["OTHER", "up_share"]))
        self.assertTrue(pd.isna(d.set_index("bu_cd").loc["03", "gap_pt"]))

    def test_rate_from_counts(self):
        g = cc.aggregate(sample(), cc.KEY).set_index(cc.KEY)
        self.assertAlmostEqual(g.loc[("11", "UT"), "week_rate"], 4 / 12)
        self.assertAlmostEqual(g.loc[("11", "UT"), "item_rate"], 2 / 3)

    def test_no_eligible_categories(self):
        d, figs = cc.build(sample(), minimum=100, focus=["missing"])
        self.assertTrue(d.display_order.isna().all())
        self.assertEqual(len(figs), 5)
