"""図3bの表示用集計。ゼロ件と母集団なしを区別する。"""

import pandas as pd
from report.cpp_report.report_logic import BAND_LABELS

from .metrics import by_period, period


def comparisons(x):
    season = by_period(x, ("yrssn",)).assign(bu_name="選択事業計")
    business = by_period(x, ("bu_cd", "bu_name", "yrssn"))
    return pd.concat([season, business], ignore_index=True)


def distribution(x, period_id=0):
    bands = [b for b in BAND_LABELS if b != "(0.9,1.1)"]
    part = period(x, period_id)
    rows = []
    for season in sorted(x.yrssn.unique()):
        group = part.loc[part.yrssn.eq(season)]
        a = group.loc[group.is_adjusted_scenario]
        if not a.index_band.isin(bands).all():
            raise ValueError("指数区分がレポートの定義と一致しません")
        for band in bands:
            values = a.loc[a.index_band.eq(band), "adjst_val"]
            rows.append(
                {
                    "yrssn": season,
                    "period_id": period_id,
                    "index_band": band,
                    "direction": "下方" if bands.index(band) < 3 else "上方",
                    "weeks": len(group),
                    "adjusted": len(a),
                    "count": len(values) if len(group) else None,
                    "share": len(values) / len(a) if len(a) else None,
                    "median_idx": values.median() if len(values) else None,
                }
            )
    return pd.DataFrame(rows)
