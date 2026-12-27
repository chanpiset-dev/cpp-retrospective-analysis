"""レポートの合成データに UT 対象なしの検証条件を追加。"""

from report.cpp_report.dummy_data import make_weekly


def synthetic(n_per_group=40, seed=0):
    x = make_weekly(n_per_group=n_per_group, seed=seed)
    x.loc[x.yrssn.eq("26Sp") & x.core_category.eq("UT"), "core_category"] = "商品群1"
    start = x.eligible_min_sale_st_date.dt.to_period("W-SUN").dt.start_time
    x["weeks_from_start"] = (x.sales_week - start).dt.days // 7
    return x


def demo_cases():
    """画面検証用の追加2集約。標準のダミー、本番入力には混ぜない。"""
    import pandas as pd
    from report.cpp_report.dummy_data import derive

    base = synthetic()
    sample = base.loc[base.yrssn.eq("26Su")].iloc[:26].copy()
    cases = []
    for suffix, extreme in [("PEAK", 2.8), ("EXTREME", 1250.0)]:
        d = sample.copy()
        d["sls_sum_id"] = "DEMO-" + suffix
        d["core_category"] = "検証用"
        d["eligible_min_sale_st_date"] = d.sales_week.iloc[2]
        d["weeks_from_start"] = range(-2, 24)
        d["sls_qty"] = [
            0,
            0,
            180,
            320,
            450,
            510,
            750,
            850,
            1040,
            940,
            880,
            650,
            720,
            860,
            1040,
            820,
            780,
            650,
            500,
            470,
            350,
            280,
            210,
            170,
            130,
            60,
        ]
        d["adjst_val"] = [
            1,
            1,
            1.4,
            0.72,
            extreme,
            1,
            0.89,
            1.7,
            1.8,
            1,
            0.95,
            1.32,
            1.32,
            1.32,
            1,
            1.2,
            0.8,
            1,
            0.7,
            0.7,
            0.7,
            0.7,
            1,
            1.45,
            0.85,
            1,
        ]
        d["prom_perd"] = d.weeks_from_start.isin([5, 6, 10]).astype(int)
        d["mkdn_rtio"] = 0.0
        cases.append(derive(d))
    return pd.concat([base, *cases], ignore_index=True)


def projection_demo(seed=42):
    """散布図の操作検証用。調整確率・方向・強度を集約ごとに連続的に変える。"""
    import numpy as np
    from report.cpp_report.dummy_data import derive

    x = synthetic(n_per_group=71, seed=seed)
    rng = np.random.default_rng(seed)
    ids = x.groupby(["bu_cd", "yrssn", "sls_sum_id"]).ngroup().to_numpy()
    n = ids.max() + 1
    frequency = rng.beta(1.4, 2.5, n)
    upward = rng.beta(0.7, 0.7, n)
    strength = rng.uniform(0.15, 0.8, n)
    adjusted = rng.random(len(x)) < frequency[ids]
    sign = np.where(rng.random(len(x)) < upward[ids], 1, -1)
    gap = (strength[ids] * rng.lognormal(0, 0.35, len(x))).clip(0.11, 0.95)
    x["adjst_val"] = np.where(adjusted, 1 + sign * gap, 1)
    return derive(x)
