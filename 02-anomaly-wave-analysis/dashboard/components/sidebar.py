"""5画面で共有するサイドバー。"""

import streamlit as st
from dashboard.data_logic import Filters
from dashboard.logic.classification import Scenario

PAGES = [
    "全体サマリー",
    "時期・方向分析",
    "商品属性分析",
    "個別集約分析",
    "意思入れパターン分析",
]
UT = ["すべて", "UT", "UT以外"]


def reset():
    st.session_state.pat_epoch = st.session_state.get("pat_epoch", 0) + 1
    st.session_state.pop("pat_choice", None)
    st.session_state.update(
        product_key=None, drill_key=None, product_context=None, minimum_1=1, minimum_5=5
    )
    for key in list(st.session_state):
        if (
            key.startswith(("filter_", "overview_", "drill_", "p5_"))
            or key == "scenario"
        ):
            del st.session_state[key]
    # 削除だけでは次の再実行でブラウザ側の選択値が復活する。
    st.session_state.update(
        filter_ut=UT[0],
        t_promo=False,
        t_flat=False,
        t_mode="意思入れ率・方向",
        t_direction="両方向",
        t_index="中央値",
        t_new=False,
        t_overlay=True,
        overview_rate="意思入れあり集約率",
        overview_mode="件数",
        overview_period="全期間",
    )


def multi(label, options, name, labels=None):
    key = "filter_" + name
    state = st.session_state
    if key not in state:
        state[key] = options.copy()
    elif not set(state[key]).issubset(options):
        state[key] = [v for v in state[key] if v in options]
    selected = state[key]
    detail = "すべて" if len(selected) == len(options) else f"{len(selected)}件"
    with st.expander(label):
        st.caption(f"選択中　{detail}")
        for col, title, values in zip(
            st.columns(2), ["全選択", "全解除"], [options, []]
        ):
            col.button(
                title,
                key=key + title,
                on_click=state.update,
                args=({key: values},),
                width="stretch",
            )
        return tuple(
            st.multiselect(
                label,
                options,
                key=key,
                format_func=(labels or {}).get if labels else str,
                label_visibility="collapsed",
            )
        )


def sidebar(x):
    state = st.session_state
    state.setdefault("page", PAGES[0])
    state.setdefault("scenario", Scenario())
    with st.sidebar:
        st.markdown("### CPP ｜ 意思入れ分析")
        for i, page in enumerate(PAGES, 1):
            st.button(
                f"{i:02}　{page}",
                key=f"nav_{i}",
                type="primary" if state.page == page else "secondary",
                width="stretch",
                on_click=state.update,
                args=({"page": page},),
            )
        st.markdown("#### 分析条件")
        names = dict(zip(x.bu_cd, x.bu_name))
        bu = multi("事業", sorted(names), "bu", names)
        seasons = multi("シーズン", sorted(x.yrssn.unique()), "season")
        departments = multi("部門", sorted(x.dept_cd_name.unique()), "dept")
        categories = multi("コアカテゴリ", sorted(x.core_category.unique()), "category")
        ut = st.radio("UT区分", UT, key="filter_ut", horizontal=True)
        st.button("条件を初期化", on_click=reset, width="stretch")
        st.button(
            "データを再取得",
            on_click=state.update,
            args=({"refresh": True},),
            width="stretch",
        )
    return Filters(
        bu, seasons, departments, categories, dict(zip(UT, [None, True, False]))[ut]
    )
