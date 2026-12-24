"""レポートの合成データに UT 対象なしの検証条件を追加。"""

from report.cpp_report.dummy_data import make_weekly


def synthetic(n_per_group=40, seed=0):
    x = make_weekly(n_per_group=n_per_group, seed=seed)
    x.loc[x.yrssn.eq("26Sp") & x.core_category.eq("UT"), "core_category"] = "商品群1"
    start = x.eligible_min_sale_st_date.dt.to_period("W-SUN").dt.start_time
    x["weeks_from_start"] = (x.sales_week - start).dt.days // 7
    return x
