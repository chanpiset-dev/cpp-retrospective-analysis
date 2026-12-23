"""モック分析の共通設定・ユーティリティ。

設計書: docs/design/01_anomaly_wave_design.md
ここにある閾値・期間はすべてダミー分析用の仮置きで、実データでの確定値ではない。
"""
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MOCK_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = MOCK_DIR / "data"
REPORT_DIR = MOCK_DIR / "reports"
FIG_DIR = REPORT_DIR / "figures"

BUS = ["JP", "KR", "CN", "TW", "US", "EU"]
SEASONS = ["Sp", "Su"]

# 評価期間（②-ii用。元資料の月曜週範囲の既存設定）。
EVAL_WINDOW = {
    "Sp": (pd.Timestamp("2025-11-03"), pd.Timestamp("2026-04-27")),
    "Su": (pd.Timestamp("2025-12-01"), pd.Timestamp("2026-05-25")),
}
# ②-iの評価期間。月初・月末にかかる月曜週も含める。
TASK_I_EVAL_WINDOW = {
    "Sp": (pd.Timestamp("2025-10-27"), pd.Timestamp("2026-04-27")),
    "Su": (pd.Timestamp("2025-11-24"), pd.Timestamp("2026-05-25")),
}
ACTUAL_CUTOFF = pd.Timestamp("2026-05-25")  # 実績が存在する最終週（仮置き）
HORIZON_START = pd.Timestamp("2025-09-01")
HORIZON_END = pd.Timestamp("2026-08-24")
SNAPSHOT_WK = pd.Timestamp("2025-08-25")  # 評価断面（2025/8月末週の候補）

# 対象集約条件（元資料）。Sp: 開始11〜12月 / 終了7月以降、Su: 開始12〜2月 / 終了8月以降
SALE_START_MONTHS = {"Sp": [11, 12], "Su": [12, 1, 2]}
SALE_END_MIN_MONTH = {"Sp": 7, "Su": 8}

# 意思入れ判定（設計書4-2。タスク①ルールの流用案）
AUTO_LOW, AUTO_HIGH = 0.9, 1.1
AUTO_RUN_WEEKS = 3

# 以下はモック用の仮置き（実データでは分布確認後に決める）
MIN_QTY_FOR_RATE = 5.0
MIN_COMMON_WEEKS = 8
TOTAL_RATIO_BAND = (0.75, 1.33)
PEAK_DIFF_WEEKS = 3
SPIKE_RATIO = 3.0
SPIKE_MIN_QTY = 20.0
PHASE_RAMP_SHARE = 0.25
RAMP_SHARE_DIFF = 0.10

plt.rcParams["font.family"] = ["IPAGothic", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def md_table(df: pd.DataFrame, floatfmt: str = "{:.3f}") -> str:
    """DataFrameをMarkdown表にする（外部ライブラリ不要）。"""
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, row in df.iterrows():
        cells = []
        for v in row:
            if isinstance(v, (float, np.floating)):
                cells.append("—" if np.isnan(v) else floatfmt.format(v))
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def select_targets(master: pd.DataFrame):
    """対象集約の絞り込み。除外理由と件数を残す（設計書: 無言で除外しない）。

    master列: bu, ssn, dept_cd, md_cat, sale_start, sale_end, has_cpp_wave
    戻り値: (対象DataFrame, 除外ウォーターフォール)
    """
    df = master.copy()
    steps = [
        ("MDカテゴリ4を除外", df["md_cat"] == 4),
        ("80番台部門を除外", df["dept_cd"].astype(str).str.startswith("8")),
        ("評価断面で集約波形なし", ~df["has_cpp_wave"]),
        (
            "販売開始月が対象外",
            ~df.apply(lambda r: r["sale_start"].month in SALE_START_MONTHS[r["ssn"]], axis=1),
        ),
        (
            "販売終了月が対象外",
            df.apply(lambda r: r["sale_end"].month < SALE_END_MIN_MONTH[r["ssn"]], axis=1),
        ),
    ]
    keep = pd.Series(True, index=df.index)
    rows = [("開始時点の集約数", int(len(df)))]
    for name, drop_mask in steps:
        drop = keep & drop_mask
        rows.append((f"除外: {name}", -int(drop.sum())))
        keep &= ~drop_mask
    rows.append(("対象集約数", int(keep.sum())))
    return df[keep].copy(), pd.DataFrame(rows, columns=["ステップ", "件数"])


def in_eval(ssn: str, wk: pd.Series) -> pd.Series:
    lo, hi = EVAL_WINDOW[ssn]
    return (wk >= lo) & (wk <= hi)
