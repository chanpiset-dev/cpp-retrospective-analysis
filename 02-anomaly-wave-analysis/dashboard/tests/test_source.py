import pytest
from dashboard import data_source as ds
from dashboard.sample.dummy_data import synthetic


def test_sql():
    sql = ds.query_sql("my-project.ds.table")
    assert "WHERE snapshot_week = @snapshot_week" in sql
    assert "WEEK(MONDAY)" in sql and "SELECT *" not in sql
    for name in ["a.b", "a.b.c` UNION ALL SELECT 1", ""]:
        with pytest.raises(ValueError):
            ds.query_sql(name)


def test_mocked_cache(monkeypatch):
    calls = []

    def read(*args):
        calls.append(args)
        return synthetic(1)

    monkeypatch.setattr(ds, "read_bigquery", read)
    monkeypatch.setenv("DATA_SOURCE", "bigquery")
    monkeypatch.setenv("TASK_I_TABLE", "project.dataset.test")
    monkeypatch.setenv("TASK_I_SNAPSHOT", "2025-08-25")
    x = ds.load_data(refresh=True)
    x["reason"] = "変更"
    assert not ds.load_data().reason.eq("変更").any()
    assert len(calls) == 1
    ds.load_data(refresh=True)
    assert len(calls) == 2
    monkeypatch.setenv("TASK_I_SNAPSHOT", "2025-08-26")
    with pytest.raises(ValueError, match="断面"):
        ds.load_data()
    ds._cached.clear()


def test_safe_source(monkeypatch):
    monkeypatch.setattr(
        ds, "read_bigquery", lambda *args: pytest.fail("unexpected query")
    )
    monkeypatch.delenv("DATA_SOURCE", raising=False)
    assert not ds.load_data().empty
    monkeypatch.setenv("DATA_SOURCE", "other")
    with pytest.raises(ValueError):
        ds.load_data()


def test_query_contract_with_local_types(monkeypatch):
    from decimal import Decimal
    from unittest.mock import Mock

    import db_dtypes
    from google.cloud import bigquery

    raw = synthetic(1).convert_dtypes()
    for col in ["sales_week", "snapshot_week", "eligible_min_sale_st_date"]:
        raw[col] = raw[col].astype(db_dtypes.DateDtype())
    raw["adjst_val"] = raw.adjst_val.map(lambda v: Decimal(str(v)))
    client = Mock()
    client.query.return_value.to_dataframe.return_value = raw
    monkeypatch.setattr(bigquery, "Client", lambda project: client)
    day = ds.date(2025, 8, 25)
    x = ds.prepare(ds.read_bigquery("dev", "dev.ds.table", day))
    assert len(x) == len(raw)
    (param,) = client.query.call_args.kwargs["job_config"].query_parameters
    assert (param.name, param.type_, param.value) == ("snapshot_week", "DATE", day)
