"""②-i 本番レポートの集計・チェック。SQLの実行と、描画に渡すDataFrameの整形を担う。"""
from pathlib import Path

from . import index_distribution as dist
import numpy as np
import pandas as pd

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"
INTERMEDIATE_SQL = SQL_DIR.parent.parent / "sql" / "01_task_i_intent.sql"
DEFAULT_TABLE = "fr-dev-age.dev_tdse_cpp_retrospective.task_ii_i_sls_sum_weekly_adjustment"
SQL_TABLE_IN_FILE = "fr-dev-age.dev_tdse_cpp_retrospective.task_ii_i_sls_sum_weekly_adjustment"

TOTAL = "全事業"
BU_ORDER = ["UQJP", "FRCN", "UQUS", "FRLK", "UQEU", "UQTW"]
SEASONS = ["26Sp", "26Su"]
BAND_LABELS = ["<0.5", "0.5-0.7", "[0.7,0.9]", "(0.9,1.1)", "1.1-1.3", "1.3-1.5", "1.5-2", "2-3", "3-5", ">=5"]
REASON_LABELS = ["通常範囲", "同値3週以上連続", "限定・売変", "意思入れあり", "計画数量ゼロ"]
PEAK_NEAR_WEEKS = 2

# 名前 -> (SQLファイル, 必須列)
QUERIES = {
    "core": ("q14_core_category.sql", "bu_cd bu_name yrssn dept_cd_name core_category period_id items adjusted_items weeks adjusted up_n down_n plan_qty".split()),
    "context": ("q12_context.sql", "bu_cd bu_name yrssn view_id pos flag band n current_n outside_n hits up_n down_n high_n extreme_n median_idx".split()),
    "runs": ("q13_runs.sql", "bu_cd bu_name yrssn view_id pos band exact_idx n items_n sum_w longest half_n full_n one_n".split()),
    "periods": ("q11_periods.sql", ["bu_cd", "bu_name", "yrssn", "period_id", "items", "adjusted_items",
        "weeks", "adjusted", "up_n", "down_n", "high_n", "extreme_n", "median_idx", "promo_n", "eligible_n", "eligible_adjusted"]),
    "distribution": ("q0_index_distribution.sql", dist.COLUMNS),
    "index_band": ("q1_index_band.sql", ["bu_cd", "bu_name", "yrssn", "sales_week", "index_band", "sls_sum_cnt", "adjusted_count", "total_sls_sum_cnt", "total_adjusted_count",
                                                     "sls_qty_sum", "adjusted_plan_qty_sum", "total_plan_qty_sum", "total_adjusted_plan_qty_sum",
                                                     "index_sum", "adjusted_index_sum", "qty_index_sum", "adjusted_qty_index_sum", "adjusted_median"]),
    "cohort": ("q10_adjusted_cohort.sql", ["bu_cd", "bu_name", "yrssn", "sales_week", "weeks_from_start",
                "cohort_count", "adjusted_count", "cohort_plan_qty_sum", "cohort_mean", "cohort_weighted", "cohort_median"]),
    "launch": ("q9_launch_week.sql", ["bu_cd", "bu_name", "yrssn", "weeks_from_start", "sls_sum_cnt", "promo_week_cnt", "normal_week_cnt", "flat_week_cnt", "zero_week_cnt",
                "adjusted_count", "up_count", "down_count", "adjusted_plan_qty_sum",
                "adjusted_mean", "adjusted_weighted", "adjusted_median"]),
    "reason": ("q2_reason.sql", ["bu_cd", "bu_name", "yrssn", "sales_week", "reason", "sls_sum_cnt", "total_sls_sum_cnt"]),
    "direction": ("q3_candidate_direction.sql", ["bu_cd", "bu_name", "yrssn", "index_direction", "adjst_band", "adjusted_week_count", "adjusted_count", "adjst_p50"]),
    "peak_offset": ("q4_peak_offset.sql", ["bu_cd", "bu_name", "yrssn", "weeks_from_peak",
        "cohort_count", "cohort_plan_qty_sum", "cohort_mean", "cohort_weighted", "cohort_median",
        "adjusted_plan_qty_sum", "adjusted_mean", "adjusted_weighted", "adjusted_median", "adjusted_up_cnt", "adjusted_down_cnt", "adjusted_week_count", "unadjusted_week_count", "promo_week_cnt", "normal_week_cnt", "flat_week_cnt", "zero_week_cnt", "plan_week_count"]),
    "summary": ("q5_summary.sql", ["bu_cd", "bu_name", "yrssn", "dept_cd_name", "sls_sum_cnt", "adjusted_count", "adjusted_near_peak_sls_sum_cnt", "up_sls_sum_cnt", "down_sls_sum_cnt", "both_sls_sum_cnt", "multi_peak_sls_sum_cnt", "adjusted_week_count", "plan_week_count", "total_plan_qty", "adjusted_plan_qty", "median_adjusted_deviation"]),
    "dept_reason": ("q6_dept_reason.sql", ["bu_cd", "bu_name", "yrssn", "dept_cd_name", "sales_week", "sls_sum_cnt", "adjusted_count", "zero_sls_sum_cnt", "promo_sls_sum_cnt", "flat_sls_sum_cnt", "normal_sls_sum_cnt"]),
    "weeks_dist": ("q8_candidate_weeks_dist.sql", ["bu_cd", "bu_name", "yrssn", "adjusted_week_count", "adjusted_count"]),
    "detail": ("q7_top_n_detail.sql", ["bu_cd", "bu_name", "yrssn", "dept_cd_name", "sls_sum_id", "qty_rank", "rank_qty", "sales_week", "sls_qty", "adjst_val", "reason", "is_adjusted", "is_peak_week", "is_near_peak"]),
}
ADJST_BANDS = ["<0.5", "0.5-0.7", "[0.7,0.9]", "1.1-1.3", "1.3-1.5", "1.5-2", "2-3", "3-5", ">=5"]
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
                                              "core_category", "index_band", "reason", "index_direction", "sales_week"):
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
    checks["図1d: 意思入れありの集約数 <= 集約数"] = bool((frames["index_band"].adjusted_count <= frames["index_band"].sls_sum_cnt).all())
    ib = frames["index_band"]
    checks["図1b: 数量のセル合計=週の数量"] = bool(np.allclose(
        ib.groupby(["bu_cd", "yrssn", "sales_week"])["sls_qty_sum"].sum(),
        ib.groupby(["bu_cd", "yrssn", "sales_week"])["total_plan_qty_sum"].first()))
    checks["図1e: 意思入れありの数量 <= 数量"] = bool((ib.adjusted_plan_qty_sum <= ib.sls_qty_sum + 1e-6).all())
    checks["図1aと図2の週の集約数が一致"] = bool(
        frames["index_band"].groupby(["bu_cd", "yrssn", "sales_week"])["total_sls_sum_cnt"].first()
        .equals(frames["reason"].groupby(["bu_cd", "yrssn", "sales_week"])["total_sls_sum_cnt"].first())
    )
    s = frames["summary"]
    checks["意思入れあり集約数 <= 集約数"] = bool((s.adjusted_count <= s.sls_sum_cnt).all())
    checks["ピーク近傍の意思入れあり <= 意思入れあり"] = bool((s.adjusted_near_peak_sls_sum_cnt <= s.adjusted_count).all())
    checks["事業×シーズンが想定内"] = bool(set(s.yrssn) <= set(SEASONS))
    checks["意思入れありの方向別件数 = 意思入れあり週数(図4a)"] = bool(
        (frames["peak_offset"][["adjusted_up_cnt", "adjusted_down_cnt"]].sum(axis=1)
         == frames["peak_offset"].adjusted_week_count).all()
    )
    p = frames["peak_offset"]
    checks["意思入れあり＋なし＝全対象週"] = bool(
        (p.adjusted_week_count + p.unadjusted_week_count == p.plan_week_count).all())
    checks["なしの4条件の合計"] = bool(
        (p.unadjusted_week_count == p.zero_week_cnt + p.normal_week_cnt + p.flat_week_cnt + p.promo_week_cnt).all())
    d = frames["direction"]
    checks["図3の全件が表示区分内"] = bool(d.adjst_band.isin(ADJST_BANDS).all())
    checks["図3と表Fの意思入れあり週数"] = bool(
        d.loc[d.bu_name != TOTAL, "adjusted_week_count"].sum() == s.adjusted_week_count.sum())
    dist8 = frames["weeks_dist"]
    detail8 = dist8[dist8.bu_name != TOTAL]
    keys8 = ["bu_cd", "yrssn"]
    checks["図8の週数は正の整数"] = bool(
        (dist8.adjusted_week_count.ge(1) & dist8.adjusted_week_count.mod(1).eq(0)).all())
    for col, weights in [("adjusted_count", detail8.adjusted_count),
                         ("adjusted_week_count", detail8.adjusted_count * detail8.adjusted_week_count)]:
        expected = s.groupby(keys8)[col].sum()
        actual = detail8.assign(freq=weights).groupby(keys8).freq.sum()
        checks["図8と表Fの一致 " + col] = bool(
            actual.sub(expected, fill_value=0).eq(0).all())
    by_week = ["yrssn", "adjusted_week_count"]
    totals = dist8[dist8.bu_name == TOTAL].groupby(by_week).adjusted_count.sum()
    checks["図8の全事業と事業別の合計が一致"] = bool(
        detail8.groupby(by_week).adjusted_count.sum().sub(totals, fill_value=0).eq(0).all())
    bins = frames["distribution"]
    keys = ["bu_cd", "yrssn"]
    for col in ("plan_week_count", "adjusted_week_count"):
        checks[f"図0aと表Fの {col} が一致"] = bool(
            bins.groupby(keys)[col].sum().eq(s.groupby(keys)[col].sum()).all())
    checks["図0bの時期別件数"] = bool((bins.pre_count + bins.early_count + bins.later_count == bins.adjusted_week_count).all())
    checks["図0aの区分が有効"] = bool(bins.bin_id.isin(range(len(dist.BINS))).all())
    launch = frames["launch"]
    checks["図1iの上方＋下方＝意思入れあり"] = bool(
        (launch.up_count + launch.down_count).eq(launch.adjusted_count).all())
    checks["図1iの相対週が一意で分母が有効"] = bool(
        not launch.duplicated(keys + ["weeks_from_start"]).any()
        and launch.weeks_from_start.notna().all() and launch.sls_sum_cnt.gt(0).all()
        and launch.adjusted_count.le(launch.sls_sum_cnt).all())
    for frame, label in [(ib, "図1h"), (launch, "図1j")]:
        count = frame.total_adjusted_count if label == "図1h" else frame.adjusted_count
        checks[label + "の中央値の有無と件数が一致"] = bool(frame.adjusted_median.notna().eq(count.gt(0)).all())
    for col in ["sls_sum_cnt", "adjusted_count", "adjusted_plan_qty_sum"]:
        a, b = ib.groupby(keys)[col].sum(), launch.groupby(keys)[col].sum()
        checks["暦週と相対週の合計が一致 " + col] = bool(a.index.equals(b.index) and np.allclose(a, b))
    cohort = frames["cohort"]
    checks["図1k・1lの週軸と集約数"] = bool(
        (cohort.sales_week.isna() ^ cohort.weeks_from_start.isna()).all()
        and cohort.adjusted_count.le(cohort.cohort_count).all()
        and cohort.cohort_median.notna().eq(cohort.cohort_count.gt(0)).all())
    for axis, label, source in [("sales_week", "図1k", ib), ("weeks_from_start", "図1l", launch)]:
        part = cohort.dropna(subset=[axis])
        observed = part.set_index(keys + [axis]).adjusted_count.sort_index()
        ref = source.groupby(keys + [axis]).adjusted_count.sum()
        checks[label + "の週別意思入れあり数"] = bool(observed.index.equals(ref.index) and observed.eq(ref).all())
        qty = part.groupby(keys).cohort_plan_qty_sum.sum()
        expected = s.groupby(keys).adjusted_plan_qty.sum()
        checks[label + "と表Fのあり集約の全期間数量"] = bool(
            qty.index.equals(expected.index) and np.allclose(qty, expected))
    periods = frames["periods"]
    checks["期間比較：方向・件数・補足分母"] = bool((
        (periods.up_n + periods.down_n == periods.adjusted)
        & (periods.adjusted <= periods.weeks) & (periods.adjusted_items <= periods["items"])
        & (periods.extreme_n <= periods.high_n) & (periods.high_n <= periods.up_n)
        & (periods.eligible_adjusted == periods.adjusted) & (periods.eligible_adjusted <= periods.eligible_n)
    ).all())
    checks["販売開始：判定区分の合計"] = bool(launch[["promo_week_cnt","normal_week_cnt","flat_week_cnt",
        "zero_week_cnt","adjusted_count"]].sum(axis=1).eq(launch.sls_sum_cnt).all())
    for i, part in enumerate([launch, launch[launch.weeks_from_start.between(0,3)],
                              p[p.weeks_from_peak.abs() <= PEAK_NEAR_WEEKS]]):
        cols = ["sls_sum_cnt","adjusted_count","up_count","down_count"] if i < 2 else [
            "plan_week_count","adjusted_week_count","adjusted_up_cnt","adjusted_down_cnt"]
        ref = part.groupby(keys)[cols].sum()
        data = periods[periods.period_id == i]
        got = data[data.bu_name != TOTAL].set_index(keys).sort_index()[["weeks","adjusted","up_n","down_n"]]
        total = data[data.bu_name == TOTAL].set_index("yrssn").sort_index()[got.columns]
        sums = got.groupby(level="yrssn").sum()
        checks[f"期間比較 {i}：事業別と全事業の件数"] = bool(
            ref.index.equals(got.index) and np.array_equal(ref.values, got.values)
            and sums.index.equals(total.index) and np.array_equal(sums.values, total.values))
    ctx, runs = frames["context"], frames["runs"]
    checks["補足：方向と件数"] = bool(((ctx.hits == ctx.up_n+ctx.down_n) & (ctx.hits<=ctx.outside_n)
        & (ctx.current_n<=ctx.hits) & (ctx.hits<=ctx.n)).all())
    base = periods[periods.period_id==0].set_index(keys).sort_index()
    phase = ctx[ctx.view_id==3].groupby(keys)[["n","hits"]].sum()
    checks["図11：対象と判定は全期間に一致"] = bool(phase.index.equals(base.index)
        and np.array_equal(phase.values,base[["weeks","adjusted"]].values))
    counts = runs.groupby(keys+["view_id"]).n.sum().unstack()
    weeks = runs[runs.view_id==0].groupby(keys).sum_w.sum()
    checks["図10：区間の合計週数と最大区間の集約数"] = bool(weeks.index.equals(base.index)
        and weeks.eq(base.weeks).all() and counts[1].eq(base["items"]).all() and counts[2].eq(base["items"]).all())
    core = frames["core"]
    dims = ["bu_cd", "yrssn", "period_id"]
    counts = ["items", "adjusted_items", "weeks", "adjusted", "up_n", "down_n"]
    actual = core.groupby(dims)[counts].sum().sort_index()
    expected = periods[periods.bu_cd != "99"].set_index(dims)[counts].sort_index()
    checks["図12と図3aの期間別件数が一致"] = actual.astype(float).equals(expected.astype(float))
    checks["図12の方向内訳とキー"] = (not core.duplicated(dims + ["dept_cd_name", "core_category"]).any()
                                  and (core.up_n + core.down_n == core.adjusted).all())
    return checks


def bu_list(frame):
    """事業の表示順（BU_ORDER優先）。全事業の行は除く。"""
    present = [b for b in dict.fromkeys(frame["bu_name"]) if b != TOTAL]
    return [b for b in BU_ORDER if b in present] + [b for b in present if b not in BU_ORDER]


def with_total_ratio(frame, category, order, count_col="sls_sum_cnt", total_col="total_sls_sum_cnt"):
    """週×区分の比率。事業ごと＋全事業（件数を合算してから割合を出す）。

    count_col / total_col で分子・分母の列を選ぶ（図1dは adjusted_count）。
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
        adjusted_count=("adjusted_count", "sum"),
        adjusted_near_peak_sls_sum_cnt=("adjusted_near_peak_sls_sum_cnt", "sum"),
        up_sls_sum_cnt=("up_sls_sum_cnt", "sum"),
        both_sls_sum_cnt=("both_sls_sum_cnt", "sum"),
        down_sls_sum_cnt=("down_sls_sum_cnt", "sum"),
        multi_peak_sls_sum_cnt=("multi_peak_sls_sum_cnt", "sum"),
        adjusted_week_count=("adjusted_week_count", "sum"),
        plan_week_count=("plan_week_count", "sum"),
        total_plan_qty=("total_plan_qty", "sum"),
        adjusted_plan_qty=("adjusted_plan_qty", "sum"),
        median_adjusted_deviation=("median_adjusted_deviation", "median"),
    )
    s["意思入れあり集約率"] = s.adjusted_count / s.sls_sum_cnt
    s["意思入れ率"] = s.adjusted_week_count / s.plan_week_count
    s["ピーク近傍の意思入れあり集約率"] = s.adjusted_near_peak_sls_sum_cnt / s.sls_sum_cnt
    s["意思入れあり数量シェア"] = s.adjusted_plan_qty / s.total_plan_qty
    s["上方調整を含む集約の割合"] = s.up_sls_sum_cnt / s.adjusted_count
    return s


def dept_week_rates(dept_reason, by=("yrssn", "dept_cd_name", "sales_week")):
    """部門×週の意思入れ率（事業を合算）。"""
    g = dept_reason.groupby(list(by), as_index=False)[["sls_sum_cnt", "adjusted_count"]].sum()
    g["adjustment_rate"] = g.adjusted_count / g.sls_sum_cnt
    return g


def weekly_trends(bands):
    """区分別の加算可能な列だけを合算。週合計列は各区分に反復されるので使わない。"""
    cols = ["sls_qty_sum", "adjusted_plan_qty_sum", "sls_sum_cnt", "adjusted_count",
            "index_sum", "adjusted_index_sum", "qty_index_sum", "adjusted_qty_index_sum"]
    # 同じ週の中央値が各指数帯に繰り返されるため、1件だけ採用する。
    w = bands.groupby(["bu_name", "yrssn", "sales_week"], as_index=False).agg(
        {**dict.fromkeys(cols, "sum"), "adjusted_median": "first"})
    for prefix, qty, count in [("", "sls_qty_sum", "sls_sum_cnt"),
                               ("adjusted_", "adjusted_plan_qty_sum", "adjusted_count")]:
        w[prefix + "weighted"] = w[prefix + "qty_index_sum"] / w[qty].where(w[qty] > 0)
        w[prefix + "mean"] = w[prefix + "index_sum"] / w[count].where(w[count] > 0)
    return w
