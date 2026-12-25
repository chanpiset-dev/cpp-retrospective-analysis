"""画面⑤。色の意味と分母はPNGでも読めるようにする。"""

from html import escape

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dashboard.data_logic import ITEM
from dashboard.logic.classification import FLAT, NORMAL, PROMO, ZERO
from dashboard.logic.pattern_rules import DIRECTIONS

from .charts import BLUE, RED, TEAL, draw


def plot(fig, key, title, context, height=370):
    draw(
        fig,
        "pat_" + key,
        escape(title)
        + "<br><span style='font-size:12px;color:#b8c6d8'>"
        + escape(context).replace("\n", "<br>")
        + "</span>",
        height,
        top_margin=95 + 20 * context.count("\n"),
    )


def heat(m, fmt=".2f", scale="Blues", mid=None):
    fig = go.Figure(
        go.Heatmap(
            x=list(m.columns),
            y=list(m.index),
            z=m.to_numpy(dtype=float, na_value=np.nan),
            colorscale=scale,
            zmid=mid,
            texttemplate="%{z:" + fmt + "}",
            hoverongaps=False,
            hovertemplate="%{y} ・ %{x}<br>%{z:" + fmt + "}<extra></extra>",
            xgap=2,
            ygap=2,
            showscale=False,
        )
    )
    fig.update_yaxes(autorange="reversed", type="category")
    fig.update_xaxes(type="category")
    return fig


def matrix(d, metric):
    keys = ["launch_direction", "peak_direction"]
    g = d.groupby(keys, observed=True)
    val = g.size()
    if metric == "構成比":
        val = val / len(d)
    if metric == "計画数量シェア":
        val = g.plan_qty.sum() / d.plan_qty.sum()
    return val.unstack().reindex(index=DIRECTIONS, columns=DIRECTIONS).fillna(0)


def weekly_map(target, items, peak):
    # 同率ピークは最寄りピークごとに別行にして、相対週の重複による消失を防ぐ。
    order = items.sort_values(["group", "week_rate"], ascending=[True, False])[
        ITEM + ["group"]
    ]
    w = order.merge(target, on=ITEM, validate="one_to_many")
    w["offset"] = w.weeks_from_peak if peak else w.weeks_from_start
    w["label"] = (
        w.group + " ｜ " + w.bu_name + " " + w.yrssn + " " + w.sls_sum_id.astype(str)
    )
    if peak:
        w["label"] += " @" + (
            w.sales_week - pd.to_timedelta(w.offset.astype(int) * 7, unit="D")
        ).dt.strftime("%Y-%m-%d")
    w["kind"] = w.reason_scenario.mask(w.up, "上方").mask(w.down, "下方")
    palette = {
        "上方": TEAL,
        "下方": RED,
        PROMO: "#e4bc70",
        FLAT: "#a38bd6",
        NORMAL: "#425977",
        ZERO: "#26354a",
    }
    w["code"] = w.kind.map(dict(zip(palette, range(len(palette)))))
    m = w.pivot(index="label", columns="offset", values="code").reindex(
        w.label.unique()
    )
    m = m.reindex(columns=range(int(m.columns.min()), int(m.columns.max()) + 1))
    scale = [[j / 6, c] for i, c in enumerate(palette.values()) for j in [i, i + 1]]
    fig = go.Figure(
        go.Heatmap(
            z=m.to_numpy(),
            x=list(m.columns),
            y=list(m.index),
            zmin=-0.5,
            zmax=5.5,
            text=m.replace(dict(enumerate(palette))).to_numpy(),
            colorscale=scale,
            showscale=False,
            hoverongaps=False,
            hovertemplate="%{y}<br>相対週 %{x} ｜ %{text}<extra></extra>",
        )
    )
    fig.update_yaxes(
        autorange="reversed",
        showticklabels=len(m) <= 16,
        title="販売集約",
        type="category",
    )
    fig.update_xaxes(title="相対週（基準週＝0）")
    fig.add_vline(x=0, line_dash="dot", line_color="white")
    return fig, palette, w


def priority(p):
    fig = go.Figure()
    for flag, name, color in [(True, "優先調査候補", TEAL), (False, "比較対象", BLUE)]:
        d = p.loc[p.frontier.eq(flag).fillna(False)]
        if d.empty:
            continue
        fig.add_scatter(
            x=d.week_rate,
            y=d.affected_share,
            mode="markers+text",
            name=name,
            text=d.group,
            textposition="top center",
            cliponaxis=False,
            marker={
                "size": d.plan_share,
                "sizemode": "area",
                "sizeref": 2 * p.plan_share.max() / 52**2,
                "color": color,
                "line_width": 2,
                "line_color": color,
            },
            customdata=d[["plan_share", "median_abs_gap", "median_run"]].to_numpy(),
            hovertemplate="%{text}<br>頻度 %{x:.1%} ｜ 広がり %{y:.1%}<br>数量シェア %{customdata[0]:.1%}<br>指数乖離 %{customdata[1]:.2f} ｜ 連続 %{customdata[2]}週<extra></extra>",
        )
    fig.update_xaxes(title="意思入れ率", tickformat=".0%")
    fig.update_yaxes(title="あり集約数 ÷ 選択全件", tickformat=".0%")
    return fig
