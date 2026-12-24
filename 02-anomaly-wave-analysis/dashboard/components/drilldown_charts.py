"""販売集約の計画、指数、判定帯を同じ暦週軸で表示する。"""

import numpy as np
import pandas as pd
from dashboard.logic.classification import FLAT, NORMAL, PROMO, YES, ZERO
from dashboard.logic.drilldown import spans, symlog
from plotly.subplots import make_subplots

from .charts import BLUE, PURPLE, RED, TEAL

GOLD = "#f5c568"
ORANGE = "#ff9955"
REASONS = {YES: TEAL, FLAT: PURPLE, PROMO: ORANGE, ZERO: "#97a8c3", NORMAL: "#435978"}
LAYERS = (
    "販売開始週",
    "初期4週",
    "計画ピーク週",
    "ピーク±2週",
    "指数1",
    "上方",
    "下方",
    "限定・売変",
    "期間内同値3週以上",
    "追加あり",
    "標準判定帯",
    "選択判定帯",
)
DAY = 86400000


def _axis(fig, d, mode):
    values = d.adjst_val.astype(float).to_numpy()
    low = min(1, values.min())
    high = max(1, values.max())
    if mode == "対称対数":
        ticks = [0, 0.5, 1]
        for sign, limit in [(1, high), (-1, -low)]:
            if sign < 0 and limit > 0:
                ticks.extend([-0.5, -1])
            if limit > 1:
                ticks.extend(sign * 10**i for i in range(1, int(np.log10(limit)) + 1))
                if limit < 10:
                    ticks.append(sign * 5)
        ticks = sorted(ticks)
        fig.update_yaxes(
            tickvals=symlog(ticks).tolist(),
            ticktext=[f"{v:,g}" for v in ticks],
            row=2,
            col=1,
        )
        y = symlog(values)
        lo, hi = min(0, y.min()), max(1.5, y.max())
        fig.update_yaxes(
            range=[lo - 0.06 * (hi - lo), hi + 0.1 * (hi - lo)], row=2, col=1
        )
        return y
    if mode == "対数":
        fig.update_yaxes(
            type="log",
            range=[np.log10(low) - 0.12, np.log10(high) + 0.12],
            row=2,
            col=1,
        )
    else:
        fig.update_yaxes(
            range=[min(0, low) - 0.06 * (high - min(0, low)), max(1.3, high * 1.15)],
            row=2,
            col=1,
        )
    return values


def waveform(d, mode, layers):
    strips = [
        (name, col)
        for name, col in [("標準判定帯", "reason"), ("選択判定帯", "reason_scenario")]
        if name in layers
    ]
    heights = [0.43, 0.43] + [0.065] * len(strips)
    fig = make_subplots(
        rows=len(heights),
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.042,
        row_heights=heights,
    )
    dates = d.sales_week
    y = _axis(fig, d, mode)
    fig.add_bar(
        x=dates,
        y=d.sls_qty,
        width=DAY * 5,
        marker_color=BLUE,
        name="補正後計画数量",
        hovertemplate="%{x|%Y-%m-%d}　計画 %{y:,.2f}<extra></extra>",
        row=1,
        col=1,
    )
    # 欠測週を補間しない。表示用の座標だけに空白を挿入する。
    trend = pd.DataFrame({"y": y, "value": d.adjst_val.to_numpy()}, index=dates).asfreq(
        "7D"
    )
    fig.add_scatter(
        x=trend.index,
        y=trend.y,
        customdata=trend.value,
        mode="lines+markers",
        marker_size=5,
        line_color=GOLD,
        name="意思入れ指数",
        connectgaps=False,
        hovertemplate="%{x|%Y-%m-%d}　指数 %{customdata}<extra></extra>",
        row=2,
        col=1,
    )
    for k, (name, col) in enumerate(strips, 3):
        fig.add_bar(
            x=dates,
            y=[1] * len(d),
            width=DAY * 6.6,
            marker_color=[REASONS[r] for r in d[col]],
            customdata=d[col].tolist(),
            showlegend=False,
            name=name,
            hovertemplate=name + "　%{customdata}<extra></extra>",
            row=k,
            col=1,
        )
        fig.update_yaxes(
            tickvals=[0.5],
            ticktext=[name[:2]],
            range=[0, 1],
            fixedrange=True,
            showgrid=False,
            row=k,
            col=1,
        )
    for label, mask, color in [
        ("初期4週", d.is_launch, BLUE),
        ("ピーク±2週", d.is_near_peak, GOLD),
    ]:
        if label in layers:
            for start, end in spans(d, mask):
                for row in (1, 2):
                    fig.add_vrect(
                        x0=start,
                        x1=end,
                        fillcolor=color,
                        opacity=0.12,
                        line_width=0,
                        layer="below",
                        row=row,
                        col=1,
                    )
    if "期間内同値3週以上" in layers:
        for start, end in spans(d, d.observed_run_length.ge(3)):
            fig.add_vrect(
                x0=start,
                x1=end,
                fillcolor=PURPLE,
                opacity=0.19,
                line_width=0,
                layer="below",
                row=2,
                col=1,
            )
    for name, mask, color in [
        ("販売開始週", d.weeks_from_start.eq(0), BLUE),
        ("計画ピーク週", d.is_peak_week, GOLD),
    ]:
        if name in layers:
            for date in dates[mask]:
                for row in (1, 2):
                    fig.add_vline(
                        x=date,
                        line_color=color,
                        line_dash="dot",
                        line_width=1.6,
                        row=row,
                        col=1,
                    )
    if "指数1" in layers:
        fig.add_hline(
            y=float(symlog([1])[0]) if mode == "対称対数" else 1,
            line_dash="dash",
            line_color="#e4e9ef",
            line_width=1,
            row=2,
            col=1,
        )
    markers = [
        ("計画ピーク週", d.is_peak_week, 1, "star", GOLD, 14),
        ("限定・売変", d.is_promo, 2, "diamond-open", ORANGE, 20),
        ("追加あり", d.added, 2, "circle-open", "#ffffff", 15),
        ("上方", d.up, 2, "triangle-up", TEAL, 11),
        ("下方", d.down, 2, "triangle-down", RED, 11),
    ]
    for name, mask, row, symbol, color, size in markers:
        if name in layers and mask.any():
            fig.add_scatter(
                x=dates[mask],
                y=d.loc[mask, "sls_qty"] if row == 1 else y[mask.to_numpy(bool)],
                mode="markers",
                name=name,
                marker={
                    "symbol": symbol,
                    "color": color,
                    "size": size,
                    "line_width": 1.6,
                },
                hovertemplate=name + "<extra></extra>",
                row=row,
                col=1,
            )
    fig.update_yaxes(
        title="計画数量",
        range=[min(0, d.sls_qty.min()), d.sls_qty.max() * 1.18],
        row=1,
        col=1,
    )
    fig.update_yaxes(title="指数", row=2, col=1)
    fig.update_xaxes(
        range=[dates.min() - pd.Timedelta(days=5), dates.max() + pd.Timedelta(days=5)],
        type="date",
        tickformat="%m/%d",
        tick0=dates.min(),
        dtick=DAY * 7 * max(1, len(d) // 12),
    )
    fig.update_layout(hovermode="x unified", hoversubplots="axis", bargap=0)
    return fig
