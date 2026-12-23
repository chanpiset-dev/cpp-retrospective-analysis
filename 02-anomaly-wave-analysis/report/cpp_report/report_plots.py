"""②-i レポートの図（Matplotlib）。1関数＝1ページ（Figureを返す）。事業(bu_name) × シーズン(yrssn)で並べる。"""
import os
import textwrap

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
            pv = sub.pivot_table(index="category", columns="sales_week", values="ratio", observed=False).reindex(order)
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
        total_col, size_label = ("total_adjusted_plan_qty_sum", "週内の意思入れあり数量の最大") if qty else ("total_adjusted_count", "週内の最大意思入れあり数")
        head = f"色は平方根スケール。セルの数字は、その週の『意思入れあり』の{unit}のうち、各区分が占める割合（%）。列の合計が100%。"
    else:
        raise ValueError("denominator は 'all' または 'adjusted'")
    return page_week_heatmaps(
        frame, "index_band", order, f"図1{'e' if qty else 'd'} 週 × adjst_val区分：意思入れありのみ・{'計画数量' if qty else '集約数'}ベース（事業×シーズン別）", "YlOrRd",
        "意思入れあり=計画数量ゼロ、限定・売変、通常範囲(0.9<値<1.1)、同値3週以上連続のいずれにも当たらない週。色の上限は全パネル共通。",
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
            pv = sub.pivot_table(index="category", columns="sales_week", values="qty", aggfunc="sum", observed=False).reindex(order).fillna(0)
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
                      "棒は意思入れあり週数（集約×週）。青=下方（0.9以下）、橙=上方（1.1以上）。棒上の数字はその区分のadjst_valの中央値。"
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
            ax.set_ylim(0, max(1, cnt.max()) * 1.15)
            ax.set_xticks(range(len(bands)), bands, fontsize=7)
            ax.tick_params(axis="y", labelsize=6)
            ax.set_title(f"{bu} × {ssn}（意思入れあり {int(cnt.sum()):,} 週）", fontsize=8, loc="left")
    _finish(fig)
    return fig


def page_adjusted_weeks(weeks_dist):
    """図8: 意思入れあり集約の調整週数分布（シェア）。行=事業(+全事業)、列=シーズン。"""
    rows = _rows(weeks_dist)
    fig, axes = plt.subplots(1, len(rl.SEASONS), figsize=(A3_LANDSCAPE[0], max(5.0, 0.9 * len(rows) + 2.2)), squeeze=False)
    fig.suptitle("図8 意思入れあり集約の調整週数分布", fontsize=15, fontweight="bold", x=0.02, ha="left")
    fig.text(0.02, 0.92, "各行=意思入れありの集約を100%とした構成比。意思入れありが1週だけの集約（単発）と、合計5週以上の集約（連続性は問わない）を区別する。括弧内は意思入れあり集約数。",
             fontsize=9, color=MUTED, ha="left")
    colors = ["#f6d7b0", "#f0a868", "#e8743b", "#a8421a"]
    for ax, ssn in zip(axes[0], rl.SEASONS):
        sub = weeks_dist[weeks_dist.yrssn == ssn]
        pv = sub.pivot_table(index="bu_name", columns="adjusted_weeks_bucket", values="adjusted_count", aggfunc="sum")
        pv = pv.reindex(index=rows, columns=rl.WEEKS_BUCKETS).fillna(0)
        tot = pv.sum(axis=1)
        share = pv.div(tot.replace(0, np.nan), axis=0).fillna(0)
        left = np.zeros(len(rows))
        for col, color in zip(rl.WEEKS_BUCKETS, colors):
            ax.barh(range(len(rows)), share[col], left=left, color=color, label=col)
            for k, v in enumerate(share[col]):
                if v >= 0.06:
                    ax.text(left[k] + v / 2, k, f"{v * 100:.0f}%", ha="center", va="center", fontsize=7)
            left += share[col].to_numpy()
        ax.set_yticks(range(len(rows)), [f"{r} ({int(t):,})" for r, t in zip(rows, tot)], fontsize=8)
        ax.invert_yaxis()
        ax.set_xlim(0, 1)
        ax.xaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
        ax.set_title(ssn, fontsize=10, loc="left")
        ax.legend(fontsize=7, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.08), title="意思入れあり週数", title_fontsize=7)
    fig.text(0.02, 0.008, PRIORITY_NOTE + (" " + FOOTER_EXTRA if FOOTER_EXTRA else ""), fontsize=7, color=MUTED, ha="left")
    fig.tight_layout(rect=(0, 0.02, 1, 0.9))
    return fig


def page_dept_direction(summary):
    """図6b: 部門別に、意思入れありの集約の方向の内訳（上方のみ/下方のみ/両方）。全事業合算、部門コード順。"""
    fig, axes = plt.subplots(1, len(rl.SEASONS), figsize=A3_LANDSCAPE, squeeze=False)
    fig.suptitle("図6b 部門別の意思入れ方向（上方のみ／下方のみ／両方）", fontsize=15, fontweight="bold", x=0.02, ha="left")
    fig.text(0.02, 0.945, "各行=意思入れあり集約を100%とした構成比（全事業合算）。上方のみ=意思入れあり週がすべて上方、下方のみ=すべて下方、両方=上方・下方の意思入れあり週が両方ある。括弧内は意思入れあり集約数。",
             fontsize=9, color=MUTED, ha="left")
    parts = [("上方のみ", UP_COLOR), ("下方のみ", DOWN_COLOR), ("両方", "#8a8f98")]
    for ax, ssn in zip(axes[0], rl.SEASONS):
        d = summary[summary.yrssn == ssn].groupby("dept_cd_name")[["adjusted_count", "up_sls_sum_cnt", "down_sls_sum_cnt", "both_sls_sum_cnt"]].sum()
        d = d[d.adjusted_count > 0].sort_index()
        if d.empty:
            _empty(ax)
            continue
        share = pd.DataFrame({"上方のみ": d.up_sls_sum_cnt - d.both_sls_sum_cnt, "下方のみ": d.down_sls_sum_cnt - d.both_sls_sum_cnt,
                              "両方": d.both_sls_sum_cnt}).div(d.adjusted_count, axis=0)
        left = np.zeros(len(d))
        for name, color in parts:
            ax.barh(range(len(d)), share[name], left=left, color=color, label=name)
            for k, v in enumerate(share[name]):
                if v >= 0.08:
                    ax.text(left[k] + v / 2, k, f"{v * 100:.0f}%", ha="center", va="center", fontsize=6, color="white")
            left += share[name].to_numpy()
        ax.set_yticks(range(len(d)), [f"{n} ({int(c):,})" for n, c in zip(d.index, d.adjusted_count)], fontsize=6)
        ax.invert_yaxis()
        ax.set_xlim(0, 1)
        ax.xaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
        ax.set_title(ssn, fontsize=10, loc="left")
        ax.legend(fontsize=7, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.04))
    _finish(fig)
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
                  "距離別の意思入れ率＝意思入れあり（橙＝上方、青＝下方）÷同じ距離の全対象集約×週。"
                  "計画数量ゼロの週も分母に含む。"
                  f"横軸＝最寄りのピークとの差（週、負＝前）。灰色帯＝±{rl.PEAK_NEAR_WEEKS}週。")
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
            ax.set_ylim(0, max(0.05, float((up + down).max()) * 1.18))
            ax.yaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
            ax.tick_params(labelsize=6)
            ax.set_title(f"{bu} × {ssn}（近傍の意思入れ率 {rate_label}、分母 {int(nd):,} 集約×週）", fontsize=8, loc="left")
            if i == 0 and j == 0:
                ax.legend(fontsize=6, loc="upper right")
    _finish(fig)
    return fig


REASON_COLORS = {"限定・売変": "#8a6bbf", "通常範囲": "#b8c4d6", "同値3週以上連続": "#e0c46c", "意思入れあり": "#e8743b", "計画数量ゼロ": "#999999"}
REASON_COLS = {"限定・売変": "promo_week_cnt", "通常範囲": "normal_week_cnt", "同値3週以上連続": "flat_week_cnt",
               "意思入れあり": "adjusted_week_count", "計画数量ゼロ": "zero_week_cnt"}


def page_peak_offset_reason(peak_offset, span=8):
    """図4b: ピークからの距離別の判定区分の内訳（全週が分母、%の積み上げ）。"""
    rows = _rows(peak_offset)
    fig, axes = _grid(rows, "図4b ピーク周辺の判定区分の内訳（事業×シーズン別）",
                      "【分母=その距離の全週】積み上げ棒=判定区分の構成比（%）。分母は図4aと共通。紫は限定・売変、灰色の棒は計画数量ゼロ。"
                      f"灰色帯=ピーク近傍（±{rl.PEAK_NEAR_WEEKS}週）。")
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
            ax.set_ylim(0, 1)
            ax.yaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
            ax.tick_params(labelsize=6)
            ax.set_title(f"{bu} × {ssn}", fontsize=8, loc="left")
            if i == 0 and j == 0:
                ax.legend(fontsize=6, loc="lower right", ncol=2)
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
    fig.text(0.02, 1 - 0.55 / height, textwrap.fill("青=補正後計画数量（左軸、0始まり）、赤=adjst_val（右軸、0始まり、点線=1.0）。★=ピーク週、黄●=意思入れあり、紫◆=限定・売変。"
             f"灰色帯=ピーク近傍（±2週）。部門が重ならないよう部門ごとに上位を取る設定あり。adjst_valが{adjst_cap:g}を超える集約は、右軸の1超をlog表示（目盛は元の値）。", 80), fontsize=9, color=MUTED, ha="left", va="top")
    for ax in axes.ravel():
        ax.axis("off")
    for ax, (_, row) in zip(axes.ravel(), ids.iterrows()):
        ax.axis("on")
        d = sub[sub.sls_sum_id == row.sls_sum_id].sort_values("sales_week")
        near = d[d.is_near_peak]
        if not near.empty:
            ax.axvspan(near.sales_week.min() - pd.Timedelta(days=3), near.sales_week.max() + pd.Timedelta(days=3),
                       color="#e6e9ee", zorder=0)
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
            ticks = [t for t in (0, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000) if t <= amax]
            ax2.set_yticks(ticks, [f"{t:g}" for t in ticks])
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
    fig.subplots_adjust(bottom=0.12)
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
    """部門 × 事業。列=シーズンごとのパネル。セルは率と分母、分母が MIN_N 未満は灰色。"""
    fig, axes = plt.subplots(1, len(rl.SEASONS), figsize=A3_LANDSCAPE, squeeze=False)
    fig.suptitle(title, fontsize=15, fontweight="bold", x=0.02, ha="left")
    fig.text(0.02, 0.945, f"率 = {note}。括弧内は分母（集約数）。分母が小さいセルは率がぶれやすい。部門は部門コード順、色は0〜最大。", fontsize=9, color=MUTED, ha="left")
    for ax, ssn in zip(axes[0], rl.SEASONS):
        rate, _, den = _dept_matrix(summary, numerator, denominator, ssn)
        rate, den = rate.sort_index(), den.sort_index()
        if rate.empty:
            _empty(ax)
            continue
        arr = rate.to_numpy(dtype=float)
        vmax = max(0.01, np.nanmax(arr)) if not np.all(np.isnan(arr)) else 1
        ax.imshow(arr, cmap="YlOrRd", aspect="auto", vmin=0, vmax=vmax)
        for (r, c), v in np.ndenumerate(arr):
            if not np.isnan(v):
                ax.text(c, r, f"{v * 100:.0f}%\n({int(den.iloc[r, c])})", ha="center", va="center", fontsize=6, color=_txt(v, vmax))
        ax.set_xticks(range(len(rate.columns)), rate.columns)
        ax.set_yticks(range(len(rate.index)), rate.index, fontsize=6)
        ax.set_title(ssn, fontsize=10, loc="left")
    _finish(fig)
    return fig


def page_dept_weekly(dept_reason, min_sls_sum=MIN_N, business=None):
    """部門 × 週の意思入れ率（事業合算）。立ち上がり期に入りやすいかを部門別に見る。"""
    # 合算・各事業の表示対象セルから共通の上限を計算。
    combined = rl.dept_week_rates(dept_reason)
    individual = rl.dept_week_rates(dept_reason, by=("bu_cd", "yrssn", "dept_cd_name", "sales_week"))
    scale = pd.concat([combined, individual], ignore_index=True)
    data = dept_reason if business is None else dept_reason[dept_reason.bu_name == business]
    rates = rl.dept_week_rates(data)
    fig, axes = plt.subplots(len(rl.SEASONS), 1, figsize=A3_LANDSCAPE, squeeze=False)
    fig.suptitle(f"図7{'b' if business else 'a'} 部門 × 週の意思入れ率（{business or '全事業合算'}）", fontsize=15, fontweight="bold", x=0.02, ha="left")
    fig.text(0.02, 0.945, f"率 = その週の意思入れあり集約数 ÷ 全対象集約数。分母が{min_sls_sum}未満の週は空欄。色は全事業・両シーズン共通（0〜最大）。", fontsize=9, color=MUTED, ha="left")
    rates_ok = rates[rates.sls_sum_cnt >= min_sls_sum]
    vmax = max(0.01, float(scale.loc[scale.sls_sum_cnt >= min_sls_sum, "adjustment_rate"].max()))
    for ax, ssn in zip(axes[:, 0], rl.SEASONS):
        sub = rates_ok[rates_ok.yrssn == ssn]
        if sub.empty:
            _empty(ax)
            continue
        pv = sub.pivot(index="dept_cd_name", columns="sales_week", values="adjustment_rate")
        pv = pv.reindex(columns=sorted(rates.loc[rates.yrssn == ssn, "sales_week"].unique()))
        ax.imshow(pv.to_numpy(dtype=float), aspect="auto", cmap="YlOrRd", vmin=0, vmax=vmax)
        for (r, c), v in np.ndenumerate(pv.to_numpy(dtype=float)):
            if not np.isnan(v):
                ax.text(c, r, f"{v * 100:.0f}", ha="center", va="center", fontsize=5, color=_txt(v, vmax))
        ax.set_yticks(range(len(pv.index)), pv.index, fontsize=6)
        ax.set_xticks(range(len(pv.columns)), [f"{w:%m/%d}" for w in pv.columns], rotation=90, fontsize=6)
        ax.set_title(ssn, fontsize=10, loc="left")
    _finish(fig)
    return fig


def page_weekly_trend(weekly, *, adjusted_only=False):
    """同じ週・同じ対象の計画数量と指数を左右の軸で表示する。"""
    import matplotlib.dates as mdates
    from matplotlib.ticker import StrMethodFormatter, MaxNLocator

    prefix = "adjusted_" if adjusted_only else ""
    qty = "adjusted_plan_qty_sum" if adjusted_only else "sls_qty_sum"
    means = [prefix + "mean", prefix + "weighted"]
    scope = "図1h　その週に意思入れありの集約" if adjusted_only else "図1g　全集約"
    rows = rl.bu_list(weekly)
    fig, axes = _grid(rows, scope + "　｜　週別の計画数量と意思入れ指数",
                      "単純平均は各集約を等しく扱い、加重平均は補正後計画数量で重み付け。分母が0の平均は空白。灰色の水平線は指数1。縦軸はパネル別。指数は数量の補正倍率とは限らない。",
                      figsize=(17, 2.8 * len(rows) + 2))
    for j, season in enumerate(rl.SEASONS):
        part = weekly[weekly.yrssn == season]
        weeks = pd.date_range(part.sales_week.min(), part.sales_week.max(), freq="7D") if len(part) else []
        for i, bu in enumerate(rows):
            ax = axes[i, j]
            g = part[part.bu_name == bu].set_index("sales_week")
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
                caption.append(f"数量ピーク {peaks.index[0]:%m/%d}  {y.max():,.0f}" +
                               (f"（同率{len(peaks)}週）" if len(peaks) > 1 else ""))
            ax.set_ylim(0, max(1, y.max() * 1.32))
            ax.yaxis.set_major_locator(MaxNLocator(5))
            ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
            ax.tick_params(axis="y", colors=blue)
            right.axhline(1, color="#9ca3af", lw=.9, ls=":")
            simple, = right.plot(weeks, g[means[0]], "--s", ms=3, lw=1.35, color="#7846a0",
                                 label="指数・単純平均（右）")
            weighted, = right.plot(weeks, g[means[1]], "-o", ms=3, lw=1.45, color="#cf5509",
                                   label="指数・加重平均（右）")
            high = max(1, g[means].max().max())
            low = min(0, g[means].min().min())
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
            right.legend(handles=[volume, simple, weighted], loc="upper center", ncol=3,
                         fontsize=8, frameon=False, columnspacing=1.4, borderaxespad=.25)
            ax.set_title("    ".join(caption), loc="left", fontsize=10)
            ax.set_xticks(weeks[::max(1, (len(weeks)+11)//12)])
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
            for axis in (ax, right):
                axis.tick_params(labelsize=8)
                axis.spines["top"].set_visible(False)
            ax.grid(axis="y", alpha=.15)
    _finish(fig)
    return fig
