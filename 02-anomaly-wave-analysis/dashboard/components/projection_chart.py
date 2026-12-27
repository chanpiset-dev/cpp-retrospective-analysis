"""色・軸範囲・数量尺度は全体に固定して比較する。"""

from html import escape

import numpy as np
import plotly.graph_objects as go
from plotly.colors import qualitative

from .charts import BLUE, PURPLE, RED, TEAL

COLORS = [
    BLUE,
    TEAL,
    "#efbb64",
    PURPLE,
    RED,
    "#88d674",
    "#f69654",
    "#e182e3",
    *qualitative.Dark24,
]
BY = {
    "クラスター": "cluster",
    "事業": "bu_name",
    "シーズン": "yrssn",
    "部門": "dept_cd_name",
    "UT区分": "is_ut",
}


def scatter(full, visible, method, color, bubble, projection):
    fig = go.Figure()
    col = BY[color]
    levels = sorted(full[col].unique())
    maximum = full.plan_qty.max()
    # 後に描く代表点が他の点の下に隠れないようにする。
    for star in (False, True):
        for i, label in enumerate(levels):
            d = visible.loc[visible[col].eq(label) & visible.is_medoid.eq(star)]
            if d.empty:
                continue
            name = ("UT" if label else "UT以外") if col == "is_ut" else str(label)
            size = (
                34 * np.sqrt(d.plan_qty / maximum) if bubble else np.full(len(d), 11.0)
            )
            if star:
                size = np.maximum(size, 19)
            hover = []
            for r in d.itertuples():
                title = escape(f"{r.sls_sum_id} ｜ {r.bu_name} ・ {r.yrssn}")
                attrs = escape(f"{r.dept_cd_name} ｜ {r.core_category}")
                hover.append(
                    f"<b>{title}</b><br>{attrs}<br>{r.cluster} {'★ 代表' if star else ''} ｜ 代表距離 {r.distance:.2f}"
                    f"<br>同一座標 {getattr(r, 'same_xy', 1):.0f}集約 ・ 計画数量 {r.plan_qty:,.0f} ｜ 意思入れ率 {r.week_rate:.1%}"
                    f"<br>上方率 {r.up_rate:.1%} ・ 下方率 {r.down_rate:.1%}"
                    f"<br>最長連続 {r.intent_run}週 ｜ 初期構成比 {r.initial_share:.1%} ・ 5週目以降 {r.later_share:.1%}"
                    f"<br>指数中央値 {r.median_idx:.3g} ｜ 四分位範囲 {r.index_iqr:.3g}"
                )
            fig.add_scatter(
                x=d.x,
                y=d.y,
                mode="markers",
                name=escape(name),
                legendgroup=str(i),
                legendrank=i,
                showlegend=not star
                or not (visible[col].eq(label) & ~visible.is_medoid).any(),
                marker={
                    "symbol": "star" if star else "circle",
                    "size": size.tolist(),
                    "color": COLORS[i % len(COLORS)],
                    "opacity": 1 if star else 0.76,
                    "line": {
                        "color": "#fff3bf" if star else "#111b2c",
                        "width": 1.8 if star else 0.6,
                    },
                },
                customdata=[[int(j)] for j in d.index],
                text=hover,
                hovertemplate="%{text}<extra></extra>",
            )
    for j, col in enumerate(["x", "y"]):
        lo, hi = full[col].min(), full[col].max()
        pad = (hi - lo) * 0.09 or 0.5
        title = f"{method} {j + 1}"
        if method == "PCA":
            ratios = projection.ratios
            pct = ratios.iloc[j, 0] if j < len(ratios) else 0
            title = f"PC{j + 1}（{pct:.1%}）"
        fig.update_layout(
            **{
                col + "axis": {
                    "title": title,
                    "range": [lo - pad, hi + pad],
                    "zerolinecolor": "#63768d",
                }
            }
        )
    fig.update_yaxes(scaleanchor="x", scaleratio=1)
    return fig
