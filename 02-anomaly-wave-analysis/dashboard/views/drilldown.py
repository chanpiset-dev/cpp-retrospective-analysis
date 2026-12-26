"""画面④。表示変更は集約の全週と元の判定を保持する。"""

from html import escape
from unicodedata import east_asian_width

import streamlit as st
from dashboard.components.charts import draw
from dashboard.components.drilldown_charts import LAYERS, REASONS, waveform
from dashboard.components.sidebar import PAGES
from dashboard.data_logic import ITEM
from dashboard.logic.classification import classify
from dashboard.logic.drilldown import AXES, axis_mode, choices, export_frame, weekly
from dashboard.logic.review import condition

from . import review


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


def render(target, raw, filters, patterns):
    state = st.session_state
    origin = state.get("drill_origin")
    if origin:
        st.button("⑤ パターン分析に戻る", on_click=review.back)
    else:
        st.button(
            "商品属性分析に戻る", on_click=state.update, args=({"page": PAGES[2]},)
        )
    if target.empty:
        st.info("対象なし。サイドバーで分析条件を変更してください。")
        return
    token = patterns.fingerprint(raw)
    scope = (token, state.scenario)
    if state.get("pat_scope") != scope:
        state.update(pat_scope=scope, pat_choice=None)
    model_scope = (scope, state.get("pat_choice"))
    if state.get("drill_model", model_scope) != model_scope:
        state.drill_cluster = "すべて"
        state.pop("drill_preview", None)
        st.caption("判定またはモデルが変わったため、群の指定を解除しました。")
    state.drill_model = model_scope
    try:
        result, pop = patterns.models(
            token, state.scenario, state.get("pat_choice"), raw
        )
    except (ValueError, RuntimeError) as error:
        st.error(f"分類できませんでした。{error}")
        return
    rows = review.controls(pop, filters)
    if rows.empty:
        st.info("対象なし。分類または抽出理由を変更してください。")
        return
    labels = choices(rows)
    left = st.container()
    options = list(labels)
    current = state.get("drill_key")
    if current is None:
        current = options[0]
    if current not in labels:
        if current is not None:
            st.info(
                "選択中の集約は現在の条件の対象外です。別の集約を検索してください。"
            )
        current = None
    if state.get("drill_picker") != current:
        state.drill_picker = current

    def select():
        state.pop("drill_preview", None)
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
    state.drill_key = key
    selected = rows.set_index(ITEM).loc[key]
    by_id = pop.items.set_index(ITEM)
    group = selected.cluster
    medoids = by_id[by_id.cluster.eq(group) & by_id.is_medoid]
    medoid = medoids.index[0] if len(medoids) else None
    rep = medoids.reset_index().iloc[0] if medoid else None
    preview = state.get("drill_preview") == key and medoid and medoid not in labels
    if preview:
        st.info("絞り込み範囲外の全体代表を一時表示しています。")
        st.button("元の品番に戻る", on_click=review.move, args=(key,))
        key = medoid
        d = weekly(classify(raw, state.scenario), key)
    else:
        review.navigation(options, key, medoid)
        d = weekly(target, key)
    item = by_id.loc[[key]].reset_index().iloc[0]
    base = patterns.baseline(token, raw).set_index(ITEM).loc[key]
    hint = result.profiles.set_index("cluster").loc[group, "hint"]
    distance = "対象なし" if rep is None else f"{item.distance:.3f}"
    reasons = "全体代表" if preview else " ・ ".join(selected.reasons) or "該当なし"
    r = d.iloc[0]
    st.subheader(
        f"{r.sls_sum_id}　｜　{r.bu_name} ・ {r.yrssn} ・ {r.dept_cd_name} ・ {r.core_category}"
    )
    st.markdown(
        f"**{item.pattern}**　｜　{group} ・ {hint}　｜　"
        + ("代表品番" if item.is_medoid else f"代表距離 {distance}")
    )
    with st.expander("標準判定との比較・ヒアリング候補の理由"):
        st.write(
            f"標準　{base.pattern}（{base.week_rate:.1%}） → 選択　{item.pattern}（{item.week_rate:.1%}）"
        )
        st.write("候補理由　" + reasons)
        st.caption(
            "分類は初期 × ピーク。群番号は判定ごとに独立し、代表距離は全体の同一群内で比較します。"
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
    metadata = escape(f"{item.pattern} ｜ {group} ｜ {condition(state.scenario)}")
    title = chart_title(r, mode) + "<br>" + metadata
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
    review.compare_items(
        raw, item, rep, state.scenario, chart_title(r, "代表比較") + "<br>" + metadata
    )
    st.header("週別詳細")
    full = export_frame(d, state.scenario).assign(
        標準分類=base.pattern,
        選択分類=item.pattern,
        クラスター=group,
        代表距離=item.distance,
        候補理由=reasons,
    )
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
        f"cpp_individual_{r.sls_sum_id}.csv",
        "text/csv",
    )
    st.caption(
        "グラフ右上のカメラでPNGを保存できます。CSVは表示設定にかかわらず全週の元の数値を出力します。"
    )
