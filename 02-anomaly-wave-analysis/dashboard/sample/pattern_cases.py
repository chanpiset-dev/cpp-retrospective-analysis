"""16通りを独立した初期・ピーク期間で再現。"""

from itertools import product

import pandas as pd
from report.cpp_report.dummy_data import derive

from .dummy_data import synthetic


def pattern_cases():
    raw = synthetic(n_per_group=2)
    d = raw.iloc[:12].copy()
    d["weeks_from_start"] = range(12)
    d["eligible_min_sale_st_date"] = d.sales_week.iloc[0]
    d["prom_perd"] = d["mkdn_rtio"] = 0
    d["sls_qty"] = [10] * 9 + [50, 10, 10]
    cases = []
    for i, (a, b) in enumerate(
        product([[1.1, 1], [0.9, 1], [0.9, 1.1], [1, 1]], repeat=2)
    ):
        t = d.copy()
        t["sls_sum_id"] = f"CASE-{i:02}"
        t["adjst_val"] = a + [1] * 6 + b + [1] * 2
        cases.append(t)
    return derive(pd.concat(cases, ignore_index=True))
