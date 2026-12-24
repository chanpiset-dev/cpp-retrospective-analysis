"""2つの基準週で配色と縦軸を共有する。"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dashboard.logic.timing import AXES, REASONS

from .charts import BLUE, PURPLE, RED, TEAL, draw

GOLD = "#e4bc70"
METRICS = {
    "中央値": "median_idx",
    "単純平均": "mean_idx",
    "数量加重平均": "weighted_idx",
}


def _frame(d, name):
    # 観測のない相対週を線で接続しない。
    d = d.reindex(range(int(d.index.min()), int(d.index.max()) + 1))
    fig = go.Figure()
    start, end = (0, 3) if AXES[name] == "weeks_from_start" else (-2, 2)
    fig.add_vrect(
        x0=start - 0.5,
        x1=end + 0.5,
        line_width=0,
        fillcolor=BLUE,
        opacity=0.12,
        layer="below",
    )
    fig.add_vline(x=0, line_dash="dot", line_color="#a4b5cb", line_width=1)
    fig.update_xaxes(
        title=f"{name}からの相対週", zeroline=False, tick0=0, dtick=max(1, len(d) // 12)
    )
    return fig, d


def _line(fig, d, key, color, label, baseline, percent):
    for prefix in ["base_", ""] if baseline else [""]:
        standard = bool(prefix)
        counts = d[[prefix + "adjusted", "weeks"]]
        fig.add_scatter(
            x=d.index,
            y=d[prefix + key],
            mode="lines+markers",
            name="標準" if standard else label,
            line={
                "color": "#c1cde1" if standard else color,
                "width": 2,
                "dash": "dash" if standard else "solid",
            },
            marker_size=3 if standard else 5,
            customdata=counts,
            connectgaps=False,
            hovertemplate="相対週 %{x}　"
            + ("%{y:.1%}" if percent else "%{y:,.2f}")
            + "<br>あり %{customdata[0]:,} / %{customdata[1]:,} 集約×週<extra>%{fullData.name}</extra>",
        )


def pair(frames, key, title, baseline=False, direction="両方向"):

    stacked = key in ("direction", "reasons")
    percent = stacked or key == "week_rate"
    prefixes = ["", "base_"] if baseline else [""]
    if not stacked:
        values = pd.concat(
            [d[p + key] for d in frames.values() for p in prefixes]
        ).dropna()
        high = max(0.01, float(values.max()) * 1.15) if len(values) else 1
        if percent:
            high = min(high, 1)
        low = min(0, float(values.min()) * 1.1) if len(values) else 0
    for col, (name, raw) in zip(st.columns(2), frames.items()):
        fig, d = _frame(raw, name)
        if stacked:
            if key == "direction":
                traces = [("上方", "up_share", TEAL), ("下方", "down_share", RED)]
                traces = [t for t in traces if direction in ("両方向", t[0])]
            else:
                traces = [
                    (r, r + "_share", c)
                    for r, c in zip(REASONS, [BLUE, GOLD, PURPLE, TEAL, "#8594aa"])
                ]
            for label, metric, color in traces:
                fig.add_bar(
                    x=d.index,
                    y=d[metric],
                    marker_color=color,
                    name=label,
                    customdata=d[["adjusted", "weeks"]],
                    hovertemplate="相対週 %{x}　%{y:.1%}<br>あり %{customdata[0]} / %{customdata[1]} 集約×週<extra>%{fullData.name}</extra>",
                )
            fig.update_layout(barmode="stack", bargap=0.14)
            if key == "direction" and direction != "両方向":
                # 片方向が0%の週と分母ゼロを区別する。
                zero = d.loc[d[traces[0][1]].eq(0)]
                if len(zero):
                    fig.add_scatter(
                        x=zero.index,
                        y=[0] * len(zero),
                        mode="markers",
                        marker_color=traces[0][2],
                        showlegend=False,
                        cliponaxis=False,
                        hovertemplate="相対週 %{x}　0%<extra></extra>",
                    )
            if baseline:
                ref = (
                    "week_rate"
                    if key == "reasons"
                    else ("down_share" if direction == "下方" else "up_share")
                )
                fig.add_scatter(
                    x=d.index,
                    y=d["base_" + ref],
                    mode="lines+markers",
                    marker_size=3,
                    line={"color": "#ffffff", "dash": "dot", "width": 2},
                    name="標準・"
                    + (
                        "あり"
                        if key == "reasons"
                        else "下方"
                        if direction == "下方"
                        else "上方"
                    ),
                    hovertemplate="相対週 %{x}　%{y:.1%}<extra>%{fullData.name}</extra>",
                )
        else:
            _line(
                fig,
                d,
                key,
                GOLD if key.endswith("idx") else BLUE,
                title,
                baseline,
                percent,
            )
        if (key == "direction" or key.endswith("idx")) and not d.adjusted.sum():
            fig.add_annotation(
                x=0.5,
                y=0.5,
                xref="paper",
                yref="paper",
                text="意思入れあり週なし",
                showarrow=False,
            )
        fig.update_yaxes(
            range=[0, 1] if stacked else [low, high],
            tickformat=".0%"
            if stacked
            else ".1%"
            if percent
            else ",.2f"
            if key.endswith("idx")
            else ",.0f",
        )
        with col:
            draw(
                fig,
                f"{AXES[name]}_{key}",
                f"{name}基準　｜　{title}",
                370 if key == "reasons" else 300,
            )
