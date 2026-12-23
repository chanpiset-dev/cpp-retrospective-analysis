"""図0の区分は q0_index_distribution.sql と同じ順。各セルの単位は集約×週。"""
import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
from matplotlib.colors import LogNorm

BINS = ["<0", "[0,0.5)", "[0.5,0.9]", "(0.9,1)", "1", "(1,1.1)", "[1.1,2)", "[2,5)",
        "[5,10)", "[10,50)", "[50,100)", "[100,500)", "[500,1千)", "[1千,2千)",
        "[2千,5千)", "[5千,1万)", "1万以上"]
COLUMNS = ["bu_cd", "bu_name", "yrssn", "bin_id", "plan_week_count", "total_count",
           "adjusted_week_count", "adjusted_count", "max_index", "adjusted_max", "zero_count",
           "early_count", "later_count", "plan_qty", "adjusted_week_qty"]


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
    x["start"] = x.sales_week.where(x.sls_qty > 0)
    days = (x.sales_week - x.groupby(keys + ["sls_sum_id"]).start.transform("min")).dt.days
    flag = x.is_adjusted
    x = x.assign(early=flag & days.between(0, 27), later=flag & (days >= 28),
                 zero=x.sls_qty.eq(0), aid=x.sls_sum_id.where(flag), aval=a.where(flag),
                 aq=x.sls_qty.where(flag, 0))
    return x.groupby(keys + ["bin_id"], as_index=False).agg(
        plan_week_count=("sls_sum_id", "size"), total_count=("sls_sum_id", "nunique"),
        adjusted_week_count=("is_adjusted", "sum"), adjusted_count=("aid", "nunique"),
        max_index=("adjst_val", "max"), adjusted_max=("aval", "max"), zero_count=("zero", "sum"),
        early_count=("early", "sum"), later_count=("later", "sum"),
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
                     f"{g.early_count.sum():,}", low("early_count"), share("early_count", 8), share("early_count", 10),
                     f"{g.later_count.sum():,}", low("later_count"), share("later_count", 8), share("later_count", 10)])
    return rows


def pages(data, finish):
    fig, axes = plt.subplots(2, 2, figsize=(17, 10))
    fig.suptitle("図0　意思入れ指数の分布　｜　集約×週の件数", x=.025, ha="left", fontsize=17)
    fig.text(.025, .926, "色は件数の対数スケール。空欄は0件。区間の [ ] は境界を含み、( ) は含まない。全対象には計画数量ゼロや限定・売変も含む。", fontsize=10)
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
            ax.imshow(np.ma.masked_equal(m.to_numpy(float), 0), cmap="Blues", norm=norm, aspect="auto")
            ax.set_title(f"{ss}   {title}    n = {int(m.loc['合計'].sum()):,}", loc="left", pad=10)
            ax.set_xticks(range(len(BINS)), BINS, rotation=48, ha="right", fontsize=8)
            ax.set_yticks(range(len(m)), m.index, fontsize=9)
            for (r,c), n in np.ndenumerate(m.to_numpy()):
                if n:
                    ax.text(c,r,f"{n:,.0f}",ha="center",va="center",fontsize=7,
                            color="white" if norm(n) > .62 else "#142a41")
            for x in [7.5, 12.5]:
                ax.axvline(x,color="#d67935",lw=1)
            ax.axhline(len(m)-1.5,color="#60798d",lw=.8)
    finish(fig)
    fig.subplots_adjust(top=.86, bottom=.105, hspace=.57)
    detail = plt.figure(figsize=(17, 9))
    detail.suptitle("図0b　極端な指数と立ち上がり期の比較", x=.025, ha="left", fontsize=17)
    detail.text(.025,.902,"初期＝評価期間内で計画数量が初めて正になる週から4週間。以降＝5週目以降。各期間の分母 n は意思入れありの集約×週数。",fontsize=11)
    detail.text(.025,.856,"最大値と1,000以上の件数は評価期間全体。割合は各期間で指数が各条件を満たす比率。— は対象なし。",fontsize=10)
    ax = detail.add_axes([.025,.16,.95,.64])
    ax.axis("off")
    headers = ["シーズン","事業","最大\n全対象","最大\nあり","千以上\n全対象","千以上\nあり",
               "初期 n","初期\n0.9以下","初期\n5以上","初期\n100以上","以降 n","以降\n0.9以下","以降\n5以上","以降\n100以上"]
    table = ax.table(cellText=_overview(data), colLabels=headers, cellLoc="center", bbox=[0,0,1,1])
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    for (r,c), cell in table.get_celld().items():
        cell.set_edgecolor("white")
        cell.set_facecolor(("#223e55" if c < 6 else "#025e65" if c < 10 else "#455479") if r == 0
                           else ("#edf2f6" if c < 6 else "#e0f3f0" if c < 10 else "#e9edf8"))
        if r == 0:
            cell.get_text().set_color("white")
            cell.set_height(cell.get_height()*1.55)
    detail.text(.025,.083,"計画上の初期は実際の発売時期と異なる場合がある。指数の算出式は未確認のため、数量の変化率として解釈しない。",fontsize=10)
    return [fig, detail]
