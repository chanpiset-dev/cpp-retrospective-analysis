"""②-i レポートの図（Matplotlib）。1関数＝1ページ（Figureを返す）。事業(bu_name) × シーズン(yrssn)で並べる。"""
import os
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

import matplotlib
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib import pyplot as plt
from matplotlib.colors import PowerNorm

from . import report_logic as rl

A3_LANDSCAPE = (16.54, 11.69)
FONT_ADJUSTEDS = ["IPAexGothic", "IPAGothic", "Noto Sans CJK JP", "Noto Sans JP", "Yu Gothic",
                   "Meiryo", "Hiragino Sans", "Hiragino Kaku Gothic ProN", "TakaoGothic"]
UP_COLOR, DOWN_COLOR = "#d55e00", "#0072b2"
LINE_QTY, LINE_IDX = "#4c78a8", "#e45756"
CAND_COLOR, PROMO_COLOR, PEAK_COLOR = "#f2c200", "#8e6bbf", "#000000"
MUTED = "#5f6c7b"
MIN_N = 5  # 部門ヒートマップで、集約数がこれ未満のセルは灰色にする


def setup_font():
    """日本語フォントを設定する。見つからなければエラーにする（文字化け防止）。"""
    try:
        import japanize_matplotlib  # noqa: F401  IPAexGothic同梱
    except ImportError:
        pass
    path = os.environ.get("REPORT_FONT_PATH", "")
    if path and os.path.exists(path):
        font_manager.fontManager.addfont(path)
        name = font_manager.FontProperties(fname=path).get_name()
        matplotlib.rcParams.update({"font.family": name, "axes.unicode_minus": False})
        return name
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in [os.environ.get("REPORT_FONT", ""), *FONT_ADJUSTEDS]:
        if name in installed:
            matplotlib.rcParams.update({"font.family": name, "pdf.fonttype": 42, "axes.unicode_minus": False})
            return name
    raise RuntimeError("日本語フォントが見つかりません。japanize-matplotlibを入れるか REPORT_FONT_PATH を指定してください")


FOOTER_EXTRA = ""  # notebookから元テーブル名・評価期間などを渡す
PRIORITY_NOTE = "意思入れなしの判定順：計画数量ゼロ → 通常範囲（0.9 < 指数 < 1.1）→ 同値3週以上連続 → 限定・売変。その他は意思入れあり（ルール判定）。評価断面 2025-08-25。"


def _finish(fig, right=1.0):
    fig.text(0.02, 0.008, PRIORITY_NOTE + (" " + FOOTER_EXTRA if FOOTER_EXTRA else ""), fontsize=7, color=MUTED, ha="left")
    fig.tight_layout(rect=(0, 0.02, right, 0.94))


def _percent_key(fig, axes):
    """全パネル共通の割合と色の対応を表示する。"""
    image = next((im for ax in axes.flat for im in ax.images), None)
    if image is None:
        return
    top = image.norm.vmax
    ticks = top * np.array([0, .1, .25, .5, .75, 1])
    fig.subplots_adjust(right=.945)
    bar = fig.colorbar(image, ax=list(axes.flat), fraction=.025, pad=.015, aspect=45,
                       ticks=ticks, format=lambda v, _: f"{v:.1%}")
    bar.ax.tick_params(labelsize=7)


def _inside_key(ax, handles):
    ax.legend(handles=handles, ncol=len(handles), loc="upper center", frameon=False,
              fontsize=7, handlelength=1.3, columnspacing=1.2, handletextpad=.45)


def _peak_key():
    return Patch(facecolor="#e6e9ee", edgecolor="#bdc4cf", label=f"ピーク±{rl.PEAK_NEAR_WEEKS}週")


def _txt(v, vmax):
    """濃いセルは白、薄いセルは黒の文字色。"""
    return "white" if vmax and v / vmax > 0.6 else "#1f2933"


def _grid(rows, title, subtitle="", figsize=None, cols=rl.SEASONS, **kw):
    figsize = figsize or (A3_LANDSCAPE[0], max(6.0, 2.1 * len(rows) + 1.4))  # 事業が増えるとページも大きくなる
    fig, axes = plt.subplots(len(rows), len(cols), figsize=figsize, squeeze=False, **kw)
    fig.suptitle(title, fontsize=15, fontweight="bold", x=0.02, ha="left")
    if subtitle:
        fig.text(0.02, 0.945, subtitle, fontsize=9, color=MUTED, ha="left")
    return fig, axes


def _rows(frame, with_total=True):
    return rl.bu_list(frame) + ([rl.TOTAL] if with_total else [])


def _empty(ax, text="データなし"):
    ax.text(0.5, 0.5, text, ha="center", va="center", color=MUTED, transform=ax.transAxes)
    ax.set_xticks([])
    ax.set_yticks([])


def page_week_heatmaps(frame, category, order, title, cmap, count_note, count_col="sls_sum_cnt",
                       total_col="total_sls_sum_cnt", size_label="集約数", subtitle_head="セルの数字は、その週の対象集約に占める割合（%）。色は平方根スケール（小さい値も見えやすい）。",
                       full_scale=True):
    """週 × 区分のヒートマップ。行=事業(+全事業)、列=シーズン。セルは週内割合（%）。"""
    data = rl.with_total_ratio(frame, category, order, count_col, total_col)
    vmax = 1.0 if full_scale else max(0.05, float(np.ceil(data.ratio.max() * 20) / 20))
    rows = _rows(frame)
    fig, axes = _grid(rows, title, f"{subtitle_head}{count_note}", figsize=(A3_LANDSCAPE[0], max(7.0, 0.30 * len(order) * len(rows) + 1.6)),
                      constrained_layout=False)
    for i, bu in enumerate(rows):
        for j, ssn in enumerate(rl.SEASONS):
            ax = axes[i][j]
            sub = data[(data.bu_name == bu) & (data.yrssn == ssn)]
            if sub.empty:
                _empty(ax)
                continue
            pv = sub.pivot_table(index="category", columns="sales_week", values="ratio", observed=False).reindex(index=order, columns=sorted(sub.sales_week.unique()))
            tot = sub.drop_duplicates("sales_week").set_index("sales_week")["total_sls_sum_cnt"]
            ax.imshow(pv.to_numpy(dtype=float), aspect="auto", cmap=cmap, norm=PowerNorm(0.5, vmin=0, vmax=vmax))
            for (r, c), v in np.ndenumerate(pv.to_numpy()):
                if v >= 0.005:
                    ax.text(c, r, f"{v * 100:.0f}", ha="center", va="center", fontsize=4.5,
                            color="white" if v > 0.36 * vmax else "#1f2933")
            ax.set_yticks(range(len(order)), order, fontsize=6)
            ax.set_xticks(range(len(pv.columns)), [f"{w:%m/%d}" for w in pv.columns], rotation=90, fontsize=5)
            ax.set_title(f"{bu} × {ssn}（{size_label} 最大 {int(tot.max()):,}）", fontsize=8, loc="left")
    _finish(fig)
    _percent_key(fig, axes)
    return fig


def page_index_heatmaps(frame, metric="cnt"):
    """図1a（metric="cnt": 集約数の割合）/ 図1b（metric="qty": 補正後計画数量の割合）。"""
    if metric == "qty":
        return page_week_heatmaps(
            frame, "index_band", rl.BAND_LABELS, "図1b 週 × adjst_val区分：計画数量ベース（事業×シーズン別）", "YlOrRd",
            "月曜始まりの販売週。0.9は下側、1.1は上側の区分に含む。数量の小さい立ち上がり期に指数が大きい集約は、図1a（集約数）より薄く出る。",
            count_col="sls_qty_sum", total_col="total_plan_qty_sum", size_label="週の計画数量",
            subtitle_head="セルの数字は、その週の補正後計画数量(sls_qty)合計に占める割合（%）。色は平方根スケール。")
    return page_week_heatmaps(
        frame, "index_band", rl.BAND_LABELS, "図1a 週 × adjst_val区分：集約数ベース（事業×シーズン別）", "YlOrRd",
        "月曜始まりの販売週。0.9は下側、1.1は上側の区分に含む。")


def page_index_adjusted_heatmaps(frame, denominator="all", metric="cnt"):
    """図1d: 意思入れありの週だけを、週 × adjst_val区分で数える。

    denominator="all": 分母はその週の全集約（図1aと同じ。図1dのセル <= 図1aのセル）。
    denominator="adjusted": 分母はその週の意思入れありの集約（意思入れありの中での内訳）。
    """
    order = rl.BAND_LABELS
    qty = metric == "qty"
    unit = "計画数量" if qty else "集約"
    if denominator == "all":
        total_col, size_label = ("total_plan_qty_sum", "週の計画数量") if qty else ("total_sls_sum_cnt", "集約数")
        head = f"色は平方根スケール。セルの数字は、その週の全対象{unit}に占める『意思入れあり』の割合（%）。図1{'b' if qty else 'a'}と同じ分母なので、同じセル以下になる。"
    elif denominator == "adjusted":
        total_col, size_label = ("total_adjusted_plan_qty_sum", "週内の意思入れあり数量") if qty else ("total_adjusted_count", "週内の意思入れあり数")
        head = f"色は平方根スケール。セルの数字は、その週の『意思入れあり』の{unit}のうち、各区分が占める割合（%）。分母が正の列は丸め前で合計100%。白い列は分母ゼロ。"
    else:
        raise ValueError("denominator は 'all' または 'adjusted'")
    return page_week_heatmaps(
        frame, "index_band", order, f"図1{'e' if qty else 'd'} 週 × adjst_val区分：意思入れありのみ・{'計画数量' if qty else '集約数'}ベース（事業×シーズン別）", "YlOrRd",
        "判定条件はページ下部に記載。全パネル共通の色尺度。",
        count_col="adjusted_plan_qty_sum" if qty else "adjusted_count", total_col=total_col, size_label=size_label,
        subtitle_head=head, full_scale=False)


def page_index_qty_abs(frame, adjusted_only=False):
    """図1c / 図1f: 週 × adjst_val区分の実数量(sls_qty合計)。割合ではないので立ち上がり期とピークを比較できる。

    セルに数字は書かず、グラデーションバーで読む。色は事業(行)ごとに2シーズン共通、平方根スケール。
    """
    order = rl.BAND_LABELS
    col = "adjusted_plan_qty_sum" if adjusted_only else "sls_qty_sum"
    f = frame[["bu_name", "yrssn", "sales_week", "index_band", col]].rename(columns={"index_band": "category", col: "qty"})
    allbu = f.groupby(["yrssn", "sales_week", "category"], as_index=False)["qty"].sum().assign(bu_name=rl.TOTAL)
    data = pd.concat([f, allbu[f.columns]], ignore_index=True)
    rows = _rows(frame)
    norms = []
    what = "意思入れありのみ" if adjusted_only else "全集約"
    fig, axes = _grid(rows, f"図1{'f' if adjusted_only else 'c'} 週 × adjst_val区分：実数量（補正後計画数量 sls_qty 合計・{what}）",
                      "セルの色は各区分の週の計画数量の合計（割合ではない）。色の範囲は事業ごとに2シーズン共通で、右のバーで読む（平方根スケール）。"
                      "立ち上がり期とピークの規模の違いを見るための図。",
                      figsize=(A3_LANDSCAPE[0], max(7.0, 0.30 * len(order) * len(rows) + 1.6)), constrained_layout=False)
    for i, bu in enumerate(rows):
        sub_bu = data[data.bu_name == bu]
        vmax = max(1.0, float(sub_bu.qty.max())) if not sub_bu.empty else 1.0
        for j, ssn in enumerate(rl.SEASONS):
            ax = axes[i][j]
            sub = sub_bu[sub_bu.yrssn == ssn]
            if sub.empty:
                _empty(ax)
                continue
            pv = sub.pivot_table(index="category", columns="sales_week", values="qty", aggfunc="sum", observed=False).reindex(index=order, columns=sorted(sub.sales_week.unique())).fillna(0)
            im = ax.imshow(pv.to_numpy(dtype=float), aspect="auto", cmap="YlOrRd", norm=PowerNorm(0.5, vmin=0, vmax=vmax))
            ax.set_yticks(range(len(order)), order, fontsize=6)
            ax.set_xticks(range(len(pv.columns)), [f"{w:%m/%d}" for w in pv.columns], rotation=90, fontsize=5)
            ax.set_title(f"{bu} × {ssn}（色の最大 {vmax:,.0f}）", fontsize=8, loc="left")
        norms.append((i, vmax))
    _finish(fig, right=0.95)
    for i, vmax in norms:
        p0, p1 = axes[i][0].get_position(), axes[i][-1].get_position()
        cax = fig.add_axes([0.955, p1.y0, 0.01, p1.height])
        cb = fig.colorbar(plt.cm.ScalarMappable(norm=PowerNorm(0.5, vmin=0, vmax=vmax), cmap="YlOrRd"), cax=cax)
        cb.set_label("数量", fontsize=7)
        cb.ax.tick_params(labelsize=6)
    return fig


def page_reason_heatmaps(frame):
    return page_week_heatmaps(
        frame, "reason", rl.REASON_LABELS, "図2 週 × 判定区分（事業×シーズン別）", "Blues",
        "意思入れありは、計画数量ゼロ・通常範囲・同値3週以上連続・限定売変のいずれにも当たらない指数の週（確定ラベルではない）。")


def page_adjusted_direction(direction):
    """意思入れあり週のadjst_val区分別の件数。行=事業(+全事業)、列=シーズン。"""
    bands = rl.ADJST_BANDS
    rows = _rows(direction)
    fig, axes = _grid(rows, "図3 意思入れあり週の方向・大きさ（事業×シーズン別）",
                      "棒は意思入れあり週数（集約×週）。棒上の数字はその区分のadjst_valの中央値。"
                      "全事業は事業別の中央値を合算せず、全事業の意思入れあり週から直接求めた中央値。")
    for i, bu in enumerate(rows):
        for j, ssn in enumerate(rl.SEASONS):
            ax = axes[i][j]
            sub = direction[(direction.yrssn == ssn) & (direction.bu_name == bu)]
            if sub.empty:
                _empty(ax)
                continue
            g = sub.groupby("adjst_band").agg(n=("adjusted_week_count", "sum"), p50=("adjst_p50", "median")).reindex(bands)
            cnt = g.n.fillna(0)
            colors = [DOWN_COLOR if b in ("<0.5", "0.5-0.7", "[0.7,0.9]") else UP_COLOR for b in bands]
            ax.bar(range(len(bands)), cnt.to_numpy(), color=colors)
            for k, b in enumerate(bands):
                if cnt[b] > 0:
                    ax.text(k, cnt[b], f"{g.p50[b]:.2f}", ha="center", va="bottom", fontsize=6)
            ax.set_ylim(0, max(1, cnt.max()) * 1.5)
            _inside_key(ax, [Patch(color=DOWN_COLOR, label="下方（0.9以下）"),
                             Patch(color=UP_COLOR, label="上方（1.1以上）")])
            ax.set_xticks(range(len(bands)), bands, fontsize=7)
            ax.tick_params(axis="y", labelsize=6)
            ax.set_title(f"{bu} × {ssn}（意思入れあり {int(cnt.sum()):,} 週）", fontsize=8, loc="left")
    _finish(fig)
    return fig


def page_adjusted_weeks(weeks_dist, summary=None):
    """図8。各集約を累計週数の整数値に1回だけ計上。事業別の分母で割合を比較する。"""
    from matplotlib.ticker import PercentFormatter

    rows = _rows(summary if summary is not None else weeks_dist)
    fig, axes = _grid(rows, "図8　意思入れあり集約の累計意思入れ週数（1週刻み）",
        "横軸は評価期間内の累計週数（連続性は問わない）。棒の高さは1週以上意思入れありの集約数（n）に占める割合。棒上の数字は集約数。0件の週数は棒なし。")
    weeks = np.arange(1, 1 + (int(weeks_dist.adjusted_week_count.max()) if len(weeks_dist) else 1))
    keys = ["bu_name", "yrssn"]
    freq = weeks_dist.groupby(keys + ["adjusted_week_count"]).adjusted_count.sum()
    peak = (freq / freq.groupby(level=[0, 1]).transform("sum")).max()
    top = min(1, max(.1, np.ceil(peak * 10) / 10))
    for (i, j), ax in np.ndenumerate(axes):
        bu, season = rows[i], rl.SEASONS[j]
        g = weeks_dist[(weeks_dist.bu_name == bu) & (weeks_dist.yrssn == season)]
        count = g.groupby("adjusted_week_count").adjusted_count.sum().reindex(weeks, fill_value=0)
        n = int(count.sum())
        ax.set_title(f"{bu} × {season}    n = {n:,} 集約", fontsize=9, loc="left")
        if not n:
            _empty(ax, "該当集約なし")
            continue
        share = count.to_numpy(dtype=float) / n
        ax.bar(weeks, share, width=.9, color="#226a99", zorder=2)
        for week, value, k in zip(weeks, share, count):
            if k:
                ax.annotate(f"{k:,}", (week, value), xytext=(0, 2), textcoords="offset points",
                            ha="center", va="bottom", fontsize=7 if len(weeks) <= 18 else 6)
        ax.set_xlim(.5, weeks[-1] + .5)
        ax.set_xticks(weeks)
        ax.set_ylim(0, top * 1.2)
        ax.set_yticks(np.linspace(0, top, 5))
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=1 if int(round(top*10)) % 2 else 0))
        ax.grid(axis="y", color="#e6e9ee", zorder=0)
        ax.tick_params(labelsize=7)
        ax.spines[["top", "right"]].set_visible(False)
    _finish(fig)
    return fig


# 図6・7。寸法はインチ、棒の太さは行高に対する比率。
ROW_HEIGHT = .46
BAR_HEIGHT = .68
ROW_TOP, ROW_BOTTOM = 1.32, .63
SEASON_GAP = .84


def _row_panels(count, title, note, *, stacked=False):
    nrows, ncols = (len(rl.SEASONS), 1) if stacked else (1, len(rl.SEASONS))
    height = (ROW_TOP + ROW_BOTTOM + (.24 if stacked else 0)
              + ROW_HEIGHT * max(1, count) * nrows + SEASON_GAP * (nrows - 1))
    fig, axes = plt.subplots(nrows, ncols, figsize=(A3_LANDSCAPE[0], height), squeeze=False)
    fig.suptitle(title, fontsize=15, weight="bold", x=.02, y=1-.11/height, ha="left")
    fig.text(.02, 1-.63/height, note, fontsize=9, color=MUTED)
    fig.text(.02, .09/height, PRIORITY_NOTE + (" " + FOOTER_EXTRA if FOOTER_EXTRA else ""),
             fontsize=7, color=MUTED)
    return fig, axes


def _dept_panels(summary, title, note):
    departments = sorted(summary.dept_cd_name.dropna().unique())
    fig, axes = _row_panels(len(departments), title, note)
    return fig, axes, departments


def _bar_axis(ax, season, count, columns):
    ax.set_ylim(count - .5, -.5)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
    ax.tick_params(axis="x", labelsize=8)
    ax.set_title(season, fontsize=10, loc="left")
    ax.legend(fontsize=8, ncol=columns, loc="lower right", bbox_to_anchor=(1, 1),
              borderaxespad=0, frameon=False)


def _finish_rows(fig, *, stacked_rows=None):
    fig.tight_layout(pad=1.2)
    height = fig.get_figheight()
    bottom = ROW_BOTTOM
    if stacked_rows is not None:
        bottom += .24
        fig.subplots_adjust(hspace=SEASON_GAP / (max(1, stacked_rows) * ROW_HEIGHT))
    fig.subplots_adjust(top=1-ROW_TOP/height, bottom=bottom/height, right=.935)


def _row_colorbar(fig, axes, count):
    image = next((im for ax in axes.flat for im in ax.images), None)
    if image is not None:
        first, last = axes[0, -1].get_position(), axes[-1, -1].get_position()
        bar = fig.add_axes([first.x1 + .01, last.y0, .009, first.y1 - last.y0])
        ticks = np.linspace(0, image.norm.vmax, 3 if count <= 3 else 5)
        fig.colorbar(image, cax=bar, ticks=ticks, format=lambda v, _: f"{v:.1%}").ax.tick_params(labelsize=7)


def page_dept_direction(summary):
    """図6b: 部門別に、意思入れありの集約の方向の内訳（上方のみ/下方のみ/両方）。全事業合算、部門コード順。"""
    fig, axes, departments = _dept_panels(
        summary, "図6b 部門別の意思入れ方向（上方のみ／下方のみ／両方）",
        "全事業合算。各部門の意思入れあり集約数（括弧内）を100%とした構成比。両方は上方・下方の週がともにある集約。該当集約がない行は空欄。")
    parts = [("上方のみ", UP_COLOR), ("下方のみ", DOWN_COLOR), ("両方", "#8a8f98")]
    for ax, ssn in zip(axes[0], rl.SEASONS):
        d = summary[summary.yrssn == ssn].groupby("dept_cd_name")[["adjusted_count", "up_sls_sum_cnt", "down_sls_sum_cnt", "both_sls_sum_cnt"]].sum()
        if d.empty:
            _empty(ax)
            continue
        d = d.reindex(departments).fillna(0)
        share = pd.DataFrame({"上方のみ": d.up_sls_sum_cnt - d.both_sls_sum_cnt, "下方のみ": d.down_sls_sum_cnt - d.both_sls_sum_cnt,
                              "両方": d.both_sls_sum_cnt}).div(d.adjusted_count.replace(0, np.nan), axis=0).fillna(0)
        left = np.zeros(len(d))
        for name, color in parts:
            ax.barh(range(len(d)), share[name], height=BAR_HEIGHT, left=left, color=color, label=name)
            for k, v in enumerate(share[name]):
                if v >= 0.08:
                    ax.text(left[k] + v / 2, k, f"{v * 100:.0f}%", ha="center", va="center", fontsize=7, color="white")
            left += share[name].to_numpy()
        ax.set_yticks(range(len(d)), [f"{n} ({int(c):,})" for n, c in zip(d.index, d.adjusted_count)], fontsize=7)
        _bar_axis(ax, ssn, len(d), len(parts))
    _finish_rows(fig)
    return fig


def _offset_data(peak_offset, bu, ssn, xs):
    sub = peak_offset[peak_offset.yrssn == ssn]
    if bu != rl.TOTAL:
        sub = sub[sub.bu_name == bu]
    if sub.empty:
        return None
    cols = [c for c in sub.columns if c.endswith(("_cnt", "_count"))]
    return sub.groupby("weeks_from_peak")[cols].sum().reindex(xs).fillna(0)


def page_peak_offset(peak_offset, span=8):
    """最も近いピーク週からの距離別の意思入れ率。分母は全対象集約×週。±2週が近傍。"""
    rows = _rows(peak_offset)
    fig, axes = _grid(rows, "図4a ピーク周辺の意思入れ率（事業×シーズン別）",
                  "距離別の意思入れ率＝意思入れありの件数÷同じ距離の全対象集約×週。"
                  "計画数量ゼロの週も分母に含む。"
                  f"横軸＝最寄りのピークとの差（週、負＝前）。")
    xs = np.arange(-span, span + 1)
    for i, bu in enumerate(rows):
        for j, ssn in enumerate(rl.SEASONS):
            ax = axes[i][j]
            g = _offset_data(peak_offset, bu, ssn, xs)
            if g is None:
                _empty(ax)
                continue
            den = g.plan_week_count.replace(0, np.nan)
            up, down = (g.adjusted_up_cnt / den).fillna(0), (g.adjusted_down_cnt / den).fillna(0)
            ax.axvspan(-rl.PEAK_NEAR_WEEKS - .5, rl.PEAK_NEAR_WEEKS + .5, color="#e6e9ee", zorder=0)
            ax.bar(xs, up, color=UP_COLOR, label="上方")
            ax.bar(xs, down, bottom=up, color=DOWN_COLOR, label="下方")
            for x, r in zip(xs, up + down):
                if r > 0:
                    ax.text(x, r, f"{r * 100:.0f}", ha="center", va="bottom", fontsize=5)
            near = g.loc[-rl.PEAK_NEAR_WEEKS:rl.PEAK_NEAR_WEEKS]
            nd = near.plan_week_count.sum()
            rate_label = f"{near.adjusted_week_count.sum() / nd:.0%}" if nd else "算出不可"
            ax.set_xticks(xs)
            ax.set_ylim(0, max(0.05, float((up + down).max()) * 1.5))
            ax.yaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
            ax.tick_params(labelsize=6)
            ax.set_title(f"{bu} × {ssn}（近傍の意思入れ率 {rate_label}、分母 {int(nd):,} 集約×週）", fontsize=8, loc="left")
            _inside_key(ax, [Patch(color=UP_COLOR, label="上方（1.1以上）"),
                             Patch(color=DOWN_COLOR, label="下方（0.9以下）"), _peak_key()])
    _finish(fig)
    return fig


REASON_COLORS = {"限定・売変": "#8a6bbf", "通常範囲": "#b8c4d6", "同値3週以上連続": "#e0c46c", "意思入れあり": "#e8743b", "計画数量ゼロ": "#999999"}
REASON_COLS = {"限定・売変": "promo_week_cnt", "通常範囲": "normal_week_cnt", "同値3週以上連続": "flat_week_cnt",
               "意思入れあり": "adjusted_week_count", "計画数量ゼロ": "zero_week_cnt"}


def page_peak_offset_reason(peak_offset, span=8):
    """図4b: ピークからの距離別の判定区分の内訳（全週が分母、%の積み上げ）。"""
    rows = _rows(peak_offset)
    fig, axes = _grid(rows, "図4b ピーク周辺の判定区分の内訳（事業×シーズン別）",
                      "棒は各距離の判定区分の構成比。分母は図4aと同じ距離別の全対象集約×週。横軸は最寄りのピークとの差（週、負はピーク前）。")
    xs = np.arange(-span, span + 1)
    for i, bu in enumerate(rows):
        for j, ssn in enumerate(rl.SEASONS):
            ax = axes[i][j]
            g = _offset_data(peak_offset, bu, ssn, xs)
            if g is None:
                _empty(ax)
                continue
            tot = g.plan_week_count.replace(0, np.nan)
            ax.axvspan(-rl.PEAK_NEAR_WEEKS - .5, rl.PEAK_NEAR_WEEKS + .5, color="#e6e9ee", zorder=0)
            bottom = np.zeros(len(xs))
            for name, col in REASON_COLS.items():
                v = (g[col] / tot).fillna(0).to_numpy()
                ax.bar(xs, v, bottom=bottom, color=REASON_COLORS[name], label=name)
                bottom += v
            ax.set_xticks(xs)
            ax.set_ylim(0, 1.26)
            ax.set_yticks(np.linspace(0, 1, 5))
            ax.yaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
            ax.tick_params(labelsize=6)
            ax.set_title(f"{bu} × {ssn}", fontsize=8, loc="left")
            _inside_key(ax, [Patch(color=REASON_COLORS[k], label=k) for k in REASON_COLS] + [_peak_key()])
    _finish(fig)
    return fig


def page_top_n(detail, bu_name, yrssn, n_cols=3, adjst_cap=5.0):
    """計画数量が大きい上位N集約の推移。1ページ＝1事業×1シーズン。"""
    sub = detail[(detail.bu_name == bu_name) & (detail.yrssn == yrssn)].copy()
    for col in ("is_adjusted", "is_peak_week", "is_near_peak"):
        sub[col] = sub[col].fillna(False).astype(bool)
    ids = sub.drop_duplicates("sls_sum_id").sort_values("qty_rank")
    n = len(ids)
    if n == 0:
        return None
    n_rows = -(-n // n_cols)
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(A3_LANDSCAPE[0], 2.9 * n_rows + 1.8), squeeze=False)
    height = fig.get_figheight()
    fig.suptitle(f"図5 意思入れあり・数量上位{n}集約の推移：{bu_name} × {yrssn}", fontsize=15, fontweight="bold", x=0.02, y=1 - 0.1 / height, ha="left")
    keys = [
        Line2D([], [], color=LINE_QTY, label="計画数量（左）"),
        Line2D([], [], color=LINE_IDX, label="指数（右）"),
        Line2D([], [], color=LINE_IDX, ls=":", label="指数1"),
        Line2D([], [], marker="*", color=PEAK_COLOR, ls="", markersize=10, label="ピーク週"),
        _peak_key(),
        Line2D([], [], marker="o", color=CAND_COLOR, markeredgecolor="black", ls="", label="意思入れあり"),
        Line2D([], [], marker="D", color=PROMO_COLOR, ls="", label="限定・売変"),
    ]
    fig.legend(handles=keys, loc="upper center", bbox_to_anchor=(.5, 1 - .44 / height),
               ncol=len(keys), frameon=False, fontsize=9)
    fig.text(.02, 1 - .91 / height, f"両軸は0始まり。指数の最大値が{adjst_cap:g}を超える集約では右軸の1超を対数表示。目盛りは元の指数。", fontsize=9, color=MUTED)
    for ax in axes.ravel():
        ax.axis("off")
    for ax, (_, row) in zip(axes.ravel(), ids.iterrows()):
        ax.axis("on")
        d = sub[sub.sls_sum_id == row.sls_sum_id].sort_values("sales_week")
        near = d.loc[d.is_near_peak, "sales_week"]
        # 離れた複数ピークの間にある非近傍週は塗らない。
        half = pd.Timedelta(days=3.5)
        for _, run in near.groupby(near.diff().ne(pd.Timedelta(weeks=1)).cumsum()):
            ax.axvspan(run.min() - half, run.max() + half, color="#e6e9ee", zorder=0)
        ax.plot(d.sales_week, d.sls_qty, color=LINE_QTY, lw=1.2)
        peak = d[d.is_peak_week]
        ax.scatter(peak.sales_week, peak.sls_qty, marker="*", s=60, color=PEAK_COLOR, zorder=5)
        ax2 = ax.twinx()
        ax2.plot(d.sales_week, d.adjst_val, color=LINE_IDX, lw=1, alpha=.8)
        ax2.axhline(1.0, color=LINE_IDX, lw=.5, ls=":")
        ax.set_ylim(0, d.sls_qty.max() * 1.1)
        amax = max(1.5, d.adjst_val.max() * 1.08)
        if d.adjst_val.max() > adjst_cap:
            ax2.set_yscale("symlog", linthresh=1.0, linscale=1.0)
            ticks = [0, 1] + [10**k for k in range(1, int(np.log10(amax))+1)]
            if amax < 10:
                ticks.append(5)
            ax2.set_yticks(ticks, [f"{t:,}" for t in ticks])
        ax2.set_ylim(0, amax)
        cand = d[d.is_adjusted.astype(bool)]
        promo = d[d.reason == "限定・売変"]
        ax2.scatter(cand.sales_week, cand.adjst_val, s=18, color=CAND_COLOR, edgecolor="k", lw=.4, zorder=6)
        ax2.scatter(promo.sales_week, promo.adjst_val, s=9, marker="D", color=PROMO_COLOR, alpha=.7, zorder=6)
        ax.set_title(f"#{int(row.qty_rank)} {row.sls_sum_id}\n{row.dept_cd_name}  計画数量 {row.rank_qty:,.0f}", fontsize=6.5, loc="left")
        ax.tick_params(labelsize=5)
        ax2.tick_params(labelsize=5)
        ax.set_xticks(d.sales_week.iloc[::4], [f"{w:%m/%d}" for w in d.sales_week.iloc[::4]], rotation=45)
    fig.text(0.02, 0.008, PRIORITY_NOTE + (" " + FOOTER_EXTRA if FOOTER_EXTRA else ""), fontsize=7, color=MUTED, ha="left")
    fig.tight_layout(rect=(0, 0.02, 1, 1 - 1.1 / height))
    return fig


def page_summary(summary):
    """表F（事業×シーズン）をヒートマップで見せる。数値表は report_logic.summarize を表示する。"""
    s = rl.summarize(summary)
    bus = rl.bu_list(s)
    metrics = [("意思入れあり集約率", "意思入れあり集約率"), ("ピーク近傍の意思入れあり集約率", "ピーク近傍の意思入れあり集約率"),
               ("意思入れ率", "意思入れ率（全週に占める）"), ("意思入れあり数量シェア", "意思入れあり集約の計画数量シェア")]
    fig, axes = plt.subplots(1, len(metrics), figsize=(A3_LANDSCAPE[0], max(4.5, 0.75 * len(bus) + 2.5)), squeeze=False)
    fig.suptitle("表F 事業×シーズン別サマリー", fontsize=15, fontweight="bold", x=0.02, ha="left")
    for ax, (col, label) in zip(axes[0], metrics):
        pv = s.pivot(index="bu_name", columns="yrssn", values=col).reindex(index=bus, columns=rl.SEASONS)
        im = ax.imshow(pv.to_numpy(dtype=float), cmap="Blues", vmin=0, vmax=max(0.01, np.nanmax(pv.to_numpy(dtype=float))))
        for (r, c), v in np.ndenumerate(pv.to_numpy(dtype=float)):
            if not np.isnan(v):
                ax.text(c, r, f"{v * 100:.0f}%", ha="center", va="center", fontsize=9, color=_txt(v, np.nanmax(pv.to_numpy(dtype=float))))
        ax.set_xticks(range(len(rl.SEASONS)), rl.SEASONS)
        ax.set_yticks(range(len(bus)), bus)
        ax.set_title(label, fontsize=9)
    _finish(fig)
    fig.subplots_adjust(bottom=0.12, right=.95, wspace=.64)
    for ax in axes.flat:
        fig.colorbar(ax.images[0], ax=ax, fraction=.05, pad=.045, format=lambda v, _: f"{v:.0%}").ax.tick_params(labelsize=7)
    return fig


def _dept_matrix(summary, numerator, denominator, season):
    s = summary[summary.yrssn == season]
    num = s.pivot_table(index="dept_cd_name", columns="bu_name", values=numerator, aggfunc="sum")
    den = s.pivot_table(index="dept_cd_name", columns="bu_name", values=denominator, aggfunc="sum")
    cols = [b for b in rl.BU_ORDER if b in den.columns]
    n = s.pivot_table(index="dept_cd_name", columns="bu_name", values="sls_sum_cnt", aggfunc="sum")
    return (num / den).reindex(columns=cols), n.reindex(columns=cols), den.reindex(columns=cols)


def page_dept_heatmaps(summary, numerator="adjusted_count", denominator="sls_sum_cnt",
                       title="図6a 部門×事業の意思入れあり集約率", note="意思入れあり集約数 ÷ 集約数"):
    """部門 × 事業。列=シーズンごとのパネル。セルは率と分母。両シーズンで同じ色尺度を使う。"""
    fig, axes, departments = _dept_panels(
        summary, title, f"率 = {note}。括弧内は分母（集約数）。分母が小さいセルは率がぶれやすい。色の範囲は両シーズン共通。")
    matrices = [_dept_matrix(summary, numerator, denominator, ssn) for ssn in rl.SEASONS]
    vmax = max(.01, *(rate.max().max() for rate, _, _ in matrices))
    for ax, ssn, (rate, _, den) in zip(axes[0], rl.SEASONS, matrices):
        rate, den = rate.reindex(departments), den.reindex(departments)
        if rate.empty:
            _empty(ax)
            continue
        arr = rate.to_numpy(dtype=float)
        ax.imshow(arr, cmap="YlOrRd", aspect="auto", vmin=0, vmax=vmax)
        for (r, c), v in np.ndenumerate(arr):
            if not np.isnan(v):
                ax.text(c, r, f"{v * 100:.0f}%\n({int(den.iloc[r, c])})", ha="center", va="center", fontsize=7, color=_txt(v, vmax))
        ax.set_xticks(range(len(rate.columns)), rate.columns, fontsize=8)
        ax.set_yticks(range(len(rate.index)), rate.index, fontsize=7)
        ax.set_title(ssn, fontsize=10, loc="left")
    _finish_rows(fig)
    _row_colorbar(fig, axes, len(departments))
    return fig


def page_dept_weekly(dept_reason, min_sls_sum=MIN_N, business=None):
    """部門 × 週の意思入れ率（事業合算）。立ち上がり期に入りやすいかを部門別に見る。"""
    # 合算・各事業の表示対象セルから共通の上限を計算。
    combined = rl.dept_week_rates(dept_reason)
    individual = rl.dept_week_rates(dept_reason, by=("bu_cd", "yrssn", "dept_cd_name", "sales_week"))
    scale = pd.concat([combined, individual], ignore_index=True)
    data = dept_reason if business is None else dept_reason[dept_reason.bu_name == business]
    rates = rl.dept_week_rates(data)
    rates_ok = rates[rates.sls_sum_cnt >= min_sls_sum]
    departments = sorted(rates_ok.dept_cd_name.unique())
    fig, axes = _row_panels(len(departments),
        f"図7{'b' if business else 'a'} 部門 × 週の意思入れ率（{business or '全事業合算'}）",
        f"率 = その週の意思入れあり集約数 ÷ 全対象集約数。分母が{min_sls_sum}未満の週は空欄。色は全事業・両シーズン共通。", stacked=True)
    vmax = max(0.01, float(scale.loc[scale.sls_sum_cnt >= min_sls_sum, "adjustment_rate"].max()))
    for ax, ssn in zip(axes[:, 0], rl.SEASONS):
        ax.set_title(ssn, fontsize=10, loc="left")
        sub = rates_ok[rates_ok.yrssn == ssn]
        if sub.empty:
            _empty(ax)
            continue
        pv = sub.pivot(index="dept_cd_name", columns="sales_week", values="adjustment_rate")
        pv = pv.reindex(index=departments, columns=sorted(rates.loc[rates.yrssn == ssn, "sales_week"].unique()))
        ax.imshow(pv.to_numpy(dtype=float), aspect="auto", cmap="YlOrRd", vmin=0, vmax=vmax)
        for (r, c), v in np.ndenumerate(pv.to_numpy(dtype=float)):
            if not np.isnan(v):
                ax.text(c, r, f"{v * 100:.0f}", ha="center", va="center", fontsize=7, color=_txt(v, vmax))
        ax.set_yticks(range(len(pv.index)), pv.index, fontsize=7)
        ax.set_xticks(range(len(pv.columns)), [f"{w:%m/%d}" for w in pv.columns], rotation=90, fontsize=7)
    _finish_rows(fig, stacked_rows=len(departments))
    _row_colorbar(fig, axes, len(departments))
    return fig


def _count_row(ax, x, values, label, row=0):
    """週ごとの件数をプロットと同じ横位置に置く。欠測はゼロと区別する。"""
    ax.tick_params(axis="x", pad=16 + 12 * row)
    y = -.055 - .095 * row
    ax.text(-.01, y, label, transform=ax.transAxes, ha="right", va="top", fontsize=7)
    for pos, n in zip(x, values):
        ax.text(pos, y, "—" if pd.isna(n) else f"{int(n)}", transform=ax.get_xaxis_transform(),
                ha="center", va="top", fontsize=6 if len(x) <= 34 else 5, color=MUTED)


def page_weekly_trend(weekly, *, adjusted_only=False, relative=False, cohort=False):
    """同じ週・同じ対象の計画数量と指数を左右の軸で表示する。"""
    import matplotlib.dates as mdates
    from matplotlib.ticker import StrMethodFormatter, MaxNLocator

    if cohort:
        key = "weeks_from_start" if relative else "sales_week"
        weekly = weekly.dropna(subset=[key]).copy()
        if relative:
            weekly[key] = weekly[key].astype(int)
    adjusted_only = adjusted_only or relative or cohort
    prefix = "adjusted_" if adjusted_only else ""
    qty = "adjusted_plan_qty_sum" if adjusted_only else "sls_qty_sum"
    if cohort:
        prefix, qty = "cohort_", "cohort_plan_qty_sum"
    means = [prefix + "mean", prefix + "weighted"]
    scope = "図1h　その週に意思入れありの集約" if adjusted_only else "図1g　全集約"
    rows = rl.bu_list(weekly)
    if relative:
        scope = "図1j　相対週ごとに当週の意思入れあり集約のみ"
    note = "単純平均は各集約を等しく扱い、加重平均は補正後計画数量で重み付け。分母が0の指数は空白。縦軸はパネル別。"
    if adjusted_only:
        note += "n は各週の意思入れあり集約数。中央値は各集約の指数を順に並べた中央の値。"
    if relative:
        note += "0は販売開始週。負は開始前。"
    else:
        note += "指数は数量の補正倍率とは限らない。"
    if cohort:
        scope = ("図1l　相対週" if relative else "図1k　暦週") + "　評価期間に1回以上意思入れありの集約（全週）"
        note = ("数量・指数とも意思入れなしの週を含む。N＝その週に観測された対象集約数、n＝うち当週の意思入れあり集約数。"
                "加重平均の重みは補正後計画数量。分母ゼロは空白。")
        if relative:
            note += "0は販売開始週。評価期間の端ではNが変わる。"
    fig, axes = _grid(rows, scope + "　｜　週別の計画数量と意思入れ指数", note,
                      figsize=(18, (3.25 if adjusted_only else 2.8) * len(rows) + 2))
    key = "weeks_from_start" if relative else "sales_week"
    for j, season in enumerate(rl.SEASONS):
        part = weekly[weekly.yrssn == season]
        if relative:
            weeks = np.arange(weekly[key].min(), weekly[key].max()+1)
        else:
            weeks = pd.date_range(part.sales_week.min(), part.sales_week.max(), freq="7D") if len(part) else []
        for i, bu in enumerate(rows):
            ax = axes[i, j]
            g = part[part.bu_name == bu].set_index(key)
            if g.empty:
                ax.set_axis_off()
                continue
            g = g.reindex(weeks)
            right = ax.twinx()
            caption = [bu, season]
            y = g[qty]
            blue = "#226a99"
            ax.fill_between(weeks, 0, y.to_numpy(dtype=float), color=blue, alpha=.11)
            volume, = ax.plot(weeks, y, color=blue, lw=1.9, label="計画数量合計（左）")
            if y.max() > 0:
                peaks = y[y == y.max()]
                ax.scatter(peaks.index, peaks, color=blue, edgecolors="white", zorder=4)
                when = f"{peaks.index[0]:+d}週" if relative else f"{peaks.index[0]:%m/%d}"
                caption.append(f"数量ピーク {when}  {y.max():,.0f}" +
                               (f"（同率{len(peaks)}週）" if len(peaks) > 1 else ""))
            ax.set_ylim(0, max(1, y.max() * 1.32))
            ax.yaxis.set_major_locator(MaxNLocator(5))
            ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
            ax.tick_params(axis="y", colors=blue)
            baseline = right.axhline(1, color="#788492", lw=1, ls=":", label="指数1")
            simple, = right.plot(weeks, g[means[0]], "--s", ms=3, lw=1.35, color="#7846a0",
                                 label="指数・単純平均（右）")
            weighted, = right.plot(weeks, g[means[1]], "-o", ms=3, lw=1.45, color="#cf5509",
                                   label="指数・加重平均（右）")
            handles = [volume, simple, weighted]
            plotted = list(means)
            if adjusted_only:
                median, = right.plot(weeks, g[prefix + "median"], ":D", ms=3, lw=1.55,
                                     color="#00755a", markerfacecolor="white", label="指数・中央値（右）")
                handles.append(median)
                plotted.append(prefix + "median")
                if cohort:
                    _count_row(ax, weeks, g.cohort_count, "N")
                _count_row(ax, weeks, g.adjusted_count, "n", row=int(cohort))
            if relative:
                ax.axvline(0, color="#586576", lw=.8)
                ax.set_xlim(weeks[0]-.6, weeks[-1]+.6)
            high = max(1, g[plotted].max().max())
            low = min(0, g[plotted].min().min())
            # 凡例の余白は対数目盛でも描画上の高さで確保する。
            if high > 5 and low == 0:
                right.set_yscale("symlog", linthresh=1)
                caption.append("右軸は1超が対数目盛（数値は元の指数）")
            else:
                right.yaxis.set_major_locator(MaxNLocator(5))
            scale = right.yaxis.get_transform()
            a, b = scale.transform([low, high])
            right.set_ylim(low, scale.inverted().transform([b + .32 * (b - a)])[0])
            if right.get_yscale() == "symlog":
                # 軸のみ変換し、目盛りは 10^4 や 1e+04 ではなく 10,000 と表示。
                top = right.get_ylim()[1]
                ticks = [0, 1] + [10**k for k in range(1, int(np.log10(top)) + 1)]
                if high < 10:
                    ticks.insert(2, 5)
                right.set_yticks(ticks)
                right.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
            else:
                right.yaxis.set_major_formatter(StrMethodFormatter("{x:,.4g}"))
            handles.append(baseline)
            right.legend(handles=handles, loc="upper center", ncol=len(handles), handlelength=1.65,
                         fontsize=7.5, frameon=False, columnspacing=1.05, borderaxespad=.3)
            ax.set_title("    ".join(caption), loc="left", fontsize=10)
            if relative:
                ax.set_xticks(weeks[weeks % 2 == 0])
            else:
                ax.set_xticks(weeks[::max(1, (len(weeks)+11)//12)])
                ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
            for axis in (ax, right):
                axis.tick_params(labelsize=8)
                axis.spines["top"].set_visible(False)
            ax.grid(axis="y", alpha=.15)
    _finish(fig)
    return fig


def page_launch_rates(launch):
    """販売開始週にそろえた意思入れ率。分母は観測できた集約に限る。"""
    from matplotlib.ticker import PercentFormatter
    rows = rl.bu_list(launch)
    fig, axes = _grid(rows, "図1i　販売開始から何週目に意思入れが多いか",
        "条件を満たす単品の最早販売開始日を含む月曜始まりの週が0。負は販売開始前。棒の高さ＝意思入れあり集約数 ÷ n。n はその相対週に観測された全集約数（数量ゼロを含む）。端の週は分母に注意。",
        figsize=(18, 3.1 * len(rows) + 2))
    weeks = np.arange(launch.weeks_from_start.min(), launch.weeks_from_start.max()+1)
    for (i, j), ax in np.ndenumerate(axes):
        bu, season = rows[i], rl.SEASONS[j]
        g = launch[(launch.bu_name == bu) & (launch.yrssn == season)]
        if g.empty:
            _empty(ax)
            continue
        g = g.set_index("weeks_from_start").reindex(weeks)
        den = g.sls_sum_cnt
        up, down = g.up_count / den, g.down_count / den
        ax.axvspan(-.5, 3.5, color="#e6e9ee", zorder=0)
        ax.bar(weeks, up, color=UP_COLOR, label="上方（1.1以上）")
        ax.bar(weeks, down, bottom=up, color=DOWN_COLOR, label="下方（0.9以下）")
        _inside_key(ax, [Patch(color=UP_COLOR, label="上方（1.1以上）"),
                         Patch(color=DOWN_COLOR, label="下方（0.9以下）"),
                         Patch(color="#e6e9ee", label="初期4週（0〜3）")])
        ax.set_title(f"{bu}    {season}", loc="left", fontsize=10)
        ax.set_xlim(weeks[0]-.6, weeks[-1]+.6)
        ax.set_xticks(weeks[weeks % 2 == 0])
        ax.set_ylim(0, 1.23)
        ax.set_yticks(np.linspace(0, 1, 5))
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.tick_params(labelsize=8)
        ax.set_axisbelow(True)
        ax.grid(axis="y", alpha=.2)
        _count_row(ax, weeks, den, "n")
    _finish(fig)
    return fig
