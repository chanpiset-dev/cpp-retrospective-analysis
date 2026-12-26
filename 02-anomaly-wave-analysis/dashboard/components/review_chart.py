"""比較グラフの両品番で同じ指数変換を使う。"""

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from ..logic.drilldown import symlog
from .charts import BLUE, TEAL
from .drilldown_charts import _axis


def comparison(parts, mode, normalized, ref):
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08)
    _axis(fig, pd.concat(parts), mode)
    for d, color, role in zip(parts, [BLUE, TEAL], ["選択", "代表"]):
        label = (
            f"{role} ｜ {d.bu_name.iloc[0]} {d.yrssn.iloc[0]} {d.sls_sum_id.iloc[0]}"
        )
        t = d.set_index("relative")
        t = t.reindex(range(int(t.index.min()), int(t.index.max()) + 1))
        for i, col in enumerate(
            ["normalized" if normalized else "sls_qty", "adjst_val"], 1
        ):
            values = t[col].astype(float)
            y = symlog(values) if i == 2 and mode == "対称対数" else values
            fig.add_trace(
                go.Scatter(
                    x=t.index,
                    y=y,
                    customdata=values,
                    mode="lines+markers",
                    name=label,
                    legendgroup=role,
                    showlegend=i == 1,
                    line_color=color,
                    marker_symbol=[
                        "star" if i == 1 and p else "circle"
                        for p in t.is_peak_week.eq(True).fillna(False)
                    ],
                    marker_size=[
                        12 if i == 1 and p else 5
                        for p in t.is_peak_week.eq(True).fillna(False)
                    ],
                    hovertemplate=role + " ｜ %{x}週　%{customdata:.4g}<extra></extra>",
                ),
                row=i,
                col=1,
            )
    fig.add_vline(x=0, line_dash="dot", line_color="white")
    fig.add_hline(y=1, line_dash="dash", line_color="#f5c568", row=2, col=1)
    fig.update_yaxes(
        title="最大週比" if normalized else "計画数量",
        tickformat=".0%" if normalized else None,
        row=1,
        col=1,
    )
    fig.update_yaxes(title=f"指数（{mode}）", row=2, col=1)
    fig.update_xaxes(title=ref + "からの相対週", row=2, col=1)
    return fig
