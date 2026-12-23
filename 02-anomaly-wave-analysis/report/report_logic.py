"""②-i 本番レポートの集計・チェック。SQLの実行と、描画に渡すDataFrameの整形を担う。"""
from pathlib import Path

import numpy as np
import pandas as pd

SQL_DIR = Path(__file__).resolve().parent / "sql"
INTERMEDIATE_SQL = SQL_DIR.parent.parent / "sql" / "01_task_i_intent.sql"
DEFAULT_TABLE = "fr-dev-age.dev_tdse_cpp_retrospective.task_ii_i_sls_sum_weekly_adjustment"
SQL_TABLE_IN_FILE = "fr-dev-age.dev_tdse_cpp_retrospective.task_ii_i_sls_sum_weekly_adjustment"

TOTAL = "全事業"
BU_ORDER = ["JP", "CN", "US", "KR", "EU", "TW"]
SEASONS = ["26Sp", "26Su"]
BAND_LABELS = ["<0.5", "0.5-0.7", "0.7-0.9", "0.9-1.1", "1.1-1.3", "1.3-1.5", "1.5-2", "2-3", "3-5", ">=5", "欠損"]
REASON_LABELS = ["通常範囲", "同値3週以上連続", "限定・売変", "意思入れ候補", "指数欠損"]
PEAK_NEAR_WEEKS = 2

# 名前 -> (SQLファイル, 必須列)
QUERIES = {
    "index_band": ("q1_index_band.sql", ["bu_cd", "bu_name", "yrssn", "sales_week", "index_band", "sls_sum_cnt", "candidate_sls_sum_cnt", "total_sls_sum_cnt", "total_candidate_sls_sum_cnt",
                                                     "sls_qty_sum", "candidate_sls_qty_sum", "total_sls_qty_sum", "total_candidate_sls_qty_sum"]),
    "reason": ("q2_reason.sql", ["bu_cd", "bu_name", "yrssn", "sales_week", "reason", "sls_sum_cnt", "total_sls_sum_cnt"]),
    "direction": ("q3_candidate_direction.sql", ["bu_cd", "bu_name", "yrssn", "index_direction", "adjst_band", "candidate_week_cnt", "candidate_sls_sum_cnt", "adjst_p50"]),
    "peak_offset": ("q4_peak_offset.sql", ["bu_cd", "bu_name", "yrssn", "weeks_from_peak", "candidate_up_cnt", "candidate_down_cnt", "candidate_week_cnt", "classified_week_cnt", "noncandidate_week_cnt", "promo_week_cnt", "normal_week_cnt", "flat_week_cnt", "missing_week_cnt", "total_week_cnt"]),
    "summary": ("q5_summary.sql", ["bu_cd", "bu_name", "yrssn", "dept_cd_name", "sls_sum_cnt", "candidate_sls_sum_cnt", "candidate_near_peak_sls_sum_cnt", "up_sls_sum_cnt", "down_sls_sum_cnt", "both_sls_sum_cnt", "multi_peak_sls_sum_cnt", "candidate_week_cnt", "total_week_cnt", "total_sls_qty", "candidate_sls_qty", "median_candidate_deviation"]),
    "dept_reason": ("q6_dept_reason.sql", ["bu_cd", "bu_name", "yrssn", "dept_cd_name", "sales_week", "sls_sum_cnt", "candidate_sls_sum_cnt", "promo_sls_sum_cnt", "flat_sls_sum_cnt", "normal_sls_sum_cnt"]),
    "weeks_dist": ("q8_candidate_weeks_dist.sql", ["bu_cd", "bu_name", "yrssn", "candidate_weeks_bucket", "candidate_sls_sum_cnt"]),
    "detail": ("q7_top_n_detail.sql", ["bu_cd", "bu_name", "yrssn", "dept_cd_name", "sls_sum_id", "qty_rank", "rank_qty", "sales_week", "sls_qty", "adjst_val", "reason", "is_intent_candidate", "is_peak_week", "is_near_peak"]),
}
ADJST_BANDS = ["<0.5", "0.5-0.7", "0.7-0.9", "1.1-1.3", "1.3-1.5", "1.5-2", "2-3", "3-5", ">=5"]
WEEKS_BUCKETS = ["1週", "2週", "3-4週", "5週以上"]
RANK_EXPR = {"total": "SUM(sls_qty)", "peak": "MAX(sls_qty)"}
DATE_COLUMNS = ["sales_week"]


def read_sql(file, **fmt):
    return (SQL_DIR / file).read_text(encoding="utf-8").format(**fmt)


def intermediate_sql(table):
    """中間テーブル作成SQL。出力先テーブル名を設定値に差し替える。"""
    return INTERMEDIATE_SQL.read_text(encoding="utf-8").replace(SQL_TABLE_IN_FILE, table)


def prepare(name, frame):
    """必須列の検証と型変換。"""
    missing = [c for c in QUERIES[name][1] if c not in frame.columns]
    if missing:
        raise ValueError(f"{name}: 列が足りません {missing}")
    x = frame.copy()
    for col in x.columns:  # BigQuery由来の拡張型・object型を通常の型へ
        dtype = x[col].dtype
        if pd.api.types.is_bool_dtype(dtype) and str(dtype) == "boolean":
            x[col] = x[col].fillna(False).astype(bool)
        elif pd.api.types.is_numeric_dtype(dtype) and str(dtype) not in ("int64", "float64"):
            x[col] = x[col].astype("int64") if pd.api.types.is_integer_dtype(dtype) and not x[col].isna().any() \
                else x[col].astype("float64")
        elif dtype == object and col not in ("bu_cd", "bu_name", "yrssn", "dept_cd_name", "sls_sum_id",
                                              "index_band", "reason", "index_direction", "sales_week"):
            try:
                x[col] = pd.to_numeric(x[col])
            except (ValueError, TypeError):
                pass
    x["bu_cd"] = x["bu_cd"].astype(str).str.zfill(2)
    for col in DATE_COLUMNS:
        if col in x.columns:
            x[col] = pd.to_datetime(x[col])
    return x


def run_queries(client, table, top_n=10, rank_by="total", top_n_per_dept=1):
    """BigQueryで集計クエリを実行し、名前->DataFrameの辞書を返す。"""
    from google.cloud import bigquery

    frames = {}
    for name, (file, _) in QUERIES.items():
        sql = read_sql(file, table=table, rank_expr=RANK_EXPR[rank_by])
        if name == "detail" and top_n <= 0:
            continue
        config = bigquery.QueryJobConfig(
            query_parameters=[bigquery.ScalarQueryParameter("top_n", "INT64", int(top_n)),
                              bigquery.ScalarQueryParameter("top_n_per_dept", "INT64", int(top_n_per_dept))]
            if name == "detail" else []
        )
        frames[name] = prepare(name, client.query(sql, job_config=config).to_dataframe())
    return frames


def check_frames(frames):
    """集計結果の整合性チェック。すべてTrueであること。"""
    checks = {}
    for key in ("index_band", "reason"):
        f = frames[key]
        got = f.groupby(["bu_cd", "yrssn", "sales_week"])["sls_sum_cnt"].sum()
        tot = f.groupby(["bu_cd", "yrssn", "sales_week"])["total_sls_sum_cnt"].first()
        checks[f"{key}: セル合計=週の集約数"] = bool((got == tot).all())
    checks["図1b: 候補の集約数 <= 集約数"] = bool((frames["index_band"].candidate_sls_sum_cnt <= frames["index_band"].sls_sum_cnt).all())
    ib = frames["index_band"]
    checks["図1q: 数量のセル合計=週の数量"] = bool(np.allclose(
        ib.groupby(["bu_cd", "yrssn", "sales_week"])["sls_qty_sum"].sum(),
        ib.groupby(["bu_cd", "yrssn", "sales_week"])["total_sls_qty_sum"].first()))
    checks["図1bq: 候補の数量 <= 数量"] = bool((ib.candidate_sls_qty_sum <= ib.sls_qty_sum + 1e-6).all())
    checks["図1と図2の週の集約数が一致"] = bool(
        frames["index_band"].groupby(["bu_cd", "yrssn", "sales_week"])["total_sls_sum_cnt"].first()
        .equals(frames["reason"].groupby(["bu_cd", "yrssn", "sales_week"])["total_sls_sum_cnt"].first())
    )
    s = frames["summary"]
    checks["候補あり集約数 <= 集約数"] = bool((s.candidate_sls_sum_cnt <= s.sls_sum_cnt).all())
    checks["ピーク近傍の候補あり <= 候補あり"] = bool((s.candidate_near_peak_sls_sum_cnt <= s.candidate_sls_sum_cnt).all())
    checks["事業×シーズンが想定内"] = bool(set(s.yrssn) <= set(SEASONS))
    checks["候補の方向別件数 = 候補週数(図4)"] = bool(
        (frames["peak_offset"][["candidate_up_cnt", "candidate_down_cnt"]].sum(axis=1)
         == frames["peak_offset"].candidate_week_cnt).all()
    )
    return checks


def bu_list(frame):
    """事業の表示順（BU_ORDER優先）。全事業の行は除く。"""
    present = [b for b in dict.fromkeys(frame["bu_name"]) if b != TOTAL]
    return [b for b in BU_ORDER if b in present] + [b for b in present if b not in BU_ORDER]


def with_total_ratio(frame, category, order, count_col="sls_sum_cnt", total_col="total_sls_sum_cnt"):
    """週×区分の比率。事業ごと＋全事業（件数を合算してから割合を出す）。

    count_col / total_col で分子・分母の列を選ぶ（図1bは candidate_sls_sum_cnt）。
    戻り値の列: bu_name, yrssn, sales_week, category, sls_sum_cnt, total_sls_sum_cnt, ratio
    """
    f = frame[["bu_name", "yrssn", "sales_week", category, count_col, total_col]].rename(
        columns={category: "category", count_col: "sls_sum_cnt", total_col: "total_sls_sum_cnt"})
    cols = ["bu_name", "yrssn", "sales_week", "category"]
    per_bu = f[cols + ["sls_sum_cnt", "total_sls_sum_cnt"]]
    totals = f.drop_duplicates(["bu_name", "yrssn", "sales_week"]).groupby(["yrssn", "sales_week"], as_index=False)["total_sls_sum_cnt"].sum()
    counts = f.groupby(["yrssn", "sales_week", "category"], as_index=False)["sls_sum_cnt"].sum()
    all_bu = counts.merge(totals, on=["yrssn", "sales_week"])
    all_bu["bu_name"] = TOTAL
    out = pd.concat([per_bu, all_bu[cols + ["sls_sum_cnt", "total_sls_sum_cnt"]]], ignore_index=True)
    out["ratio"] = out["sls_sum_cnt"] / out["total_sls_sum_cnt"].where(out["total_sls_sum_cnt"] > 0)
    out["category"] = pd.Categorical(out["category"], order, ordered=True)
    return out


def summarize(summary, by=("bu_name", "yrssn")):
    """表F: 集約単位のサマリー。部門を合算して率は分子・分母から再計算する。"""
    by = list(by)
    s = summary.groupby(by, as_index=False).agg(
        sls_sum_cnt=("sls_sum_cnt", "sum"),
        candidate_sls_sum_cnt=("candidate_sls_sum_cnt", "sum"),
        candidate_near_peak_sls_sum_cnt=("candidate_near_peak_sls_sum_cnt", "sum"),
        up_sls_sum_cnt=("up_sls_sum_cnt", "sum"),
        both_sls_sum_cnt=("both_sls_sum_cnt", "sum"),
        down_sls_sum_cnt=("down_sls_sum_cnt", "sum"),
        multi_peak_sls_sum_cnt=("multi_peak_sls_sum_cnt", "sum"),
        candidate_week_cnt=("candidate_week_cnt", "sum"),
        total_week_cnt=("total_week_cnt", "sum"),
        total_sls_qty=("total_sls_qty", "sum"),
        candidate_sls_qty=("candidate_sls_qty", "sum"),
        median_candidate_deviation=("median_candidate_deviation", "median"),
    )
    s["候補あり集約率"] = s.candidate_sls_sum_cnt / s.sls_sum_cnt
    s["候補週率"] = s.candidate_week_cnt / s.total_week_cnt
    s["ピーク近傍に候補あり率"] = s.candidate_near_peak_sls_sum_cnt / s.sls_sum_cnt
    s["候補あり数量シェア"] = s.candidate_sls_qty / s.total_sls_qty
    s["上方の候補ありシェア"] = s.up_sls_sum_cnt / s.candidate_sls_sum_cnt
    return s


def dept_week_rates(dept_reason, by=("yrssn", "dept_cd_name", "sales_week")):
    """部門×週の候補率（事業を合算）。"""
    g = dept_reason.groupby(list(by), as_index=False)[["sls_sum_cnt", "candidate_sls_sum_cnt"]].sum()
    g["candidate_ratio"] = g.candidate_sls_sum_cnt / g.sls_sum_cnt
    return g
