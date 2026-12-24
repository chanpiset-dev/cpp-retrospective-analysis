"""Plotly 図表。比率は描画時だけパーセント表示にする。"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dashboard.logic.metrics import PERIODS

BLUE, TEAL, RED, PURPLE = "#73b6f4", "#52c5b2", "#df919f", "#b4a1e5"
COLORS = [BLUE, PURPLE, "#e4bc70", TEAL, RED]
PANEL = "#1c293c"


def draw(fig, key, title, height=310, *, top_margin=80, **options):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor=PANEL,
        plot_bgcolor=PANEL,
        title={"text": title, "x": 0.035, "y": 0.95, "font_size": 16},
        font={"color": "#edf3fb", "size": 13},
        height=height,
        margin={"l": 18, "r": 26, "t": top_margin, "b": 24},
        legend={
            "orientation": "h",
            "traceorder": "normal",
            "y": 1.01,
            "yanchor": "bottom",
        },
        hoverlabel={"bgcolor": PANEL, "font_color": "#edf3fb"},
    )
    fig.update_yaxes(gridcolor="#34445a", automargin=True)
    fig.update_xaxes(automargin=True)
    return st.plotly_chart(
        fig,
        key=key,
        theme=None,
        **options,
        width="stretch",
        config={
            "displaylogo": False,
            "displayModeBar": True,
            "modeBarButtonsToRemove": [
                "select2d",
                "lasso2d",
                "zoom2d",
                "pan2d",
                "zoomIn2d",
                "zoomOut2d",
                "autoScale2d",
                "resetScale2d",
            ],
            "toImageButtonOptions": {
                "format": "png",
                "filename": "cpp_" + key,
                "scale": 2,
            },
        },
    )


def timing(d):
    freq = go.Figure()
    direction = go.Figure()
    for i, (season, g) in enumerate(d.groupby("yrssn")):
        freq.add_bar(
            name=season,
            x=list(PERIODS),
            y=g.week_rate,
            marker_color=COLORS[i % len(COLORS)],
            text=[f"{v:.1%}" if pd.notna(v) else "—" for v in g.week_rate],
            textposition="outside",
            customdata=g[["adjusted", "weeks", "item_rate", "median_idx"]],
            hovertemplate="%{x}　%{y:.1%}<br>あり %{customdata[0]:,} / %{customdata[1]:,} 集約×週<br>あり集約率 %{customdata[2]:.1%}<br>指数中央値 %{customdata[3]:.2f}<extra>%{fullData.name}</extra>",
        )
    freq.update_yaxes(
        tickformat=".1%",
        rangemode="tozero",
        range=[0, max(0.01, d.week_rate.max() * 1.32)],
    )
    freq.update_layout(bargap=0.3, bargroupgap=0.1)
    labels = [f"{s}　{PERIODS[p]}" for s, p in zip(d.yrssn, d.period_id)]
    for label, col, n, color in [
        ("上方", "up_share", "up_n", TEAL),
        ("下方", "down_share", "down_n", RED),
    ]:
        direction.add_bar(
            name=label,
            x=d[col],
            y=labels,
            orientation="h",
            marker_color=color,
            text=[f"{v:.1%}" if pd.notna(v) and v >= 0.15 else "" for v in d[col]],
            textposition="inside",
            insidetextanchor="middle",
            textfont_color="#111b2c",
            customdata=d[[n, "adjusted"]],
            hovertemplate="%{y}　%{x:.1%}<br>%{customdata[0]:,} / %{customdata[1]:,} 集約×週<extra>%{fullData.name}</extra>",
        )
    for label, n in zip(labels, d.adjusted):
        if not n:
            direction.add_annotation(x=0.5, y=label, text="算出不可", showarrow=False)
    direction.update_layout(barmode="stack", bargap=0.25)
    direction.update_yaxes(autorange="reversed")
    direction.update_xaxes(range=[0, 1], tickformat=".0%")
    return freq, direction


def heatmap(d, col):
    numerator, denominator = {
        "item_rate": ("adjusted_items", "items"),
        "week_rate": ("adjusted", "weeks"),
        "near_item_rate": ("near_items", "items"),
        "plan_share": ("adjusted_plan_qty", "plan_qty"),
    }[col]

    def matrix(name):
        return d.pivot(index="bu_name", columns="yrssn", values=name).reindex(
            d.bu_name.unique()
        )

    z = matrix(col)
    a, b = matrix(numerator), matrix(denominator)
    text = [[f"{v:.1%}" if pd.notna(v) else "—" for v in row] for row in z.values]
    hover = [
        [
            f"{u:,.1f} / {v:,.1f}" if col == "plan_share" else f"{u:,.0f} / {v:,.0f}"
            for u, v in zip(r, s)
        ]
        for r, s in zip(a.values, b.values)
    ]
    fig = go.Figure(
        go.Heatmap(
            x=z.columns,
            y=z.index,
            z=z.values,
            text=text,
            texttemplate="%{text}",
            customdata=hover,
            hovertemplate="%{y} × %{x}　%{text}<br>%{customdata}<extra></extra>",
            colorscale=[[0, "#23344d"], [1, "#468dca"]],
            zmin=0,
            zmax=max(0.01, z.max().max()),
            xgap=3,
            ygap=3,
            showscale=False,
            hoverongaps=False,
        )
    )
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(side="top")
    return fig


def bands(d, col):
    fig = go.Figure()
    for i, (season, g) in enumerate(d.groupby("yrssn")):
        fig.add_bar(
            name=season,
            x=g.index_band,
            y=g[col],
            marker_color=COLORS[i % len(COLORS)],
            customdata=g[["direction", "count", "adjusted", "median_idx"]],
            hovertemplate="%{x}　%{customdata[0]}<br>%{customdata[1]} / %{customdata[2]} 集約×週<br>中央値 %{customdata[3]:.2f}<extra>%{fullData.name}</extra>",
        )
    fig.update_yaxes(tickformat=".0%" if col == "share" else ",d", rangemode="tozero")
    fig.update_xaxes(type="category", tickangle=-38)
    fig.add_vline(x=2.5, line_dash="dot", line_color="#a4b5cb")
    return fig
