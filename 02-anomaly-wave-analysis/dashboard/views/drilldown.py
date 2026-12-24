"""画面④。表示変更は集約の全週と元の判定を保持する。"""

from html import escape
from unicodedata import east_asian_width

import streamlit as st
from dashboard.components.charts import draw
from dashboard.components.drilldown_charts import LAYERS, REASONS, waveform
from dashboard.components.sidebar import PAGES
from dashboard.logic.drilldown import AXES, axis_mode, choices, export_frame, weekly


def chart_title(row, mode):
    """PNGにも属性を残す。全角を2文字分として、長い属性名は省略せず折り返す。"""
    lines = []
    for text in (
        f"{row.sls_sum_id} ｜ {row.bu_name} ・ {row.yrssn} ｜ 週別計画と指数（{mode}）",
        f"部門　{row.dept_cd_name}　｜　コアカテゴリ　{row.core_category}",
    ):
        start = width = 0
        for i, char in enumerate(text):
            size = 2 if east_asian_width(char) in "WF" else 1
            if width + size > 62:
                lines.append(text[start:i])
                start, width = i, 0
            width += size
        lines.append(text[start:])
    return "<br>".join(escape(line, quote=False) for line in lines)


def render(target):
    state = st.session_state
    left, right = st.columns([3, 1])
    right.button(
        "商品属性分析に戻る",
        on_click=state.update,
        args=({"page": PAGES[2]},),
        width="stretch",
    )
    if target.empty:
        st.info("対象なし。サイドバーで分析条件を変更してください。")
        return
    labels = choices(target)
    options = list(labels)
    current = state.get("drill_key")
    if current not in labels:
        if current is not None:
            st.info(
                "選択中の集約は現在の条件の対象外です。別の集約を検索してください。"
            )
        current = None
    if state.get("drill_picker") != current:
        state.drill_picker = current

    def select():
        state.drill_key = state.drill_picker

    key = left.selectbox(
        "販売集約IDを検索",
        options,
        format_func=labels.get,
        index=None,
        placeholder=f"販売集約ID・事業・シーズン・部門・カテゴリから検索（{len(options):,} 集約）",
        label_visibility="collapsed",
        key="drill_picker",
        on_change=select,
    )
    if key is None:
        st.info("販売集約を選択するか、商品属性分析の一覧から開いてください。")
        return
    d = weekly(target, key)
    r = d.iloc[0]
    st.subheader(
        f"{r.sls_sum_id}　｜　{r.bu_name} ・ {r.yrssn} ・ {r.dept_cd_name} ・ {r.core_category}"
    )
    counts = [
        ("補正後計画数量", f"{d.sls_qty.sum():,.1f}"),
        ("意思入れあり", f"{d.is_adjusted_scenario.sum()} / {len(d)} 週"),
        ("上方 ／ 下方", f"{d.up.sum()} ／ {d.down.sum()} 週"),
        ("計画ピーク", f"{d.is_peak_week.sum()} 週"),
        ("標準から追加", f"+{d.added.sum()} 週"),
    ]
    st.markdown(
        '<div class="kpis">'
        + "".join(
            f'<div class="kpi"><span>{k}</span><b style="font-size:23px">{v}</b></div>'
            for k, v in counts
        )
        + "</div>",
        unsafe_allow_html=True,
    )
    a, b = st.columns([1, 2])
    axis = a.radio("指数軸", AXES, horizontal=True, key="drill_axis")
    with b.expander("グラフの表示設定"):
        layers = st.multiselect(
            "表示する項目", LAYERS, default=list(LAYERS), key="drill_layers"
        )
    mode = axis_mode(d.adjst_val, axis)
    if mode == "対称対数":
        st.caption(
            ("0以下を含むため" if axis == "対数" else "最大指数が5を超えるため")
            + "、絶対値1まで線形、それ以上は対数で表示します。目盛りは元の指数です。"
        )
    title = chart_title(r, mode)
    extra = 24 * title.count("<br>")
    draw(
        waveform(d, mode, layers),
        f"individual_{r.sls_sum_id}",
        title,
        600 + extra,
        top_margin=92 + extra,
    )
    if "標準判定帯" in layers or "選択判定帯" in layers:
        st.markdown(
            "　 ".join(
                f'<span style="color:{color}">■</span> {label}'
                for label, color in REASONS.items()
            ),
            unsafe_allow_html=True,
        )
    st.caption(
        "青は販売初期4週、黄は補正後計画のピーク±2週、紫は評価期間内の同値3週以上。限定・売変は判定の優先順位にかかわらず表示します。"
    )
    st.caption(
        "標準判定は期間外を含む元の判定です。期間内連続週数は観測できる範囲だけを数えます。補正前の数量は取得・推定していません。"
    )
    st.header("週別詳細")
    full = export_frame(d, state.scenario)
    changed = st.checkbox("判定理由が変わった週のみ表示", key="drill_changes")
    shown = full.loc[d.changed] if changed else full
    if shown.empty:
        st.info("判定理由の変更はありません。")
    else:
        st.dataframe(
            shown.loc[:, "対象週":"ピーク周辺"],
            hide_index=True,
            width="stretch",
            column_config={
                "標準判定理由": st.column_config.TextColumn(width=140),
                "選択判定理由": st.column_config.TextColumn(width=140),
                "対象週": st.column_config.DateColumn(pinned=True),
            },
        )
    st.download_button(
        "全週のCSVを保存",
        full.to_csv(index=False).encode("utf-8-sig"),
        "cpp_individual.csv",
        "text/csv",
    )
    st.caption(
        "グラフ右上のカメラでPNGを保存できます。CSVは表示設定にかかわらず全週の元の数値を出力します。"
    )
