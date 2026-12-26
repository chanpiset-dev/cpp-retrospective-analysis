"""画面⑤との往復、候補一覧、全体代表との比較。"""

from html import escape

import pandas as pd
import streamlit as st
from dashboard.components.charts import draw
from dashboard.components.review_chart import comparison
from dashboard.components.sidebar import PAGES
from dashboard.data_logic import ITEM
from dashboard.logic.classification import classify
from dashboard.logic.drilldown import axis_mode, choices, weekly
from dashboard.logic.review import ALL, FLAGS, SORT, align, candidates, condition, queue


def enter(key, mode, group, reason, top, limits, tab):
    state = st.session_state
    saved = {
        k: state[k]
        for k in state
        if k.startswith(("p5_", "pat_mode_", "filter_"))
        and not k.endswith(("全選択", "全解除"))
    }
    state.update(
        page=PAGES[3],
        drill_key=key,
        drill_origin=(
            saved,
            tab,
            state.scenario,
            state.get("pat_choice"),
            state.get("pat_scope"),
        ),
        drill_init=(mode, group, reason, top, limits),
    )
    state.pop("drill_preview", None)


def back():
    state = st.session_state
    saved, tab, s, choice, scope = state.pop("drill_origin")
    state.update(saved)
    state.update(
        page=PAGES[4],
        scenario=s,
        pat_choice=choice,
        pat_scope=scope,
        t_flat=s.include_flat,
        t_promo=s.include_promo,
        pat_return=tab,
    )
    state.pop("drill_preview", None)


def link(rows, mode, group, tab):
    if rows.empty:
        return
    labels = choices(rows)
    a, b = st.columns([4, 1])
    key = a.selectbox(
        "個別に確認する販売集約",
        list(labels),
        format_func=labels.get,
        key=f"p5_pick_{tab}",
    )
    b.write("")
    b.button(
        "④で開く",
        key=f"open_{tab}",
        on_click=enter,
        args=(key, mode, group, ALL, 3, {}, tab),
        width="stretch",
    )


def controls(pop, filters):
    s = st.session_state
    if "drill_init" in s:
        mode, group, reason, top, limits = s.pop("drill_init")
        s.update(
            drill_rule=group if mode == "pattern" else ALL,
            drill_cluster=group if mode == "cluster" else ALL,
            drill_reason=reason,
            drill_limits=limits,
            drill_top=top,
            drill_basis=mode,
        )
    v = pop.view(filters, s.get("drill_basis", "cluster"))
    limits = s.get("drill_limits") or {
        "min_qty": max(0.01, float(v.items.plan_qty.quantile(0.75)))
    }
    d = candidates(v, s.get("drill_top", 3), limits)
    reasons = list(dict.fromkeys(r for values in d.reasons for r in values))

    def box(col, label, vals, key):
        options = [ALL, *vals]
        if s.get(key, ALL) not in options:
            s[key] = ALL
            st.caption(f"{label} は現在の対象にないため解除しました。")
        return col.selectbox(label, options, key=key)

    with st.expander("パターン・候補で絞り込む", expanded=bool(s.get("drill_origin"))):
        a, b, c = st.columns([1.4, 1, 1.3])
        rule = box(a, "初期 × ピーク", sorted(d.pattern.unique()), "drill_rule")
        group = box(b, "クラスター", sorted(d.cluster.unique()), "drill_cluster")
        reason = box(
            c, "抽出理由", [*FLAGS, "全ヒアリング候補", *reasons], "drill_reason"
        )
        basis = "ルール分類" if s.get("drill_basis") == "pattern" else "クラスター"
        st.caption(
            f"候補は{basis}ごとに上位{s.get('drill_top', 3)}件。数量下限 {limits['min_qty']:,.2f} ｜ 通常・非販促 {limits.get('min_normal_share', 0.8):.0%}以上・{limits.get('min_run', 4)}週以上 ｜ 低頻度 {limits.get('max_adjusted_rate', 0.1):.0%}以下 ｜ 除外 {limits.get('min_excluded_share', 0.5):.0%}以上"
        )
    order = st.selectbox("並べ替え", list(SORT), key="drill_order")
    return queue(d, rule, group, reason, order)


def move(key):
    st.session_state.update(drill_key=key, drill_picker=key)
    st.session_state.pop("drill_preview", None)


def navigation(keys, key, medoid):
    idx = keys.index(key)
    a, b, c, e = st.columns([1, 1, 1, 1.4])
    a.button(
        "← 前の品番",
        disabled=idx == 0,
        on_click=move,
        args=(keys[max(0, idx - 1)],),
        width="stretch",
    )
    b.markdown(f"**{idx + 1} / {len(keys)} 集約**")
    c.button(
        "次の品番 →",
        disabled=idx + 1 == len(keys),
        on_click=move,
        args=(keys[min(len(keys) - 1, idx + 1)],),
        width="stretch",
    )
    if medoid in keys:
        e.button(
            "代表品番へ",
            disabled=medoid == key,
            on_click=move,
            args=(medoid,),
            width="stretch",
        )
    else:
        e.button(
            "範囲外の代表を表示" if medoid else "代表なし",
            disabled=medoid is None,
            on_click=st.session_state.update,
            args=({"drill_preview": key},),
            width="stretch",
        )


def compare_items(raw, row, rep, scenario, title):
    if rep is None:
        st.caption("意思入れなし群のため代表と距離は未定義です。")
        return
    if row.is_medoid:
        st.caption("選択中の集約がこの群の代表です。")
        return
    if not st.toggle("代表品番と比較", key="drill_compare"):
        return
    st.header(f"代表との比較 ｜ {rep.bu_name} ・ {rep.yrssn} ・ {rep.sls_sum_id}")
    a, b = st.columns(2)
    ref = a.radio("比較の基準", ["販売開始週", "計画ピーク週"], horizontal=True)
    normalized = b.checkbox("各品番の最大計画数量を100%にする", True)
    population = classify(raw, scenario)
    parts = []
    anchors = []
    for i, item in enumerate([row, rep]):
        w = weekly(population, tuple(item[k] for k in ITEM))
        peak = None
        if ref == "計画ピーク週":
            peaks = w.loc[w.is_peak_week, "sales_week"].tolist()
            peak = (
                peaks[0]
                if len(peaks) == 1
                else st.selectbox(
                    f"{item.sls_sum_id} の基準ピーク",
                    peaks,
                    format_func=lambda x: x.strftime("%Y-%m-%d"),
                    key=f"drill_peak_{i}_{item.sls_sum_id}",
                )
            )
        if peak is not None:
            anchors.append(peak.strftime("%Y-%m-%d"))
        parts.append(align(w, peak))
    mode = axis_mode(pd.concat(parts).adjst_val, "自動")
    caption = (
        title
        + "<br>"
        + escape(
            f"代表 {rep.sls_sum_id} ｜ {rep.bu_name} ・ {rep.yrssn} ・ {rep.dept_cd_name} ・ {rep.core_category} ｜ {rep.pattern}"
        )
    )
    if anchors:
        caption += "<br>基準ピーク ｜ 選択 " + anchors[0] + " ・ 代表 " + anchors[1]
    extra = caption.count("<br>") * 24
    draw(
        comparison(parts, mode, normalized, ref),
        f"compare_{row.sls_sum_id}_{rep.sls_sum_id}",
        caption,
        570 + extra,
        top_margin=98 + extra,
    )
    st.caption(
        "星は計画ピーク。欠週は線を切り、極端な指数は対称対数で表示。代表は全事業・全シーズンで固定。"
    )
    names = {
        "week_rate": "意思入れ率",
        "up_rate": "上方率",
        "down_rate": "下方率",
        "intent_run": "最長連続週",
        "initial_share": "初期構成比",
        "later_share": "5週目以降構成比",
        "median_idx": "指数中央値",
        "index_iqr": "指数IQR",
        "launch_week_rate": "初期の率",
        "peak_week_rate": "ピーク周辺の率",
    }
    frame = (
        pd.DataFrame({"選択": row[list(names)], "代表": rep[list(names)]})
        .astype(float)
        .rename(index=names)
    )
    frame["差（選択−代表）"] = frame["選択"] - frame["代表"]
    st.caption("率・構成比は0〜1。指数IQRは意思入れあり週の指数の四分位範囲です。")
    st.dataframe(frame, width="stretch")
    data = pd.concat(
        [
            d.assign(
                role=label,
                reference=ref,
                pattern=item.pattern,
                cluster=item.cluster,
                scenario=condition(scenario),
            )
            for d, item, label in zip(parts, [row, rep], ["選択", "代表"])
        ]
    )
    for label, suffix, df in [
        ("比較波形CSV", "weekly", data),
        (
            "特徴量CSV",
            "features",
            frame.rename_axis("指標")
            .reset_index()
            .assign(
                選択ID=row.sls_sum_id,
                代表ID=rep.sls_sum_id,
                判定条件=condition(scenario),
                クラスター=row.cluster,
            ),
        ),
    ]:
        st.download_button(
            label,
            df.to_csv(index=False).encode("utf-8-sig"),
            f"cpp_{row.sls_sum_id}_{rep.sls_sum_id}_{suffix}.csv",
            "text/csv",
        )
