import os
import re

import pandas as pd

from data_logic import ADDITIVE, DATE, DEPARTMENT, KEYS, aggregate, generate, summarize

SOURCE_ENV = "DATA_SOURCE"            # synthetic（既定）または bigquery
TABLE_ENV = "USAGE_RATE_TABLE"        # project.dataset.table 形式
PROJECT_ENV = "GCP_PROJECT"           # 省略時は実行環境の既定プロジェクト
DEFAULT_TABLE = "fr-dev-age.dev_tdse_cpp_retrospective.usage_rate"
TABLE_PATTERN = re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_]+\.[A-Za-z0-9_]+$")
GROUP_KEYS = KEYS + [DEPARTMENT]
# 02の出力のうち画面が使う列。活用率は分子・分母から再計算するため読み込まない。
COLUMNS = GROUP_KEYS + ADDITIVE


def source_name():
    value = os.environ.get(SOURCE_ENV, "synthetic").strip().lower()
    if value not in ("synthetic", "bigquery"):
        raise ValueError(f"{SOURCE_ENV} must be 'synthetic' or 'bigquery': {value}")
    return value


def table_name():
    value = os.environ.get(TABLE_ENV, DEFAULT_TABLE).strip()
    if not TABLE_PATTERN.match(value):
        raise ValueError(f"{TABLE_ENV} must be project.dataset.table: {value}")
    return value


def source_label():
    return "サンプル" if source_name() == "synthetic" else "BigQuery"


def prepare_usage_rate(frame):
    """02の出力を画面用の集計形式に検証・変換する。"""
    missing = [c for c in COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")
    x = frame[COLUMNS].copy()
    if x[GROUP_KEYS].isna().any().any():
        raise ValueError("Missing key or attribute values")
    if x.duplicated(GROUP_KEYS).any():
        raise ValueError("Duplicate usage_rate keys")
    x[DATE] = pd.to_datetime(x[DATE])
    x[ADDITIVE] = x[ADDITIVE].apply(pd.to_numeric)
    if x[ADDITIVE].isna().any().any():
        raise ValueError("Missing numerators or denominators")
    if (x[ADDITIVE] < 0).any().any():
        raise ValueError("Negative numerators or denominators")
    return aggregate(x, GROUP_KEYS)


def read_bigquery():
    from google.cloud import bigquery  # 本番モードでのみ必要

    client = bigquery.Client(project=os.environ.get(PROJECT_ENV) or None)
    sql = f"SELECT {', '.join(COLUMNS)} FROM `{table_name()}`"
    return client.query(sql).to_dataframe()


def load_data():
    if source_name() == "synthetic":
        return summarize(generate(), by_department=True)
    return prepare_usage_rate(read_bigquery())
