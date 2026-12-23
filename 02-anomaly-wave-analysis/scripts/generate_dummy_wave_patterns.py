#!/usr/bin/env python3
"""Generate illustrative CPP anomaly-wave patterns using deterministic dummy data."""

from html import escape
from pathlib import Path


OUTPUT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "design"
    / "figures"
    / "anomaly_wave_patterns.svg"
)
METRICS_OUTPUT = OUTPUT.with_name("anomaly_wave_metrics.svg")

PANELS = [
    {
        "title": "意思入れ：上方調整",
        "series": [
            ("調整前", [1, 2, 4, 5, 4, 2, 1], "#4c78a8"),
            ("調整後", [1, 2, 5, 8, 7, 3, 1], "#f58518"),
        ],
    },
    {
        "title": "意思入れ：下方調整",
        "series": [
            ("調整前", [1, 2, 4, 7, 6, 3, 1], "#4c78a8"),
            ("調整後", [1, 2, 3, 3, 2, 1, 1], "#f58518"),
        ],
    },
    {
        "title": "予測誤差：立ち上がり・ピーク時期のずれ",
        "series": [
            ("CPP予測", [1, 2, 4, 7, 9, 5, 2], "#4c78a8"),
            ("実績", [1, 1, 2, 4, 8, 9, 5], "#e45756"),
        ],
    },
    {
        "title": "予測誤差：ピーク形状のずれ",
        "series": [
            ("CPP予測", [1, 3, 7, 9, 6, 3, 1], "#4c78a8"),
            ("実績", [1, 6, 3, 2, 7, 3, 1], "#e45756"),
        ],
    },
    {
        "title": "予測誤差：総量差（例：CPP予測が過小）",
        "series": [
            ("CPP予測", [1, 2, 4, 6, 4, 2, 1], "#4c78a8"),
            ("実績", [2.5, 5, 10, 15, 10, 5, 2.5], "#e45756"),
        ],
    },
    {
        "title": "実績波形要確認：単週の急増",
        "series": [
            ("CPP予測", [1, 2, 4, 6, 4, 2, 1], "#4c78a8"),
            ("実績", [1, 2, 4, 12, 4, 2, 1], "#e45756"),
        ],
    },
]

SVG_WIDTH = 1240
SVG_HEIGHT = 1110
PANEL_WIDTH = 600
PANEL_HEIGHT = 350
MARGIN_X = 20
MARGIN_Y = 24


def text(x, y, value, *, size=14, weight="normal", fill="#333333", anchor="start"):
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">'
        f"{escape(str(value))}</text>"
    )


def render_panel(panel, x, y):
    plot_left = x + 58
    plot_top = y + 58
    plot_width = 500
    plot_height = 230
    values = [value for _, series, _ in panel["series"] for value in series]
    max_value = max(values) * 1.12
    parts = [
        f'<g role="group" aria-label="{escape(panel["title"])}">',
        f'<rect x="{x}" y="{y}" width="{PANEL_WIDTH}" height="{PANEL_HEIGHT}" '
        'rx="10" fill="#ffffff" stroke="#d9dee7"/>',
        text(x + 18, y + 30, panel["title"], size=17, weight="bold"),
    ]

    for tick in range(4):
        value = max_value * tick / 3
        tick_y = plot_top + plot_height * (1 - tick / 3)
        parts.append(
            f'<line x1="{plot_left}" y1="{tick_y:.1f}" '
            f'x2="{plot_left + plot_width}" y2="{tick_y:.1f}" '
            'stroke="#e8ebf0" stroke-width="1"/>'
        )
        parts.append(
            text(plot_left - 10, tick_y + 5, f"{value:.0f}", size=11, fill="#666666", anchor="end")
        )

    parts.extend(
        [
            f'<line x1="{plot_left}" y1="{plot_top}" '
            f'x2="{plot_left}" y2="{plot_top + plot_height}" stroke="#737b87"/>',
            f'<line x1="{plot_left}" y1="{plot_top + plot_height}" '
            f'x2="{plot_left + plot_width}" y2="{plot_top + plot_height}" stroke="#737b87"/>',
            f'<text x="{x + 19}" y="{plot_top + plot_height / 2}" '
            f'transform="rotate(-90 {x + 19} {plot_top + plot_height / 2})" '
            'font-size="11" fill="#666666" text-anchor="middle">数量（相対）</text>',
        ]
    )

    for index in range(7):
        point_x = plot_left + plot_width * index / 6
        parts.append(
            text(point_x, plot_top + plot_height + 22, f"W{index + 1}", size=11, fill="#666666", anchor="middle")
        )

    for series_index, (name, values, color) in enumerate(panel["series"]):
        points = [
            (
                plot_left + plot_width * index / (len(values) - 1),
                plot_top + plot_height * (1 - value / max_value),
            )
            for index, value in enumerate(values)
        ]
        point_string = " ".join(f"{point_x:.1f},{point_y:.1f}" for point_x, point_y in points)
        parts.append(
            f'<polyline points="{point_string}" fill="none" stroke="{color}" '
            'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        for point_x, point_y in points:
            parts.append(
                f'<circle cx="{point_x:.1f}" cy="{point_y:.1f}" r="4" fill="{color}"/>'
            )
        legend_x = plot_left + series_index * 155
        legend_y = y + PANEL_HEIGHT - 20
        parts.append(
            f'<line x1="{legend_x}" y1="{legend_y - 4}" x2="{legend_x + 22}" '
            f'y2="{legend_y - 4}" stroke="{color}" stroke-width="3"/>'
        )
        parts.append(text(legend_x + 30, legend_y, name, size=12))

    parts.append("</g>")
    return "\n".join(parts)


def build_svg():
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{SVG_WIDTH}" '
        f'height="{SVG_HEIGHT}" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" '
        'role="img" aria-labelledby="title description">',
        "<title id=\"title\">タスク② 想定する波形パターン</title>",
        '<desc id="description">ダミーデータによる6種類の波形パターン例。判定結果ではありません。</desc>',
        '<rect width="100%" height="100%" fill="#f5f7fa"/>',
    ]
    for index, panel in enumerate(PANELS):
        column = index % 2
        row = index // 2
        x = MARGIN_X + column * (PANEL_WIDTH + 20)
        y = MARGIN_Y + row * (PANEL_HEIGHT + 18)
        parts.append(render_panel(panel, x, y))
    parts.append(
        text(
            SVG_WIDTH / 2,
            SVG_HEIGHT - 12,
            "すべて説明用のダミーデータ。週ごとの水準・形状はパネル内で比較してください。",
            size=13,
            fill="#555555",
            anchor="middle",
        )
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def normalize(values):
    total = sum(values)
    return [value / total for value in values] if total else [0.0] * len(values)


def metric_panels():
    before = [5, 8, 12, 10, 6, 3, 1]
    after = [5, 8, 14, 12, 5, 2, 1]
    predicted_shape = normalize([1, 2, 4, 7, 9, 5, 2])
    actual_shape = normalize([1, 1, 2, 4, 8, 9, 5])
    predicted_volume = [1, 2, 4, 6, 4, 2, 1]
    actual_volume = [2, 4, 8, 12, 8, 4, 2]
    predicted_spike = [1, 2, 4, 6, 4, 2, 1]
    actual_spike = [1, 2, 4, 12, 4, 2, 1]

    shape_distance = 0.5 * sum(
        abs(predicted - actual)
        for predicted, actual in zip(predicted_shape, actual_shape)
    )
    peak_delta = actual_shape.index(max(actual_shape)) - predicted_shape.index(
        max(predicted_shape)
    )
    adjustment_intensity = sum(abs(new - old) for old, new in zip(before, after)) / sum(
        before
    )
    volume_ratio = sum(actual_volume) / sum(predicted_volume)
    spike_ratio = actual_spike[3] / sorted([actual_spike[2], actual_spike[4]])[0]

    return [
        {
            "title": "意思入れ：調整強度",
            "subtitle": f"Σ|後−前| / Σ前 = {adjustment_intensity:.0%}",
            "series": [
                ("調整前", before, "#4c78a8"),
                ("調整後", after, "#f58518"),
            ],
        },
        {
            "title": "形状差：構成比差＋ピーク週差",
            "subtitle": f"0.5×Σ|構成比差| = {shape_distance:.2f}、ピーク差 = {peak_delta:+d}週",
            "series": [
                ("CPP予測", predicted_shape, "#4c78a8"),
                ("実績", actual_shape, "#e45756"),
            ],
        },
        {
            "title": "総量差：形状差とは別に評価",
            "subtitle": f"実績合計 / 予測合計 = {volume_ratio:.1f}倍、構成比差 = 0.00",
            "series": [
                ("CPP予測", predicted_volume, "#4c78a8"),
                ("実績", actual_volume, "#e45756"),
            ],
        },
        {
            "title": "実績確認フラグ：単週急増",
            "subtitle": f"急増週 / 前後週中央値 = {spike_ratio:.1f}倍（要確認フラグの例）",
            "series": [
                ("CPP予測", predicted_spike, "#4c78a8"),
                ("実績", actual_spike, "#e45756"),
            ],
        },
    ]


def render_metric_panel(panel, x, y):
    plot_left = x + 58
    plot_top = y + 88
    plot_width = 500
    plot_height = 210
    values = [value for _, series, _ in panel["series"] for value in series]
    max_value = max(values) * 1.12
    parts = [
        f'<g role="group" aria-label="{escape(panel["title"])}">',
        f'<rect x="{x}" y="{y}" width="{PANEL_WIDTH}" height="{PANEL_HEIGHT}" '
        'rx="10" fill="#ffffff" stroke="#d9dee7"/>',
        text(x + 18, y + 30, panel["title"], size=17, weight="bold"),
        text(x + 18, y + 56, panel["subtitle"], size=13, fill="#555555"),
    ]

    for tick in range(4):
        value = max_value * tick / 3
        tick_y = plot_top + plot_height * (1 - tick / 3)
        parts.append(
            f'<line x1="{plot_left}" y1="{tick_y:.1f}" '
            f'x2="{plot_left + plot_width}" y2="{tick_y:.1f}" '
            'stroke="#e8ebf0" stroke-width="1"/>'
        )
        parts.append(
            text(
                plot_left - 10,
                tick_y + 5,
                f"{value:.2f}" if max_value <= 1 else f"{value:.0f}",
                size=11,
                fill="#666666",
                anchor="end",
            )
        )

    parts.extend(
        [
            f'<line x1="{plot_left}" y1="{plot_top}" '
            f'x2="{plot_left}" y2="{plot_top + plot_height}" stroke="#737b87"/>',
            f'<line x1="{plot_left}" y1="{plot_top + plot_height}" '
            f'x2="{plot_left + plot_width}" y2="{plot_top + plot_height}" stroke="#737b87"/>',
        ]
    )
    for index in range(7):
        point_x = plot_left + plot_width * index / 6
        parts.append(
            text(
                point_x,
                plot_top + plot_height + 22,
                f"W{index + 1}",
                size=11,
                fill="#666666",
                anchor="middle",
            )
        )

    for series_index, (name, series, color) in enumerate(panel["series"]):
        points = [
            (
                plot_left + plot_width * index / (len(series) - 1),
                plot_top + plot_height * (1 - value / max_value),
            )
            for index, value in enumerate(series)
        ]
        point_string = " ".join(
            f"{point_x:.1f},{point_y:.1f}" for point_x, point_y in points
        )
        parts.append(
            f'<polyline points="{point_string}" fill="none" stroke="{color}" '
            'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        for point_x, point_y in points:
            parts.append(
                f'<circle cx="{point_x:.1f}" cy="{point_y:.1f}" r="4" fill="{color}"/>'
            )
        legend_x = plot_left + series_index * 155
        legend_y = y + PANEL_HEIGHT - 20
        parts.append(
            f'<line x1="{legend_x}" y1="{legend_y - 4}" x2="{legend_x + 22}" '
            f'y2="{legend_y - 4}" stroke="{color}" stroke-width="3"/>'
        )
        parts.append(text(legend_x + 30, legend_y, name, size=12))

    parts.append("</g>")
    return "\n".join(parts)


def build_metrics_svg():
    width = 1240
    height = 760
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}" '
        'role="img" aria-labelledby="metrics-title metrics-description">',
        '<title id="metrics-title">異常波形分析の候補指標</title>',
        '<desc id="metrics-description">ダミー波形で意思入れ強度、波形形状差、総量差、単週急増の指標例を示します。</desc>',
        '<rect width="100%" height="100%" fill="#f5f7fa"/>',
    ]
    for index, panel in enumerate(metric_panels()):
        column = index % 2
        row = index // 2
        x = MARGIN_X + column * (PANEL_WIDTH + 20)
        y = MARGIN_Y + row * (PANEL_HEIGHT + 18)
        parts.append(render_metric_panel(panel, x, y))
    parts.append(
        text(
            width / 2,
            height - 12,
            "説明用のダミーデータ。指標の実データ性能や異常判定を示すものではありません。",
            size=13,
            fill="#555555",
            anchor="middle",
        )
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(build_svg(), encoding="utf-8")
    METRICS_OUTPUT.write_text(build_metrics_svg(), encoding="utf-8")
    print(f"Generated {OUTPUT}")
    print(f"Generated {METRICS_OUTPUT}")


if __name__ == "__main__":
    main()
