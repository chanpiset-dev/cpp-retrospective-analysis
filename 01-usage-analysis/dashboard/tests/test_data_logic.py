import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from decimal import Decimal
import numpy as np
import pandas as pd
from data_logic import (
    generate,summarize,aggregate,METRICS,KEYS,DATE,CATEGORY_KEYS,DEPARTMENT,
    numeric_matrix,table_column_order,
)

def test_seed(): assert generate().equals(generate())
def test_keys(): assert not summarize(generate()).duplicated(KEYS).any()
def test_business(): assert generate().bu_cd.nunique()==5
def test_seasons(): assert set(generate().yr_ssn)=={"25Su","25Wi","26Su","26Wi"}
def test_dates():
    p=generate()
    assert p[DATE].min()==pd.Timestamp("2025-04-28")
    assert p[DATE].max()==pd.Timestamp("2026-09-28")
    assert p[DATE].dt.dayofweek.eq(0).all()
def test_rates():
    y=aggregate(summarize(generate()),[])
    for m,(n,d) in METRICS.items(): assert y[m].iloc[0]==y[n].iloc[0]/y[d].iloc[0]
def test_partition():
    assert list(CATEGORY_KEYS) == [
        "意思入れなし・発注あり",
        "意思入れなし・発注なし",
        "意思入れあり・発注あり",
        "意思入れあり・発注なし",
    ]
    y=summarize(generate())
    assert y[[f"{k}_count" for k in CATEGORY_KEYS.values()]].sum(axis=1).equals(y.total_count)
    assert y[[f"{k}_plan_qty" for k in CATEGORY_KEYS.values()]].sum(axis=1).equals(y.total_plan_qty)
def test_numeric_matrix_handles_bigquery_numeric_and_nulls():
    frame = pd.DataFrame({"value": [Decimal("0.25"), None]})
    result = numeric_matrix(frame)
    assert result.dtype == np.float64
    assert result[0, 0] == 0.25
    assert np.isnan(result[1, 0])
def test_table_column_order_groups_rates_before_counts_and_quantities():
    frame = summarize(generate(), by_department=True)
    rank = aggregate(frame, [DEPARTMENT])
    ordered = table_column_order(rank, [DEPARTMENT])
    assert ordered[:1 + len(METRICS)] == [DEPARTMENT, *METRICS]
    values = ordered[1 + len(METRICS):]
    assert max(i for i, col in enumerate(values) if col.endswith("_count")) < min(
        i for i, col in enumerate(values) if col.endswith("_plan_qty")
    )
def test_heatmap():
    y=aggregate(summarize(generate()),["bu_name",DATE])
    assert not y.duplicated(["bu_name",DATE]).any()
def test_zero():
    p=generate().head(1).copy()
    p["has_order"]=False
    p["order_qty"]=0
    assert summarize(p)["発注あり・個数"].isna().all()

def test_original_definitions():
    p = pd.DataFrame({
        "bu_cd": ["01"] * 4, "bu_name": ["UQJP"] * 4, "yr_ssn": ["26Su"] * 4,
        DATE: [pd.Timestamp("2026-01-05")] * 4,
        "sls_sum_id": list("ABCD"), DEPARTMENT: ["MEN", "MEN", "WOMEN", "WOMEN"],
        "is_adjusted": [False, True, False, True],
        "has_order": [True, True, False, False],
        "plan_qty": [200, 400, 100, 300], "order_qty": [270, 80, 0, 0],
    })
    y = aggregate(summarize(p, by_department=True), []).iloc[0]
    assert [y[f"{key}_count"] for key in CATEGORY_KEYS.values()] == [1, 1, 1, 1]
    assert y["全体・個数"] == 0.5
    assert y["発注あり・個数"] == 0.5
    assert y["全体・数量"] == 0.3
    assert y["発注あり・数量"] == 200 / 600
    p["order_qty"] = [1, 9999, 0, 0]
    assert aggregate(summarize(p), []).iloc[0]["発注あり・数量"] == 200 / 600

def test_department_rollup():
    p = generate()
    assert aggregate(summarize(p, by_department=True), []).equals(aggregate(summarize(p), []))

def test_business_names():
    p=generate()
    assert p[["bu_cd","bu_name"]].drop_duplicates().set_index("bu_cd")["bu_name"].to_dict() == {
        "01":"UQJP", "04":"UQUS", "06":"UQHK", "07":"UQEU", "14":"UQAU"
    }
