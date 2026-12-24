"""図12。部門とコアカテゴリの組を比較し、率は件数から再計算する。"""

from itertools import zip_longest

import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter

from . import heatmap_style as hm, report_logic as rl, report_plots as rp

KEY = ["dept_cd_name", "core_category"]
COUNTS = ["items", "adjusted_items", "weeks", "adjusted", "up_n", "down_n", "plan_qty"]
PERIODS = ["全期間", "初期4週", "ピーク±2週"]


def ratio(a, b):
    return a / b.where(b > 0)


def aggregate(raw, dims):
    d = raw.groupby(dims, dropna=False, as_index=False)[COUNTS].sum()
    d["item_rate"] = ratio(d.adjusted_items, d["items"])
    d["week_rate"] = ratio(d.adjusted, d.weeks)
    d["up_share"] = ratio(d.up_n, d.adjusted)
    return d


def details(raw):
    dims = ["bu_cd", "bu_name", "yrssn", "period_id", "dept_cd_name"]
    d = aggregate(raw, dims + ["core_category"])
    peers = d.groupby(dims, dropna=False)[COUNTS].transform("sum") - d[COUNTS]
    for col in ["items", "weeks", "adjusted"]:
        d["peer_" + col] = peers[col]
    d["peer_rate"] = ratio(d.peer_adjusted, d.peer_weeks)
    d["gap_pt"] = 100 * (d.week_rate - d.peer_rate)
    d["period"] = d.period_id.map(dict(enumerate(PERIODS)))
    return d


def select(d, minimum, limit, focus):
    """各季の上位・下位・数量・事業間差から交互に抽出。"""
    if minimum < 1 or limit < 1:
        raise ValueError("最小集約数と表示上限は1以上")
    full = d[d.period_id == 0]
    total = aggregate(full, ["yrssn"] + KEY)
    valid = total[total["items"] >= minimum]
    chosen = list(
        dict.fromkeys(
            (dep, cat)
            for cat in focus
            for dep in sorted(full.loc[full.core_category == cat, "dept_cd_name"].unique())
        )
    )
    queues = []
    for season in rl.SEASONS:
        g = valid[valid.yrssn == season].set_index(KEY)
        bu = full[(full.yrssn == season) & (full["items"] >= minimum)]
        rates = bu.groupby(KEY).week_rate
        spread = (rates.max() - rates.min())[rates.count() >= 2]
        for values in [g.item_rate, -g.item_rate, g.plan_qty, spread]:
            queues.append(values.sort_values(ascending=False, kind="stable").index.tolist())
    for row in zip_longest(*queues):
        for key in row:
            if len(chosen) >= limit:
                return chosen
            if key and key not in chosen:
                chosen.append(key)
    return chosen


def label(key):
    dep, cat = key
    return f"{str(dep).split(':')[0]}  {cat}"


def page(letter, title, note, height):
    fig, axes = plt.subplots(1, 2, figsize=(16.5, height))
    fig.text(0.025, 1 - 0.34 / height, f"図12{letter}　{title}", fontsize=16, weight="bold")
    fig.text(0.025, 1 - 0.65 / height, note, fontsize=10)
    fig.text(0.02, 0.1 / height, rp.PRIORITY_NOTE + " " + rp.FOOTER_EXTRA, fontsize=7, color=rp.MUTED)
    fig.subplots_adjust(left=0.15, right=0.97, top=1 - 1.18 / height, bottom=0.72 / height, wspace=0.48)
    for ax, season in zip(axes, rl.SEASONS):
        ax.set_title(season, weight="bold")
    return fig, axes


def empty(ax):
    ax.text(0.5, 0.5, "該当なし", transform=ax.transAxes, ha="center")
    ax.set_axis_off()


def _focus_labels(ax, g, focus, ymax, scale):
    """注目対象を各季の全行から拾い、率が同じ点にも部門別の引き出し線を付ける。"""
    keys = [key for key in g.index if key[1] in focus]
    missing = [cat for cat in dict.fromkeys(focus) if not any(k[1] == cat for k in keys)]
    if missing:
        ax.text(.02, .98, "・".join(missing) + "：対象なし", transform=ax.transAxes,
                va="top", fontsize=9, color="#515b66", backgroundcolor="white", zorder=6)

    # 右欄のラベルは点の高さ順。下端から間隔を確保し、上端からのはみ出しも防ぐ。
    keys.sort(key=lambda k: (g.at[k, "week_rate"], k))
    step = min(.075, .92 / max(1, len(keys)))
    previous = -1
    for i, key in enumerate(keys):
        x, y = g.at[key, "item_rate"], g.at[key, "week_rate"]
        target = (y / ymax + .04) / 1.13
        ceiling = .96 - (len(keys) - i - 1) * step
        level = min(ceiling, max(.04, target, previous + step))
        previous = level
        # 外枠は別レイヤー。計画数量に比例する元の面積を変更しない。
        size = 900 * max(0, g.at[key, "plan_qty"]) / scale
        ax.scatter([x], [y], s=max(size, 36), facecolors="none", edgecolors="#151a20",
                   linewidths=1.4, zorder=4)
        ax.annotate(label(key), (x, y), xytext=(1.035, level), textcoords="axes fraction",
                    ha="left", va="center", weight="bold", fontsize=9, zorder=5,
                    arrowprops=dict(arrowstyle="-", color="#374151", lw=.85, shrinkB=2),
                    bbox=dict(boxstyle="round,pad=.2", fc="#fff4c9", ec="#ad892c", lw=.6))



def overview(full, chosen, focus, scope="全事業合算", reference=None, bubble_scale="business"):
    if reference is None:
        scale_note = "全事業合算の両季共通"
    elif bubble_scale == "business":
        scale_note = "事業内で両季共通・事業間の面積比較不可"
    else:
        scale_note = "全事業・両季共通"
    counts = full[full.core_category.isin(focus)].groupby("yrssn").size()
    height = max(8, 2.5 + .36 * max(counts, default=0))
    fig, axes = page(
        "a",
        f"全コアカテゴリの広がりと頻度　{scope}",
        f"1点＝部門×コアカテゴリ。面積は計画数量に比例（{scale_note}）。破線は各季の全体率。黒枠・黄色ラベルは注目カテゴリ（部門別）。",
        height,
    )
    reference = full if reference is None else reference
    depts = sorted(reference.dept_cd_name.unique())
    colors = dict(zip(depts, plt.cm.turbo(np.linspace(0.05, 0.95, len(depts)))))
    ymax = min(1, max(0.1, np.ceil(reference.week_rate.max() * 10) / 10))
    # 軸・部門色は全事業共通。面積の基準だけを切り替え、季別分割前に決める。
    size_data = full if bubble_scale == "business" else reference
    scale = max(1, size_data.plan_qty.max())
    gutter = max((len(label(k)) for k in full[KEY].itertuples(index=False, name=None)
                  if k[1] in focus), default=0)
    margin = .04 + min(gutter, 10) * .008
    fig.set_figwidth(16.5 + max(0, gutter - 10) * .28)
    fig.subplots_adjust(left=.07, right=1-margin, wspace=.22 + 3*margin, bottom=1.84/height)
    for ax, season in zip(axes, rl.SEASONS):
        g = full[full.yrssn == season].set_index(KEY)
        if g.empty:
            _focus_labels(ax, g, focus, ymax, scale)
            empty(ax)
            continue
        ax.axvline(g.adjusted_items.sum() / g["items"].sum(), ls="--", color=".55")
        ax.axhline(g.adjusted.sum() / g.weeks.sum(), ls="--", color=".55")
        ax.scatter(
            g.item_rate,
            g.week_rate,
            s=900 * g.plan_qty.clip(lower=0) / scale,
            c=[colors[k[0]] for k in g.index],
            alpha=0.68,
            edgecolors="white",
        )
        _focus_labels(ax, g, focus, ymax, scale)
        # 注目ラベルは右欄、通常ラベルはプロット内。重なり判定と件数枠を分ける。
        occupied = []
        for key in chosen.get(season, []) if isinstance(chosen, dict) else chosen:
            if key[1] in focus or key not in g.index or len(occupied) >= 5:
                continue
            x, y = g.loc[key, ["item_rate", "week_rate"]]
            if any(abs(x - u) < 0.24 and abs(y - v) < 0.065 * ymax for u, v in occupied):
                continue
            ax.annotate(
                label(key),
                (x, y),
                xytext=(-5 if x > 0.7 else 5, 5),
                textcoords="offset points",
                ha="right" if x > 0.7 else "left",
                fontsize=8,
            )
            occupied.append((x, y))
        ax.set(
            xlim=(-0.04, 1.04),
            ylim=(-0.04 * ymax, 1.09 * ymax),
            xlabel="1週以上意思入れありの集約率",
            ylabel="意思入れ率（集約×週）",
        )
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_formatter(PercentFormatter(1))
    handles = [
        plt.Line2D([], [], marker="o", ls="", color=c, label=str(k).split(":")[0])
        for k, c in colors.items()
    ]
    fig.legend(
        handles=handles,
        title="部門",
        loc="lower center",
        bbox_to_anchor=(0.5, 0.04),
        ncol=min(14, len(handles)),
        fontsize=8,
        frameon=False,
    )
    return fig


def ranking(full, minimum, top, scope="全事業合算"):
    eligible = full[full["items"] >= minimum]
    rows = min(2 * top, max(eligible.groupby("yrssn").size(), default=0))
    slots = max(4, rows)
    fig, axes = page(
        "b",
        f"意思入れあり集約率の上位・下位　{scope}",
        f"{scope}で対象{minimum}集約以上。各季の上位・下位を最大{top}件ずつ表示（重複なし）。括弧内はあり集約数／対象集約数。少数集約の率は参考値。",
        2.4 + 0.29 * slots,
    )
    for ax, season in zip(axes, rl.SEASONS):
        g = eligible[eligible.yrssn == season].set_index(KEY)
        g = g.sort_values("item_rate", ascending=False, kind="stable")
        if g.empty:
            empty(ax)
            continue
        n = min(top, (len(g) + 1) // 2)
        g = pd.concat([g.head(n), g.iloc[n:].tail(top)])
        y = np.arange(len(g)) + 0.55 * (np.arange(len(g)) >= n)
        bars = ax.barh(y, g.item_rate, color=["#185e88"] * n + ["#7abfb4"] * (len(g) - n))
        ax.bar_label(
            bars,
            labels=[
                f" {r.item_rate:.1%} ({r.adjusted_items:.0f}/{r.items:.0f})" for r in g.itertuples()
            ],
            fontsize=8,
        )
        ax.set_yticks(y, [label(k) for k in g.index], fontsize=8)
        ax.set_xlim(0, 1.35)
        ax.set_xticks(np.arange(0, 1.01, 0.25))
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        ax.set_ylim(slots + 0.15, -0.5)
        ax.legend(
            handles=[
                plt.Rectangle((0, 0), 1, 1, color=c, label=l)
                for c, l in [("#185e88", "上位"), ("#7abfb4", "下位")]
            ],
            loc="lower right",
            fontsize=8,
        )
    return fig


def matrix(d, chosen, minimum, by_business, business=None):
    if by_business:
        cols = rl.bu_list(d)
        title = "事業別の意思入れあり集約率"
        note = "全期間に1週以上意思入れありの集約数 ÷ 対象集約数。括弧内は対象集約数。"
    else:
        cols = [s + "\n" + v for s in PERIODS for v in ["意思入れ率", "上方割合"]]
        if business is not None:
            d = d[d.bu_name == business]
        title = f"時期別の意思入れ率と上方割合　{business or '全事業合算'}"
        note = "分母は順に対象集約×週、意思入れあり集約×週（括弧内）。上方は指数1.1以上。初期とピークは重複し得る。"
    fig, axes = page(
        "c" if by_business else "d",
        title,
        note + f" * は対象{minimum}集約未満。",
        max(5, 0.4 * len(chosen) + 2.2),
    )
    hm.missing_key(fig)
    fig.subplots_adjust(bottom=1.12 / fig.get_figheight())
    for ax, season in zip(axes, rl.SEASONS):
        if not chosen:
            empty(ax)
            continue
        g = d[d.yrssn == season]
        if by_business:
            g = g[g.period_id == 0].set_index(KEY + ["bu_name"])
        else:
            g = aggregate(g, KEY + ["period_id"]).set_index(KEY + ["period_id"])
        values = np.full((len(chosen), len(cols)), np.nan)
        for i, key in enumerate(chosen):
            for j, col in enumerate(cols):
                idx = (*key, col if by_business else j // 2)
                if idx not in g.index:
                    continue
                r = g.loc[idx]
                val, den = (
                    (r.item_rate, r["items"])
                    if by_business
                    else ((r.week_rate, r.weeks) if j % 2 == 0 else (r.up_share, r.adjusted))
                )
                if pd.notna(val):
                    values[i, j] = val
                    star = "*" if r["items"] < minimum else ""
                    ax.text(
                        j,
                        i,
                        f"{val:.0%}{star}\n({den:.0f})",
                        ha="center",
                        va="center",
                        color=hm.text_color(val),
                        fontsize=8,
                    )
        im = hm.draw_rate(ax, values)
        ax.set_xticks(range(len(cols)), cols, fontsize=8)
        ax.set_yticks(range(len(chosen)), list(map(label, chosen)), fontsize=8)
    if chosen:
        fig.colorbar(
            im,
            cax=fig.add_axes([0.41, 0.53 / fig.get_figheight(), 0.24, 0.09 / fig.get_figheight()]),
            orientation="horizontal",
            format=PercentFormatter(1),
        ).ax.tick_params(labelsize=7)
    return fig


def comparison(d, chosen, minimum, business=None):
    note = "全期間。対象－他カテゴリ（ポイント）。比較可能な事業のみ、対象の集約×週数で両率を加重平均。括弧内は対象集約数／比較できた事業数。"
    if business is not None:
        d = d[d.bu_name == business]
        note = "全期間。対象－同部門の他カテゴリ合算（ポイント）。括弧内は対象集約数／他カテゴリの集約数。"
    fig, axes = page(
        "e",
        f"同じ事業・部門の他カテゴリとの意思入れ率の差　{business or '全事業合算'}",
        note,
        max(5, 0.33 * len(chosen) + 2),
    )
    extent = 0
    for ax, season in zip(axes, rl.SEASONS):
        g = d[(d.yrssn == season) & (d.period_id == 0) & d.gap_pt.notna()]
        present = set(d.loc[(d.yrssn == season) & (d.period_id == 0), KEY].itertuples(index=False, name=None))
        stats = (
            g.assign(weighted=g.gap_pt * g.weeks)
            .groupby(KEY)
            .agg(
                total=("weighted", "sum"),
                weeks=("weeks", "sum"),
                n=("items", "sum"),
                comparison_n=("bu_cd", "size") if business is None else ("peer_items", "sum"),
            )
        )
        if not chosen:
            empty(ax)
            continue
        ax.axvline(0, color=".5", lw=1)
        for i, key in enumerate(chosen):
            if key not in stats.index:
                ax.text(
                    0, i, "比較対象なし" if key in present else "対象なし", ha="center", va="center", fontsize=8, backgroundcolor="white"
                )
                continue
            r = stats.loc[key]
            gap = r.total / r.weeks
            ax.barh(i, gap, color="#25678b", height=0.62)
            extent = max(extent, abs(gap))
            suffix = "*" if r.n < minimum else ""
            ax.annotate(
                f"{gap:+.1f} ({r.n:.0f}/{r.comparison_n:.0f}){suffix}",
                (gap, i),
                xytext=(-3 if gap < 0 else 3, 0),
                textcoords="offset points",
                va="center",
                ha="right" if gap < 0 else "left",
                fontsize=8,
            )
        ax.set_yticks(range(len(chosen)), list(map(label, chosen)), fontsize=8)
        ax.set(ylim=(len(chosen) - 0.5, -0.5), xlabel=f"差（ポイント）　* 対象{minimum}集約未満")
    bound = max(5, np.ceil(extent * 1.65))
    for ax in axes:
        ax.set_xlim(-bound, bound)
    return fig


def build(raw, minimum=5, top=10, limit=20, focus=("UT",), *, show_all=False, per_page=30, split_business=False,
          split_overview=False, split_ranking=False, split_comparison=False, bubble_scale="business",
          minimum_by_bu=1):
    if type(minimum_by_bu) is not int or minimum_by_bu < 1:
        raise ValueError("CORE_CAT_MIN_N_BY_BU は1以上の整数を指定してください")
    if bubble_scale not in ("business", "global"):
        raise ValueError("CORE_CAT_BUBBLE_SCALE は business または global を指定してください")
    if top < 1:
        raise ValueError("ランキング件数は1以上")
    if type(per_page) is not int or per_page < 1:
        raise ValueError("CORE_CAT_PER_PAGE は1以上の整数を指定してください")
    d = details(raw)
    selected = select(d, minimum, limit, focus)
    if show_all:
        priority = {cat: i for i, cat in enumerate(focus)}
        chosen = sorted(set(d[KEY].itertuples(index=False, name=None)),
                        key=lambda k: (priority.get(k[1], len(focus)), *k))
    else:
        chosen = selected
    d["focus"] = d.core_category.isin(focus)
    d["display_order"] = (
        pd.MultiIndex.from_frame(d[KEY]).map({k: i + 1 for i, k in enumerate(chosen)}).astype("Int64")
    )
    full = aggregate(d[d.period_id == 0], ["yrssn"] + KEY)
    d["display_page"] = (d.display_order - 1) // per_page + 1
    def regular_labels(data):
        # 注目対象が表示上限を使い切っても、各季から通常候補を選ぶ。
        regular = data[~data.core_category.isin(focus)]
        return {ssn: select(part, minimum, limit, ()) for ssn, part in regular.groupby("yrssn")}

    figures = [overview(full, regular_labels(d), focus)]
    businesses = rl.bu_list(d)
    by_bu = d[d.period_id == 0]
    if split_overview:
        for bu in businesses:
            part = by_bu[by_bu.bu_name == bu]
            labels = regular_labels(part)
            figures.append(overview(part, labels, focus, bu, reference=by_bu, bubble_scale=bubble_scale))
    figures.append(ranking(full, minimum, top))
    if split_ranking:
        for bu in businesses:
            figures.append(ranking(by_bu[by_bu.bu_name == bu], minimum_by_bu, top, bu))
    chunks = [chosen[i:i + per_page] for i in range(0, len(chosen), per_page)] or [[]]
    def render(draw):
        group = []
        for number, keys in enumerate(chunks, 1):
            fig = draw(keys)
            if len(chunks) > 1:
                title = fig.texts[0]
                title.set_text(f"{title.get_text()}（{number}/{len(chunks)}）")
            group.append(fig)
        figures.extend(group)
        return group

    render(lambda keys: matrix(d, keys, minimum, True))
    render(lambda keys: matrix(d, keys, minimum, False))
    if split_business:
        for bu in rl.bu_list(d):
            render(lambda keys, bu=bu: matrix(d, keys, minimum, False, business=bu))
    group = render(lambda keys: comparison(d, keys, minimum))
    if split_comparison:
        for bu in businesses:
            group.extend(render(lambda keys, bu=bu: comparison(d, keys, minimum, bu)))
    # 図12eではページをまたいでも棒の長さが比較できるようにする。
    bound = max(fig.axes[0].get_xlim()[1] for fig in group)
    for fig in group:
        for ax in fig.axes:
            ax.set_xlim(-bound, bound)
    return d, figures
