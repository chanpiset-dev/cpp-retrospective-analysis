"""レポート共通のヒートマップ配色。"""
import numpy as np
from matplotlib import pyplot as plt
from matplotlib.patches import Patch

MISSING = "#c6cbd2"
CMAP = plt.get_cmap("YlGnBu").with_extremes(bad=MISSING)
TICKS = np.linspace(0, 1, 6)


def draw_rate(ax, values, *, aspect="auto"):
    """率は全ページで線形の0〜100%。0と計算不能を区別する。"""
    return ax.imshow(np.ma.masked_invalid(np.asarray(values, dtype=float)),
                     cmap=CMAP, vmin=0, vmax=1, interpolation="nearest", aspect=aspect)


def missing_key(fig, label="分母ゼロ・データなし"):
    fig.legend(handles=[Patch(facecolor=MISSING, label=label)], loc="upper right",
               bbox_to_anchor=(.98, .988), frameon=False, fontsize=8)


def text_color(level):
    """背景の相対輝度に合わせて黒と白のうち読みやすい方を選ぶ。"""
    rgb = np.array(CMAP(float(level))[:3])
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    return "white" if linear @ [.2126, .7152, .0722] < .179 else "#000000"
