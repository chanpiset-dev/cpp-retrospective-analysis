"""PDFレポートの各ページ（Matplotlib）。A3横。1ページ＝1関数で、Figureを返す。"""
import os

import matplotlib
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib import pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, PercentFormatter

import report_logic as rl
from report_logic import DATE, METRIC_LABELS

A3_LANDSCAPE = (16.54, 11.69)
FONT_CANDIDATES = ["IPAexGothic", "IPAGothic", "Noto Sans CJK JP", "Noto Sans JP", "Yu Gothic",
                   "Meiryo", "Hiragino Sans", "Hiragino Kaku Gothic ProN", "TakaoGothic"]
INK, MUTED, GRID = "#1f2933", "#5f6c7b", "#d5dbe3"
GRAY_NONE, ORANGE_ZERO = "#aeb8c4", "#f0b44d"
METRIC_COLORS = dict(zip(METRIC_LABELS, ["#0072b2", "#d55e00", "#009e73", "#6f4e9c"]))
SEASON_COLORS = ["#0072b2", "#d55e00", "#009e73", "#cc79a7", "#a66b00", "#6f4e9c"]
STATUS_COLORS = {"意思入れなし・発注あり": "#16856b", "意思入れなし・発注なし": "#8fcbb8",
                 "意思入れあり・発注あり": "#d08a00", "意思入れあり・発注なし": "#f0cc7a"}
POP_LABELS = {"total": "全体", "ordered": "発注あり", "unadjusted": "意思入れなし", "ordered_unadjusted": "発注あり・意思入れなし"}
POP_COLORS = ["#475569", "#0072b2", "#009e73", "#d08a00"]
BUSINESS_TOTAL_COLOR = "#263746"
METRIC_FORMULAS = {
    "発注あり・個数": "発注あり・意思入れなし集約数 ÷ 発注あり集約数",
    "発注あり・数量": "発注あり・意思入れなし計画数量 ÷ 発注あり計画数量",
    "全体・個数": "意思入れなし集約数 ÷ 全対象集約数",
    "全体・数量": "意思入れなし計画数量 ÷ 全計画数量",
}


def _bundled_font_files():
    """japanize-matplotlib（IPAexGothic同梱）が入っていれば、そのフォントファイルを返す。"""
    import glob
    import importlib.util
    spec = importlib.util.find_spec("japanize_matplotlib")
    if not spec or not spec.submodule_search_locations:
        return []
    return glob.glob(os.path.join(list(spec.submodule_search_locations)[0], "fonts", "*.ttf"))


def setup_font(extra=()):
    """日本語フォントを設定する。見つからない場合は文字化け防止のためエラーにする。

    優先順：環境変数 REPORT_FONT_PATH（フォントファイル）→ インストール済みフォント → japanize-matplotlib 同梱フォント。
    """
    files = [f for f in [os.environ.get("REPORT_FONT_PATH", ""), *_bundled_font_files()] if f and os.path.exists(f)]
    installed = {f.name for f in font_manager.fontManager.ttflist}
    names = [*extra, os.environ.get("REPORT_FONT", ""), *FONT_CANDIDATES]
    if os.environ.get("REPORT_FONT_PATH") and files:
        names = []  # 明示指定のファイルを優先
    for name in names:
        if name in installed:
            matplotlib.rcParams.update({"font.family": name, "pdf.fonttype": 42, "axes.unicode_minus": False})
            return name
    for path in files:
        font_manager.fontManager.addfont(path)
        name = font_manager.FontProperties(fname=path).get_name()
        matplotlib.rcParams.update({"font.family": name, "pdf.fonttype": 42, "axes.unicode_minus": False})
        return name
    raise RuntimeError(
        "日本語フォントが見つかりません。次のいずれかを行ってください: "
        "(1) `pip install japanize-matplotlib`（IPAexGothic同梱）、"
        "(2) 環境変数 REPORT_FONT_PATH にフォントファイル（.ttf/.otf）のパスを指定、"
        f"(3) 次のフォントをインストール: {FONT_CANDIDATES}")


def _page(title, subtitle, page_no, total_pages, source_label):
    fig = plt.figure(figsize=A3_LANDSCAPE, facecolor="white")
    fig.text(0.04, 0.965, title, fontsize=22, fontweight="bold", color=INK, va="center")
    fig.text(0.04, 0.935, subtitle, fontsize=10.5, color=MUTED, va="center")
    fig.text(0.96, 0.015, f"{page_no} / {total_pages}", fontsize=9, color=MUTED, ha="right")
    fig.text(0.04, 0.015, f"出典: {source_label}", fontsize=8.5, color=MUTED)
    return fig


def _meta(df):
    d = df[DATE]
    return f"対象期間 {d.min():%Y/%m/%d}〜{d.max():%Y/%m/%d}（{d.nunique()}断面）"


def _scope_text(df):
    businesses = sorted(df["bu_name"].dropna().astype(str).unique())
    seasons = sorted(df["yr_ssn"].dropna().astype(str).unique())
    return "事業：" + "、".join(businesses) + " ｜ シーズン：" + "、".join(seasons)


def _style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=8.5)
    ax.grid(color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)


def _date_axis(ax, rotation=0):
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%y/%m"))
    ax.tick_params(axis="x", rotation=rotation)


def _notes(fig, lines, y_top, y_bottom=0.03, size=10.5, title="着目点"):
    fig.text(0.04, y_top, title, fontsize=12, fontweight="bold", color=INK, va="top")
    step = min(0.024, (y_top - 0.03 - y_bottom) / max(len(lines), 1))
    for i, line in enumerate(lines):
        fig.text(0.045, y_top - 0.03 - i * step, "・" + line, fontsize=size, color=INK, va="top")


def page1_summary(df, total_pages=5, source_label="fr-dev-age.dev_tdse_cpp_retrospective.usage_rate"):
    fig = _page("1. 全体サマリーと活用率の推移", _meta(df), 1, total_pages, source_label)
    fig.text(0.04, 0.91, _scope_text(df), fontsize=8.5, color=INK, va="center")
    k = rl.kpi(df)
    for i, (m, label) in enumerate(METRIC_LABELS.items()):
        n, d = rl.METRICS[m]
        ax = fig.add_axes([0.04 + i * 0.2375, 0.78, 0.225, 0.11])
        ax.set_axis_off()
        ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes, facecolor="#f4f7fb", edgecolor=GRID))
        ax.text(0.04, 0.84, label, fontsize=11, fontweight="bold", color=METRIC_COLORS[m], transform=ax.transAxes, va="center")
        total = k[m]
        ax.text(0.04, 0.50, f"{total:.1%}" if total == total else "—", fontsize=26, fontweight="bold", color=INK, transform=ax.transAxes, va="center")
        ax.text(0.50, 0.50, f"期間合算（分子/分母）\n{k[n]:,.0f} / {k[d]:,.0f}", fontsize=9, color=MUTED, transform=ax.transAxes, va="center")
    t = rl.trend(df)
    for (m, label), pos in zip(METRIC_LABELS.items(), [(0.06, 0.53), (0.53, 0.53), (0.06, 0.23), (0.53, 0.23)]):
        ax = fig.add_axes([pos[0], pos[1], 0.42, 0.22])
        _style(ax)
        ax.plot(t[DATE], t[m], color=METRIC_COLORS[m], marker="o", markersize=2.5, linewidth=1.4)
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        _date_axis(ax)
        ax.set_title(label, fontsize=11, fontweight="bold", color=INK, loc="left")
    fig.text(0.04, 0.175, "各断面の値は、その断面に存在する事業・シーズンの分子・分母を合算した率。", fontsize=9, color=MUTED)
    _notes(fig, rl.trend_highlights(df), 0.14)
    return fig


def draw_heatmap(ax, rate, state, title, label_size=None, show_ylabels=True):
    base = np.zeros((*state.shape, 3))
    base[state.to_numpy() == rl.STATE_MISSING] = matplotlib.colors.to_rgb(GRAY_NONE)
    base[state.to_numpy() == rl.STATE_ZERO_DENOM] = matplotlib.colors.to_rgb(ORANGE_ZERO)
    x0, x1 = mdates.date2num(rate.columns[0]) - 3.5, mdates.date2num(rate.columns[-1]) + 3.5
    extent = [x0, x1, len(rate) - 0.5, -0.5]
    ax.imshow(base, aspect="auto", extent=extent, interpolation="nearest")
    z = np.ma.masked_invalid(rate.to_numpy(dtype=float))
    im = ax.imshow(z, aspect="auto", extent=extent, cmap="YlGnBu", vmin=0, vmax=1, interpolation="nearest")
    ax.set_yticks(range(len(rate)))
    if show_ylabels:
        if label_size is None:
            label_size = max(4.5, min(8, 0.7 * 290 / max(len(rate), 1)))
        ax.set_yticklabels(rate.index, fontsize=label_size)
    else:
        ax.set_yticklabels([])
        ax.tick_params(axis="y", left=False)
    ax.xaxis_date()
    _date_axis(ax)
    ax.set_title(title, fontsize=11, fontweight="bold", color=INK, loc="left")
    ax.tick_params(colors=MUTED, labelsize=8.5)
    for s in ax.spines.values():
        s.set_visible(False)
    return im


def _heat_legend(fig, im, cbar_rect):
    cax = fig.add_axes(cbar_rect)
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("活用率", fontsize=9)
    cb.ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    cb.ax.tick_params(labelsize=8)
    fig.legend(handles=[Patch(facecolor=GRAY_NONE, label="データなし"), Patch(facecolor=ORANGE_ZERO, label="分母0（率なし）")],
               loc="lower left", bbox_to_anchor=(0.04, 0.03), ncol=2, fontsize=9, frameon=False)


def page2_business_trends(
    df,
    total_pages=5,
    source_label="fr-dev-age.dev_tdse_cpp_retrospective.usage_rate",
    metric="発注あり・個数",
    page_no=2,
    title="2. 事業別の活用率の推移",
):
    fig = _page(title, _meta(df), page_no, total_pages, source_label)
    business_totals = rl.aggregate(df, ["bu_name"]).set_index("bu_name")[metric]
    businesses = business_totals.sort_values(ascending=False).index.tolist()
    if len(businesses) > 20:
        raise ValueError(f"事業別推移は5×4の20事業までです（入力: {len(businesses)}事業）")
    seasons = rl.season_group_order(df["yr_ssn"].unique())
    season_colors = dict(zip(seasons, SEASON_COLORS * (len(seasons) // len(SEASON_COLORS) + 1)))
    dates = pd.DatetimeIndex(sorted(df[DATE].unique()))
    handles = []
    for i, business in enumerate(businesses[:20]):
        row, col = divmod(i, 5)
        x, y = 0.045 + col * 0.185, 0.105 + (3 - row) * 0.192
        ax = fig.add_axes([x, y, 0.17, 0.177])
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.spines["left"].set_color(GRID)
        ax.spines["bottom"].set_color(GRID)
        ax.grid(axis="y", color=GRID, linewidth=0.4)
        ax.set_axisbelow(True)
        ax.set_ylim(0, 1)
        ax.set_yticks([0, 0.5, 1])
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.tick_params(colors=MUTED, labelsize=7, pad=1)
        if col:
            ax.tick_params(axis="y", labelleft=False)
        overall = rl.trend(df[df["bu_name"] == business]).set_index(DATE)[metric]
        ax.plot(dates, overall.reindex(dates), color=BUSINESS_TOTAL_COLOR, linewidth=1.7,
                linestyle=(0, (4, 2)), zorder=3)
        if i == 0:
            handles.append(plt.Line2D([], [], color=BUSINESS_TOTAL_COLOR, linewidth=1.7,
                                      linestyle=(0, (4, 2)), label="事業全体（全シーズン合算）"))
        for season in seasons:
            subset = df[(df["bu_name"] == business) & (df["yr_ssn"] == season)]
            series = (rl.aggregate(subset, [DATE]).set_index(DATE)[metric].reindex(dates)
                      if not subset.empty else pd.Series(index=dates, dtype=float))
            ax.plot(dates, series, color=season_colors[season], linewidth=1.05, zorder=2)
            if i == 0:
                handles.append(plt.Line2D([], [], color=season_colors[season], linewidth=1.3, label=season))
        value = business_totals[business]
        title_text = f"{business}  {value:.1%}" if pd.notna(value) else f"{business}  —"
        ax.set_title(title_text, fontsize=8.5, fontweight="bold", color=INK, loc="left", pad=2)
        _date_axis(ax)
        ax.xaxis.set_major_locator(mdates.MonthLocator(interval=4))
        if row < 3:
            ax.tick_params(axis="x", labelbottom=False)
        else:
            ax.tick_params(axis="x", labelsize=6.5)
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.915), ncol=min(len(handles), 7),
               fontsize=9, frameon=False, handlelength=1.5, columnspacing=1.1)
    if page_no == 2:
        note = (f"タイトルの％＝{METRIC_FORMULAS[metric]}の期間合算率（分子合計÷分母合計）。"
                "事業はこの率の降順。濃色破線は同一事業の全シーズン合算。")
    else:
        note = (f"タイトルの％＝{METRIC_FORMULAS[metric]}の期間合算率（分子合計÷分母合計）。"
                "事業はこの率の降順。濃色破線は同一事業の全シーズン合算。")
    fig.text(0.04, 0.047, note, fontsize=9, color=MUTED)
    return fig


def page3_heatmaps(df, total_pages=5, source_label="fr-dev-age.dev_tdse_cpp_retrospective.usage_rate"):
    fig = _page("3. 事業・シーズン・断面のヒートマップ", _meta(df), 3, total_pages, source_label)
    positions = [(0.115, 0.51), (0.575, 0.51), (0.115, 0.075), (0.575, 0.075)]
    im = None
    for (m, label), (x, y) in zip(METRIC_LABELS.items(), positions):
        ax = fig.add_axes([x, y, 0.35, 0.37])
        rate, state = rl.heatmap_frame(df, m)
        im = draw_heatmap(ax, rate, state, label, label_size=6.5)
    _heat_legend(fig, im, [0.95, 0.25, 0.01, 0.5])
    fig.text(0.96, 0.935, "行順：全事業×Sp → 全事業×Su／色は4図共通（0〜100%）", fontsize=9.5, color=MUTED, ha="right", va="center")
    return fig


def page4_comparison(df, total_pages=5, source_label="fr-dev-age.dev_tdse_cpp_retrospective.usage_rate"):
    fig = _page("4. 事業・シーズン比較", _meta(df), 4, total_pages, source_label)
    c = rl.season_comparison(df)
    businesses = sorted(c["bu_name"].unique())
    seasons = rl.season_group_order(c["yr_ssn"].unique())
    colors = dict(zip(seasons, SEASON_COLORS * 3))
    h = 0.8 / len(seasons)
    labels_per_bar_points = 0.27 * A3_LANDSCAPE[1] * 72 / max(len(businesses) * len(seasons), 1)
    show_value_labels = labels_per_bar_points >= 8
    for (m, label), (x, y) in zip(METRIC_LABELS.items(), [(0.07, 0.56), (0.55, 0.56), (0.07, 0.24), (0.55, 0.24)]):
        ax = fig.add_axes([x, y, 0.40, 0.27])
        _style(ax)
        ax.grid(axis="y", visible=False)
        p = c.pivot(index="bu_name", columns="yr_ssn", values=m).reindex(businesses)
        for j, s in enumerate(seasons):
            pos = np.arange(len(businesses)) + (j - (len(seasons) - 1) / 2) * h
            ax.barh(pos, p[s].fillna(0), height=h, color=colors[s], label=s)
            if show_value_labels:
                for yy, v in zip(pos, p[s]):
                    if v == v:
                        ax.text(v + 0.005, yy, f"{v:.0%}", va="center", fontsize=6.5, color=INK)
        ax.set_yticks(range(len(businesses)))
        ax.set_yticklabels(businesses, fontsize=8)
        ax.invert_yaxis()
        ax.set_xlim(0, 1.08)
        ax.set_xticks(np.linspace(0, 1, 6))
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.set_title(label, fontsize=11, fontweight="bold", color=INK, loc="left")
        if (x, y) == (0.07, 0.56):
            ax.legend(title="シーズン", fontsize=8, title_fontsize=8, loc="lower right", frameon=False)
    sp = rl.season_spans(df)
    spans = [f"{s}：{r.start:%Y/%m/%d}〜{r.end:%Y/%m/%d}（{r.sections}断面）" for s, r in sp.iterrows()]
    half = (len(spans) + 1) // 2
    label_note = "" if show_value_labels else "値ラベルは過密のため省略。"
    fig.text(0.04, 0.2, label_note + "値は対象期間の分子合計 ÷ 分母合計。バーなしはデータなし。対象期間　" + "、".join(spans[:half]), fontsize=9, color=MUTED)
    if spans[half:]:
        fig.text(0.04, 0.183, "、".join(spans[half:]), fontsize=9, color=MUTED)
    _notes(fig, rl.season_gap_highlights(df), 0.16, size=9, title="シーズン差が大きい事業（上位3）")
    return fig


def page5_composition(df, total_pages=5, source_label="fr-dev-age.dev_tdse_cpp_retrospective.usage_rate"):
    fig = _page("5. 意思入れ・発注の内訳と対象規模", _meta(df), 5, total_pages, source_label)
    bases = [("count", "個数ベース（集約数）", "集約数"), ("plan_qty", "数量ベース（計画数量）", "計画数量（点）")]
    composition_handles = [Patch(facecolor=color, label=category) for category, color in STATUS_COLORS.items()]
    population_handles = [
        plt.Line2D([], [], color=color, linewidth=1.4, marker="o", markersize=3, label=label)
        for (_, label), color in zip(POP_LABELS.items(), POP_COLORS)
    ]
    for col, (basis, name, unit) in enumerate(bases):
        x = 0.07 + col * 0.48
        ax = fig.add_axes([x, 0.53, 0.40, 0.34])
        _style(ax)
        _, share = rl.composition(df, basis)
        bottom = np.zeros(len(share))
        for cat, color in STATUS_COLORS.items():
            v = share[cat].fillna(0).to_numpy()
            ax.bar(share.index, v, bottom=bottom, width=6, color=color, label=cat)
            bottom += v
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        _date_axis(ax)
        ax.set_title(f"内訳（{name}）", fontsize=11, fontweight="bold", color=INK, loc="left")
        ax2 = fig.add_axes([x, 0.10, 0.40, 0.33])
        _style(ax2)
        pop = rl.population(df, basis)
        for (key, label), color, series in zip(POP_LABELS.items(), POP_COLORS, pop.columns):
            ax2.plot(pop.index, pop[series], label=label, color=color, linewidth=1.4, marker="o", markersize=2)
        ax2.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax2.set_ylabel(unit, fontsize=9, color=MUTED)
        _date_axis(ax2)
        ax2.set_title(f"対象規模の推移（{name}）", fontsize=11, fontweight="bold", color=INK, loc="left")
    fig.legend(handles=composition_handles, loc="upper center", bbox_to_anchor=(0.5, 0.915), ncol=4,
               fontsize=9, frameon=False)
    fig.legend(handles=population_handles, loc="upper center", bbox_to_anchor=(0.5, 0.475), ncol=4,
               fontsize=9, frameon=False)
    fig.text(0.04, 0.05, "内訳の分母は各断面の全対象（集約数または全計画数量）。個数と計画数量は単位が異なるため別の図で表示。", fontsize=9, color=MUTED)
    return fig


def appendix_department_rankings(
    df,
    total_pages=7,
    page_no=6,
    source_label="fr-dev-age.dev_tdse_cpp_retrospective.usage_rate",
):
    fig = _page("付録B-1. 部門別活用率ランキング", _meta(df), page_no, total_pages, source_label)
    order = rl.department_ranking(df, "発注あり").sort_values("発注あり・個数", ascending=False)["department_cd"].tolist()
    positions = [(0.29, 0.54), (0.68, 0.54), (0.29, 0.10), (0.68, 0.10)]
    for i, ((m, label), (x, y)) in enumerate(zip(METRIC_LABELS.items(), positions)):
        ax = fig.add_axes([x, y, 0.29 if i % 2 == 0 else 0.27, 0.34])
        _style(ax)
        r = rl.department_ranking(df, m.split("・")[0]).set_index("department_cd")[m].reindex(order)
        ax.barh(range(len(order)), r.fillna(0), color=METRIC_COLORS[m])
        for yy, v in enumerate(r):
            if v == v:
                ax.text(v + 0.01, yy, f"{v:.1%}", va="center", fontsize=8.5, color=INK)
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels(order if i % 2 == 0 else [], fontsize=max(8, min(10, 250 / max(len(order), 1))))
        ax.invert_yaxis()
        ax.set_xlim(0, 1.15)
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.set_title(label, fontsize=11, fontweight="bold", color=INK, loc="left")
    fig.text(0.96, 0.905, "全パネル共通の部門順：発注あり（個数ベース）の期間合算率 降順",
             fontsize=9, color=MUTED, ha="right", va="center")
    return fig


def appendix_department_heatmaps(
    df,
    total_pages=7,
    page_no=7,
    source_label="fr-dev-age.dev_tdse_cpp_retrospective.usage_rate",
):
    fig = _page("付録B-2. 部門別活用率の推移", _meta(df), page_no, total_pages, source_label)
    order = rl.department_ranking(df, "発注あり").sort_values("発注あり・個数", ascending=False)["department_cd"].tolist()
    positions = [(0.18, 0.51), (0.61, 0.51), (0.18, 0.075), (0.61, 0.075)]
    im = None
    for i, ((m, label), (x, y)) in enumerate(zip(METRIC_LABELS.items(), positions)):
        ax = fig.add_axes([x, y, 0.31, 0.37])
        rate, state = rl.heatmap_frame(df, m, by="department_cd")
        rate, state = rate.reindex(order), state.reindex(order)
        label_size = max(4.5, min(7.5, 270 / max(len(rate), 1)))
        im = draw_heatmap(ax, rate, state, label + "：部門 × 断面",
                          label_size=label_size, show_ylabels=i % 2 == 0)
    _heat_legend(fig, im, [0.95, 0.25, 0.01, 0.5])
    fig.text(0.96, 0.935, "部門順は付録B-1と共通／色は4図共通（0〜100%）", fontsize=9.5, color=MUTED, ha="right", va="center")
    return fig
