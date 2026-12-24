"""商品属性のPlotly図。"""

import pandas as pd
import plotly.graph_objects as go
from dashboard.logic.metrics import PERIODS
from plotly.colors import qualitative

from .charts import BLUE, COLORS, RED, TEAL

GOLD = "#ffd56b"


def pct(v):
    return "—" if pd.isna(v) else f"{v:.1%}"


def bubbles(g, scope, scale, departments, selected, ymax):
    fig = go.Figure()
    palette = COLORS + qualitative.Dark24
    colors = {dept: palette[i % len(palette)] for i, dept in enumerate(departments)}
    # 重なりのあるUTを前面に描き、凡例は部門ごとに一度だけ出す。
    shown = set()
    for (_, dept), rows in g.groupby([g.core_category.eq("UT"), "dept_cd_name"]):
        rows = rows.sort_values("plan_qty", ascending=False)
        custom = []
        borders = []
        for v in rows.itertuples():
            key = (v.yrssn, dept, v.core_category)
            borders.append(
                "#ffffff"
                if key == selected
                else GOLD
                if v.core_category == "UT"
                else "#cbd7e3"
            )
            custom.append(
                [
                    *key,
                    v.items,
                    v.adjusted_items,
                    v.adjusted,
                    v.weeks,
                    v.plan_qty,
                    pct(v.up_share),
                    pct(v.down_share),
                    scope,
                ]
            )
        fig.add_scatter(
            x=rows.item_rate,
            y=rows.week_rate,
            name=dept.split(":")[0],
            mode="markers",
            legendgroup=dept,
            showlegend=dept not in shown,
            customdata=custom,
            marker={
                "color": colors[dept],
                "size": rows.plan_qty.clip(lower=0),
                "sizemode": "area",
                "sizeref": 2 * scale / 48**2,
                "opacity": 0.82,
                "line": {
                    "color": borders,
                    "width": [3 if c in ("#ffffff", GOLD) else 0.7 for c in borders],
                },
            },
            hovertemplate="%{customdata[10]} ・ %{customdata[0]}<br>%{customdata[1]}<br><b>%{customdata[2]}</b><br>あり集約率 %{x:.1%}（%{customdata[4]} / %{customdata[3]}）<br>意思入れ率 %{y:.1%}（%{customdata[5]} / %{customdata[6]}）<br>計画数量 %{customdata[7]:,.1f}<br>上方 %{customdata[8]}　下方 %{customdata[9]}<extra></extra>",
        )
        shown.add(dept)
    if len(g):
        fig.add_vline(
            x=g.adjusted_items.sum() / g["items"].sum(),
            line_dash="dash",
            line_color="#a4b5cb",
            line_width=1,
            layer="below",
        )
        fig.add_hline(
            y=g.adjusted.sum() / g.weeks.sum(),
            line_dash="dash",
            line_color="#a4b5cb",
            line_width=1,
            layer="below",
        )
    ut = g[g.core_category.eq("UT")].sort_values("week_rate")
    for i, v in enumerate(ut.itertuples()):
        fig.add_annotation(
            x=v.item_rate,
            y=v.week_rate,
            ax=1.21,
            ay=ymax * (i + 1) / (len(ut) + 1),
            axref="x",
            ayref="y",
            text=v.dept_cd_name.split(":")[0] + " UT",
            font_color=GOLD,
            bgcolor="#162333",
            borderpad=2,
            arrowcolor=GOLD,
            arrowwidth=1,
            arrowhead=0,
            captureevents=False,
        )
    if ut.empty:
        fig.add_annotation(
            x=0.04,
            y=0.96,
            xref="paper",
            yref="paper",
            text="UT：対象なし" if len(g) else "対象なし",
            showarrow=False,
            font_color=GOLD,
        )
    fig.update_xaxes(
        title="意思入れあり集約率",
        range=[-0.1, 1.36],
        tickformat=".0%",
        tickvals=[0, 0.2, 0.4, 0.6, 0.8, 1],
        zeroline=False,
    )
    fig.update_yaxes(
        title="意思入れ率",
        range=[-ymax * 0.11, ymax * 1.12],
        tickvals=[ymax * i / 5 for i in range(6)],
        tickformat=".1%",
        zeroline=False,
    )
    fig.update_layout(
        legend={"font_size": 11, "itemsizing": "constant"},
        clickmode="event+select",
        hovermode="closest",
    )
    return fig


def period_fig(d):
    fig = go.Figure()
    d = d.set_index("period_id").reindex(range(3))
    for key, title, color, num, den in [
        ("week_rate", "意思入れ率", BLUE, "adjusted", "weeks"),
        ("up_share", "上方割合", TEAL, "up_n", "adjusted"),
    ]:
        fig.add_bar(
            x=list(PERIODS),
            y=d[key],
            name=title,
            marker_color=color,
            text=[pct(v) for v in d[key]],
            textposition="outside",
            customdata=d[[num, den]],
            hovertemplate="%{x}　%{y:.1%}<br>%{customdata[0]} / %{customdata[1]} 集約×週<extra>%{fullData.name}</extra>",
        )
    fig.update_yaxes(tickformat=".0%", range=[0, 1.18])
    return fig


def gap_fig(g):
    fig = go.Figure()
    if g.gap_pt.notna().any():
        fig.add_bar(
            x=g.gap_pt,
            y=g.core_category,
            orientation="h",
            marker_color=[
                GOLD if c == "UT" else TEAL if pd.notna(v) and v >= 0 else RED
                for c, v in zip(g.core_category, g.gap_pt)
            ],
            text=[f"{v:+.1f}" if pd.notna(v) else "" for v in g.gap_pt],
            textposition="outside",
            customdata=g[
                ["target_rate", "other_rate", "comparable_bu", "comparable_weeks"]
            ],
            hovertemplate="%{y}　%{x:+.2f} pt<br>対象 %{customdata[0]:.1%} ／ 他 %{customdata[1]:.1%}<br>比較可能 %{customdata[2]}事業 ・ %{customdata[3]} 集約×週<extra></extra>",
        )
    for r in g[g.gap_pt.isna()].itertuples():
        fig.add_annotation(y=r.core_category, x=0, text="比較対象なし", showarrow=False)
    extent = max(1, g.gap_pt.abs().fillna(0).max() * 1.55)
    fig.update_xaxes(range=[-extent, extent], ticksuffix=" pt", zerolinecolor="#a4b5cb")
    fig.update_yaxes(
        type="category", categoryorder="array", categoryarray=list(g.core_category)
    )
    return fig


def department_fig(d):
    z = d.pivot(index="dept_cd_name", columns="bu_name", values="item_rate")
    counts = d.assign(
        n=d.adjusted_items.astype(str) + " / " + d["items"].astype(str)
    ).pivot(index="dept_cd_name", columns="bu_name", values="n")
    return go.Figure(
        go.Heatmap(
            x=z.columns,
            y=z.index,
            z=z.values,
            customdata=counts.values,
            zmin=0,
            zmax=1,
            texttemplate="%{z:.1%}",
            hoverongaps=False,
            xgap=2,
            ygap=2,
            hovertemplate="%{x} ・ %{y}<br>%{z:.1%}（%{customdata} 集約）<extra></extra>",
            colorscale=[[0, "#24344a"], [1, "#378bbc"]],
            showscale=False,
        )
    )
