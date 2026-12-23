import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import pytest
import data_source as ds
from data_logic import generate,summarize,aggregate,METRICS,DATE,DEPARTMENT

def bq_like():
    # 02の出力と同じ列構成（活用率列つき）。
    y=summarize(generate(),by_department=True)
    return y.head(50).copy()

def test_default_is_synthetic(monkeypatch):
    monkeypatch.delenv(ds.SOURCE_ENV,raising=False)
    assert ds.source_name()=="synthetic" and ds.source_label()=="サンプル"

def test_invalid_source(monkeypatch):
    monkeypatch.setenv(ds.SOURCE_ENV,"csv")
    with pytest.raises(ValueError): ds.source_name()

@pytest.mark.parametrize("name",["a.b","a.b.c.d","a.b.c`; DROP","a b.c.d"])
def test_invalid_table(monkeypatch,name):
    monkeypatch.setenv(ds.TABLE_ENV,name)
    with pytest.raises(ValueError): ds.table_name()

def test_table_from_env(monkeypatch):
    monkeypatch.setenv(ds.TABLE_ENV,"my-proj.ds.usage_rate")
    assert ds.table_name()=="my-proj.ds.usage_rate"

def test_prepare_recomputes_rates():
    f=bq_like()
    f[DATE]=f[DATE].dt.date
    f[list(METRICS)]=0.123
    y=ds.prepare_usage_rate(f)
    assert pd.api.types.is_datetime64_any_dtype(y[DATE])
    for m,(n,d) in METRICS.items():
        expected=y[n].div(y[d].where(y[d]!=0))
        assert y[m].equals(expected) or ((y[m]-expected).abs().fillna(0)<1e-12).all()

def test_prepare_rejects_missing_column():
    with pytest.raises(ValueError,match="Missing columns"):
        ds.prepare_usage_rate(bq_like().drop(columns=["total_count"]))

def test_prepare_rejects_duplicates_nulls_negatives():
    f=bq_like()
    with pytest.raises(ValueError,match="Duplicate"):
        ds.prepare_usage_rate(pd.concat([f,f.head(1)]))
    g=f.copy(); g.loc[g.index[0],DEPARTMENT]=None
    with pytest.raises(ValueError,match="Missing key"):
        ds.prepare_usage_rate(g)
    h=f.copy(); h.loc[h.index[0],"total_plan_qty"]=-1
    with pytest.raises(ValueError,match="Negative"):
        ds.prepare_usage_rate(h)

def test_zero_denominator_is_nan():
    f=bq_like().head(1).copy()
    f[["ordered_count","ordered_unadjusted_count"]]=0
    assert ds.prepare_usage_rate(f)["発注あり・個数"].isna().all()

def test_load_data_bigquery_uses_table_and_columns(monkeypatch):
    seen={}
    class Job:
        def to_dataframe(self): return bq_like()
    class Client:
        def __init__(self,project=None): seen["project"]=project
        def query(self,sql): seen["sql"]=sql; return Job()
    import types,sys as _s
    bq=types.SimpleNamespace(Client=Client)
    monkeypatch.setitem(_s.modules,"google",types.SimpleNamespace(cloud=types.SimpleNamespace(bigquery=bq)))
    monkeypatch.setitem(_s.modules,"google.cloud",types.SimpleNamespace(bigquery=bq))
    monkeypatch.setitem(_s.modules,"google.cloud.bigquery",bq)
    monkeypatch.setenv(ds.SOURCE_ENV,"bigquery")
    monkeypatch.setenv(ds.TABLE_ENV,"p.d.usage_rate")
    monkeypatch.setenv(ds.PROJECT_ENV,"p")
    y=ds.load_data()
    assert seen["project"]=="p"
    assert seen["sql"].startswith("SELECT bu_cd, bu_name, yr_ssn,") and seen["sql"].endswith("FROM `p.d.usage_rate`")
    assert len(y)==50
