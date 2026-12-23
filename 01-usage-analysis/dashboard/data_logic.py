import numpy as np
import pandas as pd

DATE = "if_mt_oprn_date"
BUSINESS_NAMES = {
    "01": "UQJP", "03": "FRCN", "04": "UQUS", "05": "FRKR", "06": "UQHK",
    "07": "UQEU", "08": "UQSG", "10": "UQTW", "11": "UQTH", "12": "FRPH",
    "13": "FRID", "14": "UQAU", "17": "UQCD", "25": "UQVN", "27": "UQMY",
    "36": "UQIN", "60": "GUJP", "61": "GUCN", "62": "GUTW", "63": "GUHK",
}
KEYS = ["bu_cd", "bu_name", "yr_ssn", DATE]
DEPARTMENT = "department_cd"
DEPARTMENTS = ["MEN", "WOMEN", "KIDS", "BABY", "OTHER"]
METRICS = {
    "発注あり・個数": ("ordered_unadjusted_count", "ordered_count"),
    "発注あり・数量": ("ordered_unadjusted_plan_qty", "ordered_plan_qty"),
    "全体・個数": ("unadjusted_count", "total_count"),
    "全体・数量": ("unadjusted_plan_qty", "total_plan_qty"),
}
# SQL 02と同じ4分類。個数・計画数量を加算可能な形で保持する。
CATEGORY_KEYS = {
    "意思入れなし・発注あり": "unadjusted_ordered",
    "意思入れなし・発注なし": "unadjusted_unordered",
    "意思入れあり・発注あり": "adjusted_ordered",
    "意思入れあり・発注なし": "adjusted_unordered",
}
ADDITIVE = list(dict.fromkeys(
    [col for pair in METRICS.values() for col in pair]
    + [f"{key}_{suffix}" for key in CATEGORY_KEYS.values()
       for suffix in ("count", "plan_qty")]
))
def generate(seed=42):
    rng = np.random.default_rng(seed)
    rows = []
    for b in ["01", "04", "06", "07", "14"]:
        bu_name = BUSINESS_NAMES[b]
        for s, start, end in [
            ("25Su","2025-04-28","2025-09-29"),
            ("25Wi","2025-04-28","2026-03-30"),
            ("26Su","2025-09-29","2026-09-28"),
            ("26Wi","2026-04-06","2026-09-28")]:
            for t, d in enumerate(pd.date_range(start,end,freq="W-MON")):
                for i in range(16):
                    manual = rng.random() < .35
                    order = rng.random() < .65
                    q = int(rng.integers(100,5000))
                    rows.append((b,bu_name,s,d,f"{s}-{i:03d}",manual,order,q,int(rng.integers(10,1000)) if order else 0))
    p = pd.DataFrame(rows,columns=KEYS+["sls_sum_id","is_adjusted","has_order","plan_qty","order_qty"])
    p[DEPARTMENT] = p.sls_sum_id.str.rsplit("-", n=1).str[-1].astype(int).map(lambda i: DEPARTMENTS[i % len(DEPARTMENTS)])
    return p

def summarize(p, by_department=False):
    if by_department and p[DEPARTMENT].isna().any():
        raise ValueError("Missing department")
    if p.duplicated(["bu_cd", "sls_sum_id", DATE]).any():
        raise ValueError("Duplicate sales aggregation snapshot")
    if p[["is_adjusted", "has_order", "plan_qty", "order_qty"]].isna().any().any():
        raise ValueError("Missing required values")
    if (p[["plan_qty", "order_qty"]] < 0).any().any():
        raise ValueError("Negative quantity")

    # 意思入れ判定と発注有無を独立して扱う。
    unadjusted = ~p.is_adjusted
    ordered = p.has_order
    both = unadjusted & ordered
    x = p.assign(
        total_count=1,
        unadjusted_count=unadjusted.astype(int),
        ordered_count=ordered.astype(int),
        ordered_unadjusted_count=both.astype(int),
        total_plan_qty=p.plan_qty,
        unadjusted_plan_qty=p.plan_qty.where(unadjusted, 0),
        ordered_plan_qty=p.plan_qty.where(ordered, 0),
        ordered_unadjusted_plan_qty=p.plan_qty.where(both, 0),
    )
    # 4分類は排他的かつ網羅的。数量はすべてplan_qty。
    masks = [both, unadjusted & ~ordered,
             p.is_adjusted & ordered, p.is_adjusted & ~ordered]
    for key, mask in zip(CATEGORY_KEYS.values(), masks):
        x[f"{key}_count"] = mask.astype(int)
        x[f"{key}_plan_qty"] = p.plan_qty.where(mask, 0)
    return aggregate(x, KEYS + ([DEPARTMENT] if by_department else []))

def aggregate(x, keys):
    # 率の平均ではなく、分子・分母を合算して再計算する。
    y = x.groupby(keys, as_index=False)[ADDITIVE].sum() if keys else pd.DataFrame([x[ADDITIVE].sum()])
    for name, (n, d) in METRICS.items():
        y[name] = y[n].div(y[d].replace(0, np.nan))
    return y

def heatmap_matrix(x, metric):
    y = aggregate(x, ["bu_name", DATE])
    return y.pivot(index="bu_name", columns=DATE, values=metric).reindex(
        columns=pd.date_range(y[DATE].min(), y[DATE].max(), freq="W-MON"))

def numeric_matrix(frame):
    return frame.to_numpy(dtype=np.float64, na_value=np.nan)

def table_column_order(frame, dimensions):
    dimension_columns = [col for col in dimensions if col in frame]
    rate_columns = [col for col in METRICS if col in frame]
    value_columns = [col for col in frame if col not in dimension_columns + rate_columns]
    count_columns = [col for col in value_columns if col.endswith("_count")]
    quantity_columns = [col for col in value_columns if col.endswith("_plan_qty")]
    other_columns = [col for col in value_columns if col not in count_columns + quantity_columns]
    return dimension_columns + rate_columns + count_columns + quantity_columns + other_columns
