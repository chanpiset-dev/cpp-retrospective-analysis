"""画面② 判定条件の感度と時期別の違いを照合する。"""

import pandas as pd
import streamlit as st
from dashboard.components.timing_charts import METRICS, pair
from dashboard.logic.classification import Scenario
from dashboard.logic.timing import additions, compare

from .overview import NAMES

LABELS = {
    **NAMES,
    "offset": "相対週",
    "period": "期間",
    "weighted_idx": "指数加重平均",
    "added": "追加週数",
    "new_item": "初めて該当",
    "first_week": "最初の追加週",
    "last_week": "最後の追加週",
    "snapshot_week": "評価断面",
    "sls_sum_id": "販売集約ID",
    "dept_cd_name": "部門",
    "core_category": "コアカテゴリ",
    "sales_week": "対象週",
    "sls_qty": "計画数量",
    "adjst_val": "指数",
    "weeks_from_start": "開始相対週",
    "weeks_from_peak": "ピーク相対週",
    "reason": "標準判定理由",
    "reason_scenario": "選択判定理由",
    "is_promo": "限定・売変",
    "observed_run_length": "期間内連続週数",
}


def _apply():
    state = st.session_state
    state.scenario = Scenario(state.t_promo, state.t_flat)


def _standard():
    st.session_state.update(t_promo=False, t_flat=False, scenario=Scenario())


def controls():
    state = st.session_state
    state.setdefault("t_overlay", True)
    state.setdefault("t_promo", state.scenario.include_promo)
    state.setdefault("t_flat", state.scenario.include_flat)
    a, b, c = st.columns([1, 1.15, 1])
    a.toggle("限定・売変を含める", key="t_promo", on_change=_apply)
    b.toggle("同値3週以上を含める", key="t_flat", on_change=_apply)
    c.button("標準判定に戻す", on_click=_standard, width="stretch")


def _format(value, key, delta=False):
    if pd.isna(value):
        return "—"
    sign = "+" if delta else ""
    if key.endswith(("_share", "_rate")):
        return f"{value * 100:+.1f} pt" if delta else f"{value:.1%}"
    return format(value, sign + (",.2f" if key.endswith("idx") else ",.0f"))


def _cards(row):
    parts = []
    for key in ["adjusted", "week_rate", "up_share", "median_idx"]:
        base = _format(row["base_" + key], key)
        change = _format(row["delta_" + key], key, True)
        parts.append(
            f'<div class="kpi"><span>{LABELS[key]}</span><b style="color:#73b6f4">{_format(row[key], key)}</b><small>標準 {base}　{change}</small></div>'
        )
    st.markdown(
        '<div class="kpis timing-cards">' + "".join(parts) + "</div>",
        unsafe_allow_html=True,
    )


def _label(key):
    for prefix, title in [("base_", "標準"), ("delta_", "差")]:
        if key.startswith(prefix):
            return title + "・" + _label(key[len(prefix) :])
    return LABELS.get(key, key.replace("_share", "構成比"))


def _download(data, name, title):
    scenario = st.session_state.scenario
    export = data.rename(columns=_label).assign(
        限定売変を含む=scenario.include_promo, 同値連続を含む=scenario.include_flat
    )
    st.download_button(
        title,
        export.to_csv(index=False).encode("utf-8-sig"),
        f"cpp_{name}.csv",
        "text/csv",
        key="download_" + name,
    )


def render(x):
    periods, frames = compare(x)
    items, weeks = additions(x)
    changed = st.session_state.scenario != Scenario()
    _cards(periods.iloc[0])
    st.caption(
        f"全期間　対象 {len(x):,} 集約×週　｜　追加 {len(weeks):,} 集約×週（{len(items):,} 集約）　｜　数量ゼロ・通常範囲は常に除外し、分母には残します。"
    )
    a, b = st.columns([2, 1])
    mode = a.radio(
        "分析指標",
        ["意思入れ率・方向", "計画数量・指数", "判定区分"],
        horizontal=True,
        key="t_mode",
        label_visibility="collapsed",
    )
    overlay = (
        b.checkbox("標準判定を重ねる", disabled=not changed, key="t_overlay")
        and changed
    )
    if mode == "意思入れ率・方向":
        direction = st.radio(
            "方向の表示",
            ["両方向", "上方", "下方"],
            horizontal=True,
            key="t_direction",
            label_visibility="collapsed",
        )
        pair(frames, "week_rate", "意思入れ率", overlay)
        pair(frames, "direction", "あり週の方向", overlay, direction)
        st.caption(
            "方向割合の分母は当週の意思入れあり件数です。片方向を選んでも分母は変わりません。空白は算出不可です。"
        )
    elif mode == "計画数量・指数":
        stat = st.radio(
            "指数の統計量",
            list(METRICS),
            horizontal=True,
            key="t_index",
            label_visibility="collapsed",
        )
        pair(frames, "plan_qty", "あり週の計画数量", overlay)
        pair(frames, METRICS[stat], "指数の" + stat, overlay)
        st.caption(
            "当週の意思入れありのみ。数量は補正後の合計、指数は選択した統計量です。あり0件の週は指数を表示しません。"
        )
    else:
        pair(frames, "reasons", "判定区分の構成比", overlay)
        st.caption(
            "数量ゼロ → 通常範囲 → 同値3週以上 → 限定・売変 → ありの順で分類します。含める条件は除外判定を飛ばします。"
        )
    st.caption(
        "青い帯は販売初期4週と計画ピーク±2週です。両期間は重複し得ます。複数ピークは最寄りを採用し、同距離なら早い週を使います。"
    )
    st.header("期間別の比較")
    first, peak = periods.iloc[1], periods.iloc[2]
    gaps = []
    for k in ("week_rate", "up_share", "median_idx"):
        gap = first[k] - peak[k] if pd.notna(first[k]) and pd.notna(peak[k]) else None
        gaps.append(f"{LABELS[k]} {_format(gap, k, True)}")
    st.markdown("**初期4週 − ピーク±2週**　 " + "　｜　".join(gaps))
    rows = []
    for _, r in periods.iterrows():
        for prefix, label in [("", "選択"), ("base_", "標準"), ("delta_", "差")]:
            if prefix and not changed:
                continue
            rows.append(
                {
                    "期間": r.period,
                    "判定": label,
                    "対象集約×週": int(r.weeks) if prefix != "delta_" else 0,
                    **{
                        LABELS[k]: _format(r[prefix + k], k, prefix == "delta_")
                        for k in [
                            "item_rate",
                            "adjusted",
                            "week_rate",
                            "up_share",
                            "down_share",
                            "median_idx",
                            "mean_idx",
                        ]
                    },
                }
            )
    st.dataframe(
        pd.DataFrame(rows).astype({"対象集約×週": "Int64"}),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "表の「差」は選択値から標準値を引いた値です。比率の差はポイント表示、CSVでは小数です。"
    )
    a, b = st.columns(2)
    with a:
        _download(periods, "timing_periods", "期間別CSV")
    with b:
        _download(
            pd.concat(
                [d.reset_index().assign(基準=name) for name, d in frames.items()]
            ),
            "relative_weeks",
            "相対週別CSV",
        )
    st.header("判定変更で追加された販売集約")
    if items.empty:
        st.info(
            "追加週はありません。標準判定で除外された条件を変更すると、該当する集約を確認できます。"
        )
    else:
        st.caption(
            f"追加週がある {len(items):,} 集約のうち、標準で一度も該当しなかった集約は {items.new_item.sum():,} 件です。"
        )
        if st.checkbox("初めて該当した集約のみ", key="t_new"):
            items = items[items.new_item]
            weeks = weeks[weeks.new_item]
        st.dataframe(items.rename(columns=LABELS), hide_index=True, width="stretch")
        with st.expander("追加週と標準判定理由を確認"):
            st.dataframe(weeks.rename(columns=LABELS), hide_index=True, width="stretch")
        a, b = st.columns(2)
        with a:
            _download(items, "added_items", "追加集約CSV")
        with b:
            _download(weeks, "added_weeks", "追加週CSV")
    st.caption(
        "グラフ右上のカメラからPNGを保存できます。指数は操作履歴や実際の数量増減を示すものではありません。計画ピークは実需ピークとは限りません。"
    )
