"""明示的に bigquery を選んだ場合のみ、指定断面を読み込む。"""

import os
import re
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from .data_logic import prepare
from .sample.dummy_data import synthetic

SQL = (Path(__file__).parent / "sql/load_weekly.sql").read_text(encoding="utf-8")


def query_sql(table):
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_]+\.[A-Za-z0-9_]+", table):
        raise ValueError("TASK_I_TABLE は project.dataset.table 形式で指定してください")
    return SQL.format(table=table)


def read_bigquery(project, table, snapshot):
    sql = query_sql(table)
    from google.cloud import bigquery

    config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("snapshot_week", "DATE", snapshot)
        ]
    )
    try:
        client = bigquery.Client(project=project or None)
        return client.query(sql, job_config=config).to_dataframe(
            create_bqstorage_client=False
        )
    except Exception as exc:
        raise RuntimeError(
            "週次データ取得失敗。GCP認証・参照権限・テーブル設定を確認してください"
        ) from exc


@st.cache_data(ttl=6 * 3600, max_entries=4, show_spinner="週次データを取得・検証中…")
def _cached(source, project, table, snapshot, version):
    if source == "synthetic":
        if version == "projection-demo":
            from .sample.dummy_data import projection_demo

            return prepare(projection_demo())
        if version == "weekly-demo-6":
            from .sample.dummy_data import demo_cases

            return prepare(demo_cases())
        if version == "weekly-load-test":
            return prepare(synthetic(n_per_group=71))
        return prepare(synthetic())
    if source != "bigquery":
        raise ValueError("DATA_SOURCE は synthetic または bigquery を指定してください")
    try:
        day = date.fromisoformat(snapshot)
    except ValueError as exc:
        raise ValueError(
            "TASK_I_SNAPSHOT を YYYY-MM-DD 形式で指定してください"
        ) from exc
    x = prepare(read_bigquery(project, table, day))
    if not x.snapshot_week.eq(pd.Timestamp(day)).all():
        raise ValueError("取得した断面が指定日と一致しません")
    return x


def load_data(*, refresh=False):
    source = os.getenv("DATA_SOURCE", "synthetic")
    version = "weekly-v1"
    if source == "synthetic":
        if os.getenv("CPP_MAP_DEMO") == "1":
            version = "projection-demo"
        elif os.getenv("CPP_LOAD_TEST") == "1":
            version = "weekly-load-test"
        elif os.getenv("CPP_DEMO_CASES") == "1":
            version = "weekly-demo-6"
    args = (
        source,
        os.getenv("GCP_PROJECT", ""),
        os.getenv("TASK_I_TABLE", ""),
        os.getenv("TASK_I_SNAPSHOT", ""),
        version,
    )
    if refresh:
        _cached.clear(*args)
    return _cached(*args)
