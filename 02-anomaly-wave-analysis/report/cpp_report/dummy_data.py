"""BigQueryなしで動作確認するためのダミーデータ。

中間テーブル（task_ii_i_sls_sum_weekly_adjustment）と同じ列のDataFrameを作り、
集計SQL（sql/q1〜q7）と同じ形のDataFrameを pandas で導出する。
実データの傾向を表すものではない。
"""
import numpy as np
import pandas as pd

from .report_logic import BAND_LABELS, BU_ORDER, PEAK_NEAR_WEEKS, SEASONS, prepare

BU_CODES = {"UQJP": "01", "FRCN": "03", "UQUS": "04", "FRLK": "05", "UQEU": "07", "UQTW": "10"}
DEPTS = ["11: WOMEN'S TOPS", "12: WOMEN'S BOTTOMS", "21: MEN'S TOPS", "22: MEN'S BOTTOMS",
         "31: KIDS", "41: ACCESSORIES"]
SEASON_START = {"26Sp": "2025-11-03", "26Su": "2025-12-01"}
N_WEEKS = 26


def _band(v):
    if np.isnan(v):
        raise ValueError("adjst_val が欠損しています")
    for limit, label in zip([0.5, 0.7, 0.9, 1.1, 1.3, 1.5, 2, 3, 5], BAND_LABELS):
        if v < limit or v == limit == 0.9:
            return label
    return ">=5"


def make_weekly(n_per_group=40, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for bu in BU_ORDER:
        for yrssn in SEASONS:
            weeks = pd.date_range(SEASON_START[yrssn], periods=N_WEEKS, freq="7D")
            for i in range(n_per_group):
                sid = f"{bu}-{yrssn}-{i:04d}"
                dept = DEPTS[int(rng.integers(len(DEPTS)))]
                scale = rng.lognormal(5.0, 0.8)
                t = np.arange(N_WEEKS)
                peak_at = rng.integers(8, 20)
                qty = scale * np.exp(-((t - peak_at) / 7.0) ** 2) * rng.uniform(0.9, 1.1, N_WEEKS)
                qty = np.round(qty, 1)
                idx = np.ones(N_WEEKS)
                kind = rng.choice(["flat", "spike", "ramp", "plain"], p=[0.2, 0.25, 0.25, 0.3])
                if kind == "spike":
                    pos = int(np.clip(peak_at + rng.integers(-2, 3), 0, N_WEEKS - 1))
                    idx[pos] = rng.choice([0.4, 1.6, 2.5])
                elif kind == "ramp":
                    idx[:3] = rng.choice([0.6, 1.4], size=3)
                elif kind == "flat":
                    start = int(rng.integers(0, N_WEEKS - 4))
                    idx[start:start + 4] = rng.choice([0.7, 1.3])
                prom = np.zeros(N_WEEKS)
                if rng.random() < 0.3:
                    prom[rng.integers(0, N_WEEKS - 2):][:2] = 1
                for w, q, a, p in zip(weeks, qty, idx, prom):
                    rows.append(dict(
                        bu_cd=BU_CODES[bu], bu_name=bu, sls_sum_id=sid, yrssn=yrssn, dept_cd_name=dept, core_category="UT" if i % 7 == 0 else f"商品群{i % 4 + 1}",
                        eligible_min_sale_st_date=weeks[i % 4] + pd.Timedelta(days=2),
                        snapshot_week=pd.Timestamp("2025-08-25"), sales_week=w, adjst_val=a, sls_qty=q,
                        prom_perd=p, mkdn_rtio=0.0,
                    ))
    return derive(pd.DataFrame(rows))


def derive(df):
    """中間テーブルSQLの判定列（reason・ピーク関連）を pandas で再現する。"""
    df = df.sort_values(["bu_cd", "sls_sum_id", "sales_week"]).reset_index(drop=True)
    keys = ["bu_cd", "snapshot_week", "sls_sum_id"]
    df = df[df.groupby(keys).sls_qty.transform("sum") > 0].copy()
    ids = [df[k] for k in keys]
    g = df.groupby(keys, sort=False)
    run_start = (g["adjst_val"].shift() != df["adjst_val"]) | (g["sales_week"].diff().dt.days != 7)
    run_id = run_start.groupby(ids).cumsum()
    df["run_length"] = df.groupby(keys + [run_id])["adjst_val"].transform("size")
    df["index_band"] = df["adjst_val"].map(_band)
    promo = (df.prom_perd.fillna(0) > 0) | (df.mkdn_rtio.fillna(0) > 0)
    normal = (df.adjst_val > 0.9) & (df.adjst_val < 1.1)
    df["reason"] = np.select(
        [df.sls_qty == 0, normal, df.run_length >= 3, promo],
        ["計画数量ゼロ", "通常範囲", "同値3週以上連続", "限定・売変"], "意思入れあり")
    df["is_adjusted"] = df["reason"] == "意思入れあり"
    df["index_deviation"] = (df.adjst_val - 1).abs()
    df["index_direction"] = np.select([df.adjst_val > 1, df.adjst_val < 1], ["上方", "下方"], "中立")
    df["adjusted_plan_peak_qty"] = df.groupby(keys)["sls_qty"].transform("max")
    is_peak = df.sls_qty == df.adjusted_plan_peak_qty
    df["peak_week_count"] = is_peak.groupby(ids).transform("sum")
    off = []
    for _, grp in df.groupby(keys, sort=False):
        peaks = grp.sales_week[grp.sls_qty == grp.adjusted_plan_peak_qty].to_numpy()
        for w in grp.sales_week.to_numpy():
            d = (w - peaks).astype("timedelta64[D]").astype(int)
            best = d[np.abs(d).argmin()]  # 同距離は前のピーク（早い週）を優先。SQLと同じ
            off.append(best // 7)
    df["weeks_from_peak"] = off
    df["is_near_peak"] = df.weeks_from_peak.abs() <= PEAK_NEAR_WEEKS
    df["is_peak_week"] = df.weeks_from_peak == 0
    cand_near = (df.is_adjusted & df.is_near_peak).groupby(ids).transform("any")
    df["is_adjusted_near_peak"] = cand_near
    return df


def cohort_weeks(w):
    keys = ["bu_cd", "bu_name", "yrssn"]
    eligible = w.groupby(keys + ["sls_sum_id"]).is_adjusted.transform("any")
    start = w.eligible_min_sale_st_date.dt.to_period("W-SUN").dt.start_time
    q = w.sls_qty.where(eligible)
    x = w.assign(weeks_from_start=(w.sales_week - start).dt.days // 7,
                 member=w.sls_sum_id.where(eligible), qty=q, idx=w.adjst_val.where(eligible),
                 product=q * w.adjst_val)
    parts = []
    for axis in ["sales_week", "weeks_from_start"]:
        g = x.groupby(keys + [axis], as_index=False).agg(
            cohort_count=("member", "nunique"), adjusted_count=("is_adjusted", "sum"),
            cohort_plan_qty_sum=("qty", "sum"), cohort_mean=("idx", "mean"),
            cohort_median=("idx", "median"), product=("product", "sum"))
        g.loc[g.cohort_count == 0, "cohort_plan_qty_sum"] = np.nan
        total = g.cohort_plan_qty_sum
        g["cohort_weighted"] = g.pop("product") / total.where(total != 0)
        parts.append(g)
    return pd.concat(parts, ignore_index=True)


def launch_weeks(w):
    start = pd.to_datetime(w.eligible_min_sale_st_date).dt.to_period("W-SUN").dt.start_time
    a = w.adjst_val.where(w.is_adjusted)
    q = w.sls_qty.where(w.is_adjusted, 0)
    keys = ["bu_cd", "bu_name", "yrssn", "weeks_from_start"]
    out = w.assign(weeks_from_start=(w.sales_week - start).dt.days // 7,
                   value=a, qty=q, product=a*q, up=a.ge(1.1), down=a.le(.9)).groupby(
        keys, as_index=False).agg(sls_sum_cnt=("sls_sum_id", "size"), adjusted_count=("is_adjusted", "sum"),
            up_count=("up", "sum"), down_count=("down", "sum"), adjusted_plan_qty_sum=("qty", "sum"),
            adjusted_mean=("value", "mean"), adjusted_median=("value", "median"), product=("product", "sum"))
    out["adjusted_weighted"] = out.pop("product") / out.adjusted_plan_qty_sum.where(out.adjusted_plan_qty_sum > 0)
    if "reason" in w:
        reasons = w.assign(weeks_from_start=(w.sales_week - start).dt.days // 7).groupby(keys+["reason"]).size().unstack(fill_value=0)
        for col, label in zip(["promo", "normal", "flat", "zero"], ["限定・売変", "通常範囲", "同値3週以上連続", "計画数量ゼロ"]):
            out[col+"_week_cnt"] = reasons.reindex(columns=[label], fill_value=0)[label].to_numpy()
    return out


def make_frames(top_n=10, rank_by="total", n_per_group=40, seed=0, top_n_per_dept=1):
    """q1〜q7 と同じ形のDataFrame辞書。"""
    w = make_weekly(n_per_group, seed)
    key = ["bu_cd", "bu_name", "yrssn"]

    def grid(cat, labels, order_col, with_adjusted=False):
        tot = w.groupby(key + ["sales_week"]).sls_sum_id.nunique().rename("total_sls_sum_cnt").reset_index()
        cnt = w.groupby(key + ["sales_week", cat]).sls_sum_id.nunique().rename("sls_sum_cnt")
        full = tot.merge(pd.DataFrame({cat: labels, order_col: range(1, len(labels) + 1)}), how="cross")
        full = full.merge(cnt.reset_index(), on=key + ["sales_week", cat], how="left")
        full["sls_sum_cnt"] = full["sls_sum_cnt"].fillna(0).astype(int)
        if with_adjusted:
            qs = w.groupby(key + ["sales_week", cat]).sls_qty.sum().rename("sls_qty_sum")
            qt = w.groupby(key + ["sales_week"]).sls_qty.sum().rename("total_plan_qty_sum")
            full = full.merge(qs.reset_index(), on=key + ["sales_week", cat], how="left").merge(qt.reset_index(), on=key + ["sales_week"], how="left")
            cq = w[w.reason == "意思入れあり"]
            med = cq.groupby(key + ["sales_week"]).adjst_val.median().rename("adjusted_median")
            full = full.join(med, on=key + ["sales_week"])
            cqs = cq.groupby(key + ["sales_week", cat]).sls_qty.sum().rename("adjusted_plan_qty_sum")
            cqt = cq.groupby(key + ["sales_week"]).sls_qty.sum().rename("total_adjusted_plan_qty_sum")
            full = full.merge(cqs.reset_index(), on=key + ["sales_week", cat], how="left").merge(cqt.reset_index(), on=key + ["sales_week"], how="left")
            qcols = ["sls_qty_sum", "adjusted_plan_qty_sum", "total_adjusted_plan_qty_sum"]
            moments = w.assign(index_sum=w.adjst_val, qty_index_sum=w.adjst_val * w.sls_qty)
            for col in ["index_sum", "qty_index_sum"]:
                moments["adjusted_" + col] = moments[col].where(w.is_adjusted, 0)
            keys = key + ["sales_week", cat]
            cols = ["index_sum", "qty_index_sum", "adjusted_index_sum", "adjusted_qty_index_sum"]
            full = full.merge(moments.groupby(keys, as_index=False)[cols].sum(), on=keys, how="left")
            qcols += cols
            full[qcols] = full[qcols].fillna(0)
        if with_adjusted:
            cand = w[w.reason == "意思入れあり"]
            cc = cand.groupby(key + ["sales_week", cat]).sls_sum_id.nunique().rename("adjusted_count")
            ct = cand.groupby(key + ["sales_week"]).sls_sum_id.nunique().rename("total_adjusted_count")
            full = full.merge(cc.reset_index(), on=key + ["sales_week", cat], how="left")
            full = full.merge(ct.reset_index(), on=key + ["sales_week"], how="left")
            full[["adjusted_count", "total_adjusted_count"]] = \
                full[["adjusted_count", "total_adjusted_count"]].fillna(0).astype(int)
        return full

    from .report_logic import REASON_LABELS
    frames = {
        "index_band": grid("index_band", BAND_LABELS, "band_order", with_adjusted=True),
        "reason": grid("reason", REASON_LABELS, "reason_order"),
    }
    c = w[w.is_adjusted]
    c = c.assign(adjst_band=c.index_band)
    c_all = pd.concat([c, c.assign(bu_cd="99", bu_name="全事業")])
    frames["direction"] = c_all.groupby(key + ["index_direction", "adjst_band"]).agg(
        adjusted_week_count=("sls_sum_id", "size"), adjusted_count=("sls_sum_id", "nunique"),
        adjst_p25=("adjst_val", lambda s: s.quantile(.25)),
        adjst_p50=("adjst_val", "median"),
        adjst_p75=("adjst_val", lambda s: s.quantile(.75))).reset_index()
    wk = c.groupby(key + ["sls_sum_id"]).size().rename("adjusted_week_count").reset_index()
    wk_all = pd.concat([wk, wk.assign(bu_cd="99", bu_name="全事業")])
    frames["weeks_dist"] = wk_all.groupby(key + ["adjusted_week_count"]).size().rename("adjusted_count").reset_index()
    frames["peak_offset"] = w.groupby(key + ["weeks_from_peak"]).apply(
        lambda d: pd.Series(dict(
            adjusted_up_cnt=int((d.is_adjusted & (d.index_direction == "上方")).sum()),
            adjusted_down_cnt=int((d.is_adjusted & (d.index_direction == "下方")).sum()),
            adjusted_week_count=int(d.is_adjusted.sum()),
            unadjusted_week_count=int((~d.is_adjusted).sum()),
            promo_week_cnt=int((d.reason == "限定・売変").sum()),
            normal_week_cnt=int((d.reason == "通常範囲").sum()), flat_week_cnt=int((d.reason == "同値3週以上連続").sum()),
            zero_week_cnt=int((d.reason == "計画数量ゼロ").sum()), plan_week_count=len(d))),
        include_groups=False).reset_index()
    w["adjusted_deviation"] = w.index_deviation.where(w.is_adjusted)
    per = w.groupby(key + ["dept_cd_name", "sls_sum_id"]).agg(
        adjusted_week_count=("is_adjusted", "sum"), week_cnt=("sls_qty", "size"),
        total_plan_qty=("sls_qty", "sum"), adjusted_near_peak=("is_adjusted_near_peak", "first"),
        peak_week_count=("peak_week_count", "first"), mean_dev=("adjusted_deviation", "mean")).reset_index()
    for direction, col in [("上方","up_w"), ("下方","down_w")]:
        counts = c[c.index_direction == direction].groupby(key + ["sls_sum_id"]).size()
        per[col] = counts.reindex(pd.MultiIndex.from_frame(per[key + ["sls_sum_id"]]), fill_value=0).to_numpy()
    frames["summary"] = per.groupby(key + ["dept_cd_name"]).apply(
        lambda d: pd.Series(dict(
            sls_sum_cnt=len(d), adjusted_count=int((d.adjusted_week_count > 0).sum()),
            adjusted_near_peak_sls_sum_cnt=int(d.adjusted_near_peak.sum()),
            up_sls_sum_cnt=int((d.up_w > 0).sum()), down_sls_sum_cnt=int((d.down_w > 0).sum()),
            both_sls_sum_cnt=int(((d.up_w > 0) & (d.down_w > 0)).sum()),
            multi_peak_sls_sum_cnt=int((d.peak_week_count > 1).sum()),
            adjusted_week_count=int(d.adjusted_week_count.sum()), plan_week_count=int(d.week_cnt.sum()),
            total_plan_qty=d.total_plan_qty.sum(),
            adjusted_plan_qty=d.total_plan_qty[d.adjusted_week_count > 0].sum(),
            median_adjusted_deviation=d.mean_dev[d.adjusted_week_count > 0].median())),
        include_groups=False).reset_index()
    frames["dept_reason"] = w.groupby(key + ["dept_cd_name", "sales_week"]).apply(
        lambda d: pd.Series(dict(
            sls_sum_cnt=d.sls_sum_id.nunique(),
            adjusted_count=d.sls_sum_id[d.reason == "意思入れあり"].nunique(),
            zero_sls_sum_cnt=d.sls_sum_id[d.reason == "計画数量ゼロ"].nunique(),
            promo_sls_sum_cnt=d.sls_sum_id[d.reason == "限定・売変"].nunique(),
            flat_sls_sum_cnt=d.sls_sum_id[d.reason == "同値3週以上連続"].nunique(),
            normal_sls_sum_cnt=d.sls_sum_id[d.reason == "通常範囲"].nunique())),
        include_groups=False).reset_index()
    if top_n > 0:
        eligible = w.groupby(key + ["sls_sum_id"]).is_adjusted.transform("any")
        agg = w[eligible].groupby(key + ["dept_cd_name", "sls_sum_id"]).sls_qty.agg(
            "sum" if rank_by == "total" else "max").rename("rank_qty").reset_index()
        agg = agg.sort_values(["rank_qty", "sls_sum_id"], ascending=[False, True])
        if top_n_per_dept > 0:
            agg = agg[agg.groupby(["bu_cd", "yrssn", "dept_cd_name"]).cumcount() < top_n_per_dept]
        agg["qty_rank"] = agg.groupby(["bu_cd", "yrssn"]).cumcount() + 1
        top = agg[agg.qty_rank <= top_n]
        frames["detail"] = top.merge(
            w[["bu_cd", "yrssn", "sls_sum_id", "sales_week", "sls_qty", "adjst_val", "reason",
               "is_adjusted", "is_peak_week", "is_near_peak"]], on=["bu_cd", "yrssn", "sls_sum_id"])
    from .index_distribution import synthetic_distribution
    frames["cohort"] = cohort_weeks(w)
    frames["periods"] = period_counts(w)
    frames["context"], frames["runs"] = supplement(w)
    frames["peak_offset"] = frames["peak_offset"].merge(peak_statistics(w), on=key+["weeks_from_peak"], validate="1:1")
    frames["launch"] = launch_weeks(w)
    frames["distribution"] = synthetic_distribution(w)
    start = pd.to_datetime(w.eligible_min_sale_st_date).dt.to_period("W-SUN").dt.start_time
    launch = ((w.sales_week - start).dt.days // 7).between(0, 3)
    parts = []
    for pid, d in enumerate([w, w[launch], w[w.weeks_from_peak.abs() <= 2]]):
        a = d.adjst_val.where(d.is_adjusted)
        parts.append(d.assign(hit=d.sls_sum_id.where(d.is_adjusted), up=a.ge(1.1), down=a.le(.9))
                     .groupby(key + ["dept_cd_name", "core_category"], as_index=False)
                     .agg(items=("sls_sum_id", "nunique"), adjusted_items=("hit", "nunique"),
                          weeks=("sls_sum_id", "size"), adjusted=("is_adjusted", "sum"),
                          up_n=("up", "sum"), down_n=("down", "sum"), plan_qty=("sls_qty", "sum"))
                     .assign(period_id=pid))
    frames["core"] = pd.concat(parts, ignore_index=True)
    return {k: prepare(k, v) for k, v in frames.items()}


def period_counts(w):
    start = pd.to_datetime(w.eligible_min_sale_st_date).dt.to_period("W-SUN").dt.start_time
    offset = (w.sales_week - start).dt.days // 7
    rows = []
    for period_id, part in enumerate([w, w[offset.between(0, 3)], w[w.weeks_from_peak.abs() <= 2]]):
        part = part.assign(item=list(zip(part.bu_cd, part.sls_sum_id)))
        both = pd.concat([part, part.assign(bu_cd="99", bu_name="全事業")])
        for (code, name, season), g in both.groupby(["bu_cd", "bu_name", "yrssn"]):
            a = g[g.is_adjusted]
            x = a.adjst_val
            promo = g.prom_perd.gt(0) | g.mkdn_rtio.gt(0)
            eligible = ~promo & g.sls_qty.ne(0)
            rows.append(dict(bu_cd=code, bu_name=name, yrssn=season, period_id=period_id,
                items=g.item.nunique(), adjusted_items=a.item.nunique(), weeks=len(g), adjusted=len(a),
                up_n=x.ge(1.1).sum(), down_n=x.le(.9).sum(), high_n=x.ge(5).sum(), extreme_n=x.ge(100).sum(),
                median_idx=x.median(), promo_n=promo.sum(), eligible_n=eligible.sum(),
                eligible_adjusted=(eligible & g.is_adjusted).sum()))
    return pd.DataFrame(rows)


def peak_statistics(w):
    keys = ["bu_cd", "bu_name", "yrssn"]
    member = w.groupby(keys + ["sls_sum_id"]).is_adjusted.transform("any")
    keys.append("weeks_from_peak")
    stats = []
    for prefix, mask in [("adjusted", w.is_adjusted), ("cohort", member)]:
        a = w.adjst_val.where(mask)
        q = w.sls_qty.where(mask)
        g = w.assign(value=a, qty=q, product=a*q, member=mask).groupby(keys)
        f = g.agg(mean=("value","mean"), median=("value","median"))
        f["plan_qty_sum"] = g.qty.sum(min_count=1 if prefix == "cohort" else 0)
        f["weighted"] = g["product"].sum() / f.plan_qty_sum.replace(0, np.nan)
        if prefix == "cohort":
            f["count"] = g.member.sum()
        stats.append(f.add_prefix(prefix + "_"))
    return pd.concat(stats, axis=1).reset_index()


def supplement(w):
    """q12・q13 の集計。判定済みの週次表を入力する。"""
    keys = ["bu_cd","bu_name","yrssn"]
    w = w.sort_values(keys+["sls_sum_id","sales_week"]).copy()
    w["item"] = list(zip(w.bu_cd,w.sls_sum_id))
    g = w.groupby(keys+["sls_sum_id"])
    prev = g.sls_qty.shift()
    gap = g.sales_week.diff().dt.days.ne(7)
    q, x = w.sls_qty, w.adjst_val
    w["phase"] = np.select([gap,prev<=0,q<=0,q<=prev*.7,q<prev*.95,q<=prev*1.05,q<prev*1.3],
                           [7,6,5,0,1,2,3],default=4)
    w["promo"] = (w.prom_perd.gt(0)|w.mkdn_rtio.gt(0)).astype(int)
    w["run"] = (gap | g.adjst_val.shift().ne(x)).cumsum()
    def both(d):
        return pd.concat([d,d.assign(bu_cd="99",bu_name="全事業")],ignore_index=True)
    parts = []
    for i,mask in enumerate([q>0,q>0,w.weeks_from_peak.abs()<=8,q.notna()]):
        hit = w.is_adjusted if i==3 else w.is_adjusted | w.reason.eq("限定・売変")
        d = w.assign(view_id=i,pos=w.phase if i==3 else w.weeks_from_peak if i==2 else 0,
            flag=-1 if i==3 else w.promo,band=w.index_band if i in (0,3) else "all",
            hits=hit,outside_n=x.le(.9)|x.ge(1.1),up_n=hit&x.ge(1.1),down_n=hit&x.le(.9),
            high_n=hit&x.ge(5),extreme_n=hit&x.ge(100),med=x.where(hit & (i==1)))
        parts.append(both(d[mask]))
    ctx = pd.concat(parts).groupby(keys+["view_id","pos","flag","band"],as_index=False).agg(
        n=("hits","size"),current_n=("is_adjusted","sum"),median_idx=("med","median"),
        **{c:(c,"sum") for c in ["hits","outside_n","up_n","down_n","high_n","extreme_n"]})
    dates = w.groupby(keys).sales_week
    w["span"] = (dates.transform("max")-dates.transform("min")).dt.days//7+1
    w["observed"] = g.sales_week.transform("size")
    r = w.drop_duplicates("run").rename(columns={"run_length":"length","index_band":"band"})
    r = r.sort_values(["length","run"],ascending=[False,True])
    outside = r.adjst_val.le(.9)|r.adjst_val.ge(1.1)
    restricted = r.copy()
    restricted.loc[~outside,["length","band"]] = [0,"none"]
    restricted = restricted.sort_values("length",ascending=False,kind="stable")
    parts = []
    for i,d in enumerate([r,r.drop_duplicates(keys+["item"]),restricted.drop_duplicates(keys+["item"]),r[r.length>=3]]):
        full = d.length.eq(d.span)&d.observed.eq(d.span)
        parts.append(both(d.assign(view_id=i,pos=-1 if i==3 else d.length,
            exact_idx=d.adjst_val if i==3 else np.nan,half=d.length*2>=d.span,
            full=full,one=full&d.adjst_val.eq(1))))
    runs = pd.concat(parts).groupby(keys+["view_id","pos","band","exact_idx"],dropna=False,as_index=False).agg(
        n=("item","size"),items_n=("item","nunique"),sum_w=("length","sum"),longest=("length","max"),
        half_n=("half","sum"),full_n=("full","sum"),one_n=("one","sum"))
    runs = runs.sort_values(["n","items_n","exact_idx"],ascending=[False,False,True])
    return ctx, runs[(runs.view_id!=3)|(runs.groupby(keys+["view_id"]).cumcount()<10)]
