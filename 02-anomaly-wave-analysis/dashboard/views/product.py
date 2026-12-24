"""画面③ 事業・部門・カテゴリから販売集約へ。"""

import inspect
import math
from functools import partial

import pandas as pd
import streamlit as st
from dashboard.components.charts import draw
from dashboard.components.product_charts import (
    bubbles,
    department_fig,
    gap_fig,
    pct,
    period_fig,
)
from dashboard.components.sidebar import PAGES
from dashboard.data_logic import ITEM
from dashboard.logic.metrics import PERIODS, summary
from dashboard.logic.product import (
    KEY,
    focus,
    item_list,
    product_data,
    scale_for,
    totals,
)

from .overview import NAMES, cards

LABELS = {
    **NAMES,
    "dept_cd_name": "部門",
    "core_category": "コアカテゴリ",
    "sls_sum_id": "販売集約ID",
    "snapshot_week": "評価断面",
    "gap_pt": "差（pt）",
    "other_rate": "他カテゴリ率",
    "target_rate": "比較対象率",
    "comparable_bu": "比較事業数",
    "comparable_weeks": "比較対象の集約×週",
    "period_id": "期間",
}


def export(d, key):
    scenario = st.session_state.scenario
    filters = st.session_state.product_context[0]
    result = d.rename(columns=LABELS).assign(
        対象事業コード=" / ".join(map(str, filters.businesses)),
        限定売変を含む=scenario.include_promo,
        同値連続を含む=scenario.include_flat,
    )
    st.download_button(
        "CSVを保存",
        result.to_csv(index=False).encode("utf-8-sig"),
        f"cpp_{key}.csv",
        "text/csv",
        key="csv_" + key,
    )


def table(d, key, **kwargs):
    if "placeholder" in inspect.signature(st.dataframe).parameters:
        kwargs["placeholder"] = "—"
    labels = d.rename(columns=LABELS)
    config = {
        LABELS[k]: st.column_config.NumberColumn(format="percent")
        for k in [
            "item_rate",
            "week_rate",
            "up_share",
            "down_share",
            "other_rate",
            "target_rate",
        ]
        if k in d
    }
    return st.dataframe(
        labels,
        width="stretch",
        hide_index=True,
        key=key,
        column_config=config,
        **kwargs,
    )


def choose(key):
    state = st.session_state
    state.product_key = key
    state.pop("drill_key", None)
    state.product_version += 1


def bubble_click(widget):
    points = st.session_state[widget].selection.points
    if points:
        choose(tuple(points[-1]["customdata"][:3]))


def open_item(key):
    st.session_state.update(drill_key=key, page=PAGES[3])


def drill(target):
    key = st.session_state.get("drill_key")
    if key is not None:
        matched = target.loc[target[ITEM].eq(list(key)).all(axis=1)]
        if len(matched):
            r = matched.iloc[0]
            st.write(
                f"{r.bu_name} ／ {r.yrssn} ／ {r.dept_cd_name} ／ {r.core_category}"
            )
            st.subheader(f"販売集約ID　{r.sls_sum_id}")
        else:
            st.info("選択した集約は現在の条件の対象外です。")
    st.info("個別波形と週別明細は Phase 6 で追加予定です。")
    st.button(
        "商品属性分析に戻る",
        on_click=st.session_state.update,
        args=({"page": PAGES[2]},),
    )


def detail(target, visible, gaps, key):
    season, dept, category = key
    sub = focus(target, key)
    m = summary(sub)
    st.header(f"{season}　／　{dept}　／　{category}")
    cards(m)
    st.caption(
        f"計画数量 {m['plan_qty']:,.1f}　｜　下方割合 {pct(m['down_share'])}　｜　全期間"
    )
    if m["items"] < 5:
        st.warning("5集約未満です。割合とともに分子・分母を確認してください。")
    periods = totals(focus(visible, key), ["period_id"])
    # 比較先は全カテゴリを残したまま計算済み。横棒は同じ部門の各カテゴリを表示。
    compare = gaps[gaps.yrssn.eq(season) & gaps.dept_cd_name.eq(dept)].sort_values(
        "gap_pt"
    )
    row = focus(compare, key).iloc[0]
    a, b = st.columns(2)
    with a:
        draw(
            period_fig(periods), "product_periods", "時期別の意思入れ率と上方割合", 345
        )
        st.caption(
            "初期4週とピーク±2週は重複する場合があります。分母が0の割合は算出不可です。"
        )
        full = periods.set_index("period_id").reindex(range(3)).reset_index()
        full["period_id"] = list(PERIODS)
        export(
            full.assign(yrssn=season, dept_cd_name=dept, core_category=category),
            "product_periods",
        )
    with b:
        draw(
            gap_fig(compare),
            "product_gap",
            "同部門の他カテゴリとの差（全期間）",
            max(345, 110 + len(compare) * 32),
        )
        if pd.isna(row.gap_pt):
            st.info("比較対象なし。同じ事業・季・部門に他カテゴリがありません。")
        else:
            st.write(
                f"{category} {row.target_rate:.1%}　／　他 {row.other_rate:.1%}　 **{row.gap_pt:+.1f} pt**"
            )
            st.caption(
                f"比較可能な {int(row.comparable_bu)} 事業のみ。対象の {int(row.comparable_weeks):,} 集約×週で加重平均。"
            )
        export(compare, "product_gap")
    st.header("販売集約一覧")
    items = item_list(sub)
    keys = list(items[ITEM].itertuples(index=False, name=None))
    state = st.session_state
    token = f"item_{state.product_version}"

    def select_item():
        rows = state[token].selection.rows
        state.drill_key = keys[rows[0]] if rows else None

    table(
        items.drop(columns=["snapshot_week", "bu_cd", "dept_cd_name", "core_category"]),
        token,
        on_select=select_item,
        selection_mode="single-row",
        height=260,
    )
    selected = state.get("drill_key")
    a, b = st.columns(2)
    with a:
        export(items, "product_items")
    with b:
        if selected in keys:
            st.button(
                f"個別集約分析へ　{items.loc[keys.index(selected), 'bu_name']} ／ {selected[-1]} →",
                type="primary",
                on_click=open_item,
                args=(selected,),
            )
        else:
            st.caption("一覧から1行選択すると、個別集約分析へ進めます。")


def render(target, peers, raw, filters):
    state = st.session_state
    state.setdefault("product_version", 0)
    scope = (
        target.bu_name.iloc[0]
        if len(filters.businesses) == 1
        else (
            "全事業合算"
            if len(filters.businesses) == raw.bu_cd.nunique()
            else "選択事業合算"
        )
    )
    points, visible, gaps = product_data(target, peers)
    keys = list(points[KEY].itertuples(index=False, name=None))
    if state.get("product_context") != (filters, state.scenario):
        state.product_context = (filters, state.scenario)
        choose(state.get("product_key") if state.get("product_key") in keys else None)
    if state.get("product_key") not in keys and state.get("product_key") is not None:
        choose(None)
    chosen = state.get("product_key")
    version = state.product_version
    st.header("コアカテゴリ別の広がりと頻度")
    st.caption(
        f"{scope}　｜　1点は部門 × コアカテゴリ。面積は計画数量に比例し、同じ事業範囲で全季共通です。事業間で面積は比較できません。"
    )
    scale = scale_for(raw, filters.businesses)
    ymax = max(0.1, math.ceil(points.week_rate.max() * 10) / 10)
    seasons = filters.seasons
    for i in range(0, len(seasons), 2):
        chunk = seasons[i : i + 2]
        for col, season in zip(st.columns(len(chunk)), chunk):
            g = points[points.yrssn.eq(season)]
            extra = 22 * max(0, math.ceil(g.dept_cd_name.nunique() / 6) - 1)
            widget = f"bubble_{season}_{version}"
            with col:
                fig = bubbles(
                    g, scope, scale, sorted(raw.dept_cd_name.unique()), chosen, ymax
                )
                draw(
                    fig,
                    widget,
                    f"{season}　｜　{scope}",
                    max(420, 180 + 27 * g.core_category.eq("UT").sum()) + extra,
                    top_margin=80 + extra,
                    on_select=partial(bubble_click, widget),
                    selection_mode="points",
                )
    st.caption(
        "破線は各季の表示対象全体の率。色は部門、黄色ラベルはUTです。点をクリックするか、下の検索で選択してください。"
    )
    left, right = st.columns([4, 1])
    with left:
        search = f"search_{version}"

        def sync():
            choose(state[search])

        st.selectbox(
            "カテゴリ検索",
            keys,
            index=keys.index(chosen) if chosen else None,
            format_func=lambda k: " ／ ".join(map(str, k)),
            placeholder="シーズン・部門・カテゴリで検索",
            label_visibility="collapsed",
            key=search,
            on_change=sync,
        )
    right.button("選択解除", on_click=choose, args=(None,), width="stretch")
    if chosen:
        detail(target, visible, gaps, chosen)
    st.header("部門別の意思入れあり集約率")
    depts = totals(
        visible[visible.period_id.eq(0)], ["yrssn", "bu_name", "dept_cd_name"]
    )
    for season, g in depts.groupby("yrssn"):
        draw(
            department_fig(g),
            f"department_{season}",
            str(season) + "　｜　部門 × 事業",
            max(295, 120 + 36 * g.dept_cd_name.nunique()),
        )
    export(depts, "departments")
    st.header("カテゴリ集計表")
    default = 1 if len(filters.businesses) == 1 else 5
    state.setdefault(f"minimum_{default}", default)
    minimum = st.number_input(
        "最低対象集約数（この表のみ）",
        min_value=1,
        value=None,
        key=f"minimum_{default}",
    )
    ranking = points[points["items"] >= (minimum or default)].sort_values(
        "item_rate", ascending=False
    )
    st.caption(
        "列見出しで並べ替えられます。5集約未満の割合は件数と併せて確認してください。"
    )
    if ranking.empty:
        st.info("対象なし。最低対象集約数を下げてください。")
    else:
        table(ranking, "category_rank")
        export(ranking, "categories")
