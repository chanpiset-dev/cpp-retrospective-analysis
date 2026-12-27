"""画面⑤ Tab 2。表示条件を変えても全体の座標は再計算しない。"""

from functools import partial
from html import escape

import streamlit as st
from dashboard.components.charts import draw
from dashboard.components.projection_chart import BY, scatter
from dashboard.data_logic import ITEM
from dashboard.logic.drilldown import choices
from dashboard.logic.projection import METHODS, project

from . import review


@st.cache_data(
    max_entries=12,
    show_spinner="全体の座標を計算中です。UMAPの初回は時間がかかります。",
)
def coordinates(token, scenario, method, _model):
    # k は割当だけを変え、前処理と距離には影響しない。
    return project(_model, method)


def select_point(widget, keys):
    pts = st.session_state[widget].selection.points
    if pts:
        st.session_state.p5_map_item = keys[pts[-1]["customdata"][0]]


def render(model, items, context, token, csv):
    a, b, c = st.columns([1.4, 1, 1])
    method = a.radio("2次元表示", METHODS, horizontal=True, key="p5_projection")
    color = b.selectbox("色分け", list(BY), key="p5_color")
    bubble = c.toggle("面積を計画数量に合わせる", key="p5_size")
    active = items.adjusted.gt(0)
    note = f"表示 {active.sum():,} / {len(items):,} 集約　｜　全期間の意思入れなし {sum(~active):,} 集約は座標なし"
    st.caption(note + "　｜　★ 全体代表")
    if not active.any():
        st.info(
            "選択範囲に意思入れありの集約がありません。下の構成比をご確認ください。"
        )
        return
    try:
        projection = coordinates(token, st.session_state.scenario, method, model)
    except (ImportError, ValueError, RuntimeError, MemoryError) as e:
        st.warning(
            f"{method} の表示を準備できません。{e} 別の手法または依存ライブラリを確認してください。"
        )
        return
    full = projection.visible(model.items).dropna(subset=["x"])
    output = projection.visible(items)
    output["same_xy"] = output.groupby(["x", "y"]).x.transform("size")
    visible = output.dropna(subset=["x"])
    fig = scatter(full, visible, method, color, bubble, projection)
    metric = ""
    if method == "PCA":
        metric = f"累積寄与率 {projection.ratios.iloc[:2, 0].sum():.1%}"
    elif method == "MDS":
        metric = f"Stress-1 {projection.stress:.3f}"
    else:
        metric = "近傍の類似性を表示"
    title = f"{method}　｜　{color}別　・　{metric}　・　★ 代表" + (
        "　・　面積は計画数量" if bubble else ""
    )
    subtitle = escape(context).replace("\n", "<br>")
    title += f"<br><span style='font-size:12px;color:#b8c6d8'>{subtitle}</span>"
    widget = f"pat_map_{method}_{BY[color]}_{'qty' if bubble else 'fixed'}"
    keys = output[ITEM].apply(tuple, axis=1).tolist()
    margin = 110 + context.count("\n") * 18 + 24 * (visible[BY[color]].nunique() // 7)
    draw(
        fig,
        widget,
        title,
        margin + 420,
        top_margin=margin,
        on_select=partial(select_point, widget, keys),
        selection_mode="points",
    )
    st.caption(
        "点をクリック、または重なる品番を下で検索。全体の座標を固定しています。図上の距離や分離は元の多次元空間と異なります。"
    )
    labels = choices(visible)
    state = st.session_state
    if state.get("p5_map_item") not in labels:
        state.p5_map_item = None
    a, b, c = st.columns([4, 1.1, 1])
    key = a.selectbox(
        "散布図の品番",
        list(labels),
        index=None,
        key="p5_map_item",
        format_func=labels.get,
        label_visibility="collapsed",
        placeholder="販売集約ID・事業・部門・カテゴリで検索",
    )
    if key is not None:
        row = output.iloc[keys.index(key)]
        b.button(
            "④で開く",
            key="map_drill",
            on_click=review.enter,
            args=(key, "cluster", row.cluster, review.ALL, 3, {}, 1),
            width="stretch",
        )
    else:
        b.button("④で開く", key="map_drill", disabled=True, width="stretch")
    with c:
        csv(
            output.assign(
                method=method, k=model.selected_k, stress_1=projection.stress
            ),
            "map_" + method,
        )
    with st.expander("座標の読み方・全体の診断値"):
        st.write(
            "分類は元の特徴量で固定。CSVは選択範囲の全件を含み、意思入れなしは座標が空欄です。代表の星には視認用の最小サイズがあります。"
        )
        if method == "PCA":
            st.caption(
                "寄与率は元の分散を説明する割合。負荷量は採用した前処理後の特徴量と主成分得点の相関です。"
            )
            left, right = st.columns(2)
            with left:
                st.dataframe(projection.ratios.style.format("{:.1%}"))
                csv(
                    projection.ratios.rename_axis("主成分").reset_index(),
                    "pca_variance",
                )
            with right:
                st.dataframe(projection.loadings.style.format("{:.3f}"))
                csv(
                    projection.loadings.rename_axis("特徴量").reset_index(),
                    "pca_loadings",
                )
        elif method == "MDS":
            st.write(
                f"Stress-1 = {projection.stress:.4f}。元のマンハッタン距離と平面上の距離のずれを表し、0に近いほど忠実です。"
            )
        else:
            st.write(
                "UMAPは近い品番の関係を重視します。離れた群の距離・面積や軸の向きに業務上の意味を付けないでください。"
            )
