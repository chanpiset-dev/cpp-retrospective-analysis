"""図0aの区分は q0_index_distribution.sql と同じ順。各セルの単位は集約×週。"""
import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
from matplotlib.colors import LogNorm
from . import heatmap_style as hm

BINS = ["<0", "[0,0.5)", "[0.5,0.9]", "(0.9,1)", "1", "(1,1.1)", "[1.1,2)", "[2,5)",
        "[5,10)", "[10,50)", "[50,100)", "[100,500)", "[500,1千)", "[1千,2千)",
        "[2千,5千)", "[5千,1万)", "1万以上"]
COLUMNS = ["bu_cd", "bu_name", "yrssn", "bin_id", "plan_week_count", "total_count",
           "adjusted_week_count", "adjusted_count", "max_index", "adjusted_max", "zero_count",
           "pre_count", "early_count", "later_count", "plan_qty", "adjusted_week_qty"]


def synthetic_distribution(w):
    keys = ["bu_cd", "bu_name", "yrssn"]
    x = w.copy()
    a = x.adjst_val
    if a.isna().any():
        raise ValueError("指数欠損")
    x["bin_id"] = np.select(
        [a < 0, a < .5, a <= .9, a < 1, a == 1, a < 1.1, a < 2, a < 5, a < 10,
         a < 50, a < 100, a < 500, a < 1000, a < 2000, a < 5000, a < 10000],
        range(16), default=16)
    start = pd.to_datetime(x.eligible_min_sale_st_date)
    days = (x.sales_week - start.dt.to_period("W-SUN").dt.start_time).dt.days
    flag = x.is_adjusted
    x = x.assign(pre=flag & (days < 0), early=flag & days.between(0, 27), later=flag & (days >= 28),
                 zero=x.sls_qty.eq(0), aid=x.sls_sum_id.where(flag), aval=a.where(flag),
                 aq=x.sls_qty.where(flag, 0))
    return x.groupby(keys + ["bin_id"], as_index=False).agg(
        plan_week_count=("sls_sum_id", "size"), total_count=("sls_sum_id", "nunique"),
        adjusted_week_count=("is_adjusted", "sum"), adjusted_count=("aid", "nunique"),
        max_index=("adjst_val", "max"), adjusted_max=("aval", "max"), zero_count=("zero", "sum"),
        pre_count=("pre", "sum"), early_count=("early", "sum"), later_count=("later", "sum"),
        plan_qty=("sls_qty", "sum"), adjusted_week_qty=("aq", "sum"))


def export_bins(data):
    out = data.copy()
    out.insert(4, "index_interval", out.bin_id.map(dict(enumerate(BINS))))
    return out


def _overview(data):
    rows = []
    for (ss, bu), g in data.groupby(["yrssn", "bu_name"], sort=True):
        def share(col, threshold):
            total = g[col].sum()
            return f"{g.loc[g.bin_id >= threshold, col].sum() / total:.1%}" if total else "—"

        def low(col):
            n = g[col].sum()
            return f"{g.loc[g.bin_id <= 2, col].sum() / n:.1%}" if n else "—"

        def maximum(col):
            val = g[col].max()
            return f"{val:,.2f}" if pd.notna(val) else "—"

        rows.append([ss, bu, maximum("max_index"), maximum("adjusted_max"),
                     f"{g.loc[g.bin_id >= 13, 'plan_week_count'].sum():,}",
                     f"{g.loc[g.bin_id >= 13, 'adjusted_week_count'].sum():,}",
                     f"{g.early_count.sum():,}", low("early_count"), share("early_count", 6), share("early_count", 8), share("early_count", 10),
                     f"{g.later_count.sum():,}", low("later_count"), share("later_count", 6), share("later_count", 8), share("later_count", 10)])
    return rows


def pages(data, finish):
    fig, axes = plt.subplots(2, 2, figsize=(17, 10))
    fig.suptitle("図0a　意思入れ指数の分布　｜　集約×週の件数", x=.025, ha="left", fontsize=17)
    fig.text(.025, .926, "n は各パネルの総件数。右は左のうち意思入れありの件数。同じ集約でも週ごとに1件と数える。色は件数の対数スケール。区間の [ ] は境界を含み、( ) は含まない。全対象には計画数量ゼロや限定・売変も含む。", fontsize=10)
    norm = LogNorm(1, max(2, data.groupby(["yrssn","bin_id"]).plan_week_count.sum().max()))
    for i, ss in enumerate(["26Sp", "26Su"]):
        part = data[data.yrssn == ss]
        for j, (col, title) in enumerate([("plan_week_count", "全対象"), ("adjusted_week_count", "意思入れあり")]):
            ax = axes[i,j]
            if part.empty:
                ax.set_axis_off()
                continue
            m = part.pivot(index="bu_name", columns="bin_id", values=col).reindex(columns=range(len(BINS))).fillna(0)
            m.loc["合計"] = m.sum()
            ax.imshow(np.ma.masked_equal(m.to_numpy(float), 0), cmap=hm.CMAP, interpolation="nearest", norm=norm, aspect="auto")
            ax.set_title(f"{ss}   {title}    n = {int(m.loc['合計'].sum()):,}", loc="left", pad=10)
            ax.set_xticks(range(len(BINS)), BINS, rotation=48, ha="right", fontsize=8)
            ax.set_yticks(range(len(m)), m.index, fontsize=9)
            for (r,c), n in np.ndenumerate(m.to_numpy()):
                if n:
                    ax.text(c,r,f"{n:,.0f}",ha="center",va="center",fontsize=7,
                            color=hm.text_color(norm(n)))
            for x in [7.5, 12.5]:
                ax.axvline(x,color="#d67935",lw=1)
            ax.axhline(len(m)-1.5,color="#60798d",lw=.8)
    hm.missing_key(fig, "0件（対数目盛の対象外）")
    finish(fig)
    fig.subplots_adjust(top=.86, bottom=.105, hspace=.57, right=.91)
    bar = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=hm.CMAP), ax=list(axes.flat), fraction=.025, pad=.016,
                       format=lambda v, _: f"{v:,.0f}")
    bar.set_label("件数（集約×週）")
    tail = tail_page(data)  # Notebookの表示順とPDFの保存順をそろえる
    detail = plt.figure(figsize=(17, 9))
    detail.suptitle("図0c　販売初期と5週目以降の比較　｜　意思入れの方向と極端な指数", x=.025, ha="left", fontsize=17)
    detail.text(.025,.907,"初期は、条件を満たす単品のうち最も早い販売開始日を含む週（月曜始まり）から4週間。以降は5週目から評価期間の末まで。", fontsize=11)
    detail.text(.025,.864,"「最大」「1,000以上」は販売開始前も含む評価期間全体の指数の最大値と1,000以上の件数。「あり」は意思入れありと判定した販売集約×週に限る。", fontsize=10)
    detail.text(.025,.823,"初期・以降の n は各期間の「あり」の件数。同じ集約でも3週なら3件。各割合は条件に該当する件数を同じ期間の n で割る。— は n が0件。", fontsize=10)
    ax = detail.add_axes([.025,.195,.95,.59])
    ax.axis("off")
    headers = ["シーズン","事業","最大\n全対象","最大\nあり","1,000以上\n全対象","1,000以上\nあり",
               "初期 n","初期\n0.9以下","初期\n1.1以上","初期\n5以上","初期\n100以上","以降 n","以降\n0.9以下","以降\n1.1以上","以降\n5以上","以降\n100以上"]
    table = ax.table(cellText=_overview(data), colLabels=headers, cellLoc="center", bbox=[0,0,1,1])
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    for (r,c), cell in table.get_celld().items():
        cell.set_edgecolor("white")
        cell.set_facecolor(("#223e55" if c < 6 else "#025e65" if c < 11 else "#455479") if r == 0
                           else ("#edf2f6" if c < 6 else "#e0f3f0" if c < 11 else "#e9edf8"))
        if r == 0:
            cell.get_text().set_color("white")
            cell.set_height(cell.get_height()*1.55)
    detail.text(.025,.141,"方向の見方", fontsize=11, weight="bold", color="#025e65")
    detail.text(.12,.141,"通常範囲は 0.9 < 指数 < 1.1。「あり」のうち0.9以下を下方、1.1以上を上方と分類する。両者の合計は丸め前で100%。", fontsize=10)
    detail.text(.025,.097,"重複に注意", fontsize=11, weight="bold", color="#025e65")
    detail.text(.12,.097,"5以上と100以上も分母は同じ n。例えば指数120の1件は、1.1以上・5以上・100以上のすべてに含まれるため、これらの割合は足し合わせない。", fontsize=10)
    detail.text(.025,.043,"指数の算出式は未確認。指数1.1から計画数量が10%増えたとは判断できない。", fontsize=10, color="#475a69")
    return [fig, tail, detail]


def tail_summary(data):
    """同一集約の複数週を含む。率は同じ母集団内の週数から計算する。"""
    rows = []
    for (bu, ss), g in data.groupby(["bu_name", "yrssn"]):
        for col in ["plan_week_count", "adjusted_week_count", "pre_count", "early_count", "later_count"]:
            n = int(g[col].sum())
            row = dict(bu_name=bu, yrssn=ss, population=col, n=n)
            for cutoff, first in [(5, 8), (10, 9), (100, 10), (1000, 13), (5000, 15)]:
                k = int(g.loc[g.bin_id >= first, col].sum())
                row[f"n_ge_{cutoff}"] = k
                row[f"pct_ge_{cutoff}"] = 100 * k / n if n else np.nan
            rows.append(row)
    return pd.DataFrame(rows)


def tail_page(data):
    stats = tail_summary(data)
    fig, axes = plt.subplots(1, 2, figsize=(17, 9))
    fig.subplots_adjust(left=.065, right=.985, top=.78, bottom=.14, wspace=.18)
    fig.suptitle("図0b　高い指数はどれくらいあるか", x=.025, ha="left", fontsize=18)
    fig.text(.025, .90, "各セルは該当件数（該当件数 ÷ 同じ行の分母）。単位は販売集約×週。例として指数120は5以上・10以上・100以上の各列に入るため、列は足し合わせない。", fontsize=11)
    fig.text(.025, .855, "「全体」は計画数量ゼロ・限定・売変も含む。「あり」はそのうち意思入れありの件数。下の3行は「あり」を販売開始週より前、初期4週間、5週目以降に分けた内訳。", fontsize=10)
    for ax, ss in zip(axes, ["26Sp","26Su"]):
        ax.axis("off")
        ax.set_title(ss, loc="left", fontsize=14)
        part = stats[stats.yrssn == ss]
        if part.empty:
            continue
        rows = []
        labels = dict(zip(stats.population.unique(), ["全体","あり","開始前","初期","以降"]))
        for r in part.itertuples():
            cells = [r.bu_name, labels[r.population], f"{r.n:,}"]
            for t in [5,10,100,1000,5000]:
                k = getattr(r, f"n_ge_{t}")
                pct = getattr(r, f"pct_ge_{t}")
                rate = "<0.1%" if 0 < pct < .1 else f"{pct:.1f}%"
                cells.append(f"{k:,} ({rate})" if r.n else "—")
            rows.append(cells)
        grid = ax.table(cellText=rows, colLabels=["事業","対象","分母","5以上","10以上","100以上","千以上","5千以上"],
                        colWidths=[.07,.10,.10]+[.146]*5, cellLoc="center", bbox=[0,0,1,1])
        grid.auto_set_font_size(False)
        grid.set_fontsize(8)
        for (i,j), cell in grid.get_celld().items():
            cell.set_edgecolor("white")
            cell.set_facecolor("#203d56" if i == 0 else "#ffe6c7" if i % 5 == 4 else
                               "#ebf2f6" if (i-1)//5 % 2 == 0 else "#f4f6f8")
            if not i:
                cell.get_text().set_color("white")
    fig.text(.025,.062,"販売開始週は条件を満たす単品の最も早い販売開始日を含む週（月曜始まり）。— は分母が0件。指数から計画数量の増加倍率は判断できない。", fontsize=10)
    return fig
