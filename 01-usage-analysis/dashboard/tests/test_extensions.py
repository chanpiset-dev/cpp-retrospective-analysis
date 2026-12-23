import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import pytest
from data_logic import generate,summarize,aggregate,heatmap_matrix,DATE

def test_independent_expected():
    p=generate().head(4).copy()
    p["is_adjusted"]=[False,True,False,True]
    p["has_order"]=[True,True,False,False]
    p["plan_qty"]=[30,60,90,120]
    p["order_qty"]=[10,20,0,0]
    y=summarize(p).iloc[0]
    assert y["発注あり・個数"]==.5
    assert y["発注あり・数量"]==pytest.approx(1/3)
    assert y["全体・個数"]==.5
    assert y["全体・数量"]==.4

def test_weighted():
    p=generate().head(2).copy()
    p["yr_ssn"]=["25Su","25Wi"]
    p["is_adjusted"]=[False,True]
    p["has_order"]=True
    p["plan_qty"]=[10,90]
    p["order_qty"]=[10,90]
    y=aggregate(summarize(p),[]).iloc[0]
    assert y["全体・数量"]==.1
    assert y["発注あり・数量"]==.1

def test_missing():
    p=generate().head(1).copy()
    p["plan_qty"]=float("nan")
    with pytest.raises(ValueError): summarize(p)

def test_duplicate():
    p=generate().head(1)
    with pytest.raises(ValueError): summarize(pd.concat([p,p]))

def test_panel_key():
    assert not generate().duplicated(["bu_cd","sls_sum_id",DATE]).any()

def test_heatmap_gap():
    x=summarize(generate())
    dates=sorted(x[DATE].unique())
    x=x[x[DATE]!=dates[1]]
    h=heatmap_matrix(x,"全体・個数")
    assert h.shape==(5,75)
    assert h.iloc[:,1].isna().all()

def test_business_codes():
    assert set(generate().bu_cd)=={"01","04","06","07","14"}
    assert set(generate().bu_name)=={"UQJP","UQUS","UQHK","UQEU","UQAU"}
