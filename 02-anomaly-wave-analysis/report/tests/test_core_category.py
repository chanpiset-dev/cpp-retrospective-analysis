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

    def test_pagination(self):
        raw = pd.concat([sample().iloc[:1].assign(core_category=f"C{i:02d}") for i in range(49)]
                        + [sample().iloc[:1]])
        d, figs = cc.build(raw, show_all=True, per_page=30)
        self.assertEqual(len(figs), 8)
        self.assertEqual(d.display_page.value_counts().to_dict(), {1: 30, 2: 20})
        self.assertEqual(d.loc[d.focus, "display_order"].item(), 1)
        for i in range(2):
            labels = [t.get_text() for t in figs[2+i].axes[0].get_yticklabels()]
            self.assertEqual(len(labels), [30, 20][i])
            for fig in figs[2+i::2]:
                self.assertIn(f"（{i+1}/2）", fig.texts[0].get_text())
                for ax in fig.axes[:2]:
                    self.assertEqual(labels, [t.get_text() for t in ax.get_yticklabels()])

    def test_page_size(self):
        for invalid in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                cc.build(sample(), per_page=invalid)

    def test_business_periods(self):
        raw = sample()
        _, figs = cc.build(raw, show_all=True, split_business=True)
        self.assertEqual(len(figs), 7)
        for fig, name, rate in zip(figs[3:6], ["全事業合算", "UQJP", "FRCN"], [4/12, 3/4, 1/8]):
            self.assertIn(name, fig.texts[0].get_text())
            values = fig.axes[1].images[0].get_array()
            self.assertAlmostEqual(values[0, 0], rate)
            self.assertEqual(values[0, 1], 1)
            self.assertTrue(values.mask[0, 2])
        self.assertTrue(figs[5].axes[1].images[0].get_array().mask[1, 0])

    def test_business_overview_ranking_and_gap(self):
        _, figs = cc.build(sample(), minimum=1, show_all=True, split_overview=True,
                           split_ranking=True, split_comparison=True)
        self.assertEqual(len(figs), 11)
        for start in (0, 3, 8):
            for offset, scope in enumerate(["全事業合算", "UQJP", "FRCN"]):
                self.assertIn(scope, figs[start + offset].texts[0].get_text())
        self.assertEqual(len(figs[1].axes[1].collections[0].get_offsets()), 3)
        self.assertEqual(len(figs[5].axes[1].patches), 1)
        self.assertEqual(figs[9].axes[1].patches[0].get_width(), 50)
        self.assertFalse(figs[10].axes[1].patches)

    def test_focus_is_not_hidden_by_overlap_or_limit(self):
        raw = pd.concat([sample().iloc[:1].assign(dept_cd_name=str(i)) for i in range(11, 18)]
                        + [sample().iloc[1:2], sample().iloc[3:4].assign(core_category="OUTER")])
        _, figs = cc.build(raw, limit=1, split_overview=True)
        for fig in figs[:2]:
            spring, summer = fig.axes
            self.assertIn("UT：対象なし", [t.get_text() for t in spring.texts])
            labels = [t for t in summer.texts if t.get_text().endswith("  UT")]
            self.assertEqual(len(labels), 7)
            self.assertEqual(len({t.get_position() for t in labels}), 7)
        self.assertIn("UT：対象なし", [t.get_text() for t in figs[2].axes[1].texts])

    def test_focus_does_not_consume_regular_labels(self):
        ut = [sample().iloc[:1].assign(dept_cd_name=str(i)) for i in range(11, 16)]
        other = sample().iloc[1:2]
        raw = pd.concat(ut + [other, other.assign(yrssn="26Sp")])
        _, figs = cc.build(raw, limit=1, split_overview=True)
        for fig in figs[:2]:
            spring, summer = ([t.get_text() for t in ax.texts] for ax in fig.axes)
            self.assertIn("UT：対象なし", spring)
            self.assertIn("11  OUTER", spring)
            self.assertIn("11  OUTER", summer)
            self.assertEqual(sum(t.endswith("  UT") for t in summer), 5)

    def test_bubble_scale_across_seasons_and_businesses(self):
        raw = pd.concat([
            sample().iloc[[0, 3]].assign(yrssn=season, plan_qty=qty)
            for season, qty in [("26Sp", [1000, 100]), ("26Su", [500, 25])]
        ])
        for mode, expected in [("business", [900, 225]), ("global", [90, 22.5])]:
            _, figs = cc.build(raw, split_overview=True, bubble_scale=mode)
            sizes = [[ax.collections[0].get_sizes()[0] for ax in fig.axes] for fig in figs[:3]]
            self.assertEqual(sizes[1], [900, 450])
            self.assertEqual(sizes[2], expected)
            self.assertAlmostEqual(sizes[0][1], 900 * 525 / 1100)
            self.assertEqual(figs[1].axes[0].get_ylim(), figs[2].axes[0].get_ylim())
            plt.close("all")
        with self.assertRaises(ValueError):
            cc.build(raw, bubble_scale="season")

    def test_separate_ranking_thresholds(self):
        for minimum_by_bu, expected in [(1, [2, 3, 1]), (2, [2, 2, 1]), (5, [2, 2, 0])]:
            _, figs = cc.build(sample(), split_ranking=True, minimum_by_bu=minimum_by_bu)
            self.assertEqual([len(f.axes[1].patches) for f in figs[1:4]], expected)
            self.assertLess(figs[2].get_figheight(), 5)
            plt.close("all")
