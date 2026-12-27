"""画面⑤。学習は共通条件の適用前、各タブの集計は適用後。"""

import hashlib
import inspect
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dashboard.components import pattern_charts as charts
from dashboard.components.charts import BLUE, PURPLE, TEAL, draw
from dashboard.components.drilldown_charts import LAYERS, waveform
from dashboard.data_logic import ITEM
from dashboard.logic import pattern_business as business
from dashboard.logic import pattern_clusters as clusters
from dashboard.logic.drilldown import axis_mode, choices, weekly
from dashboard.logic.pattern_features import cluster_input, features
from dashboard.logic.pattern_summary import compare, select
from dashboard.logic.review import condition

from . import projection, review
from .drilldown import chart_title
from .timing import LABELS

TABS = [
    "パターン全体像",
    "クラスタリング分析",
    "商品属性・影響度",
    "ヒアリング候補・指数安定商品",
]
LABEL = {
    **LABELS,
    "group": "分類",
    "cluster": "群",
    "pattern": "初期 × ピーク",
    "standard_pattern": "標準分類",
    "reason": "抽出理由",
    "rate_delta": "意思入れ率差",
    "loss": "距離総和",
    "min_items": "最小群件数",
    "minimum": "必要件数",
    "stability": "安定性（ARI）",
    "selected": "選択中",
    "eligible": "基準充足",
    "separation": "群間差",
    "decision": "採否",
    "clipped": "制限件数",
    "span": "最大値−最小値",
    "span_tol": "準定数の許容幅",
    "iqr": "四分位範囲",
    "iqr_tol": "IQRの許容幅",
    "scale_method": "尺度の種類",
    "scale": "尺度",
    "unique": "異なる値の数",
    "gap": "代表距離",
    "max_abs_gap": "最大指数乖離",
    "extreme_index": "該当指数",
    "extreme_week": "該当週",
    "item_share": "集約構成比",
    "affected_share": "広がり",
    "median_abs_gap": "指数乖離中央値",
    "median_run": "連続週中央値",
    "dominated_by": "上回る群",
    "frontier": "優先調査候補",
    "small": "少数",
    "hint": "特徴",
    "launch_week_rate": "初期の率",
    "peak_week_rate": "ピーク周辺の率",
    "available": "対象あり",
    "lift": "Lift",
    "cell_n": "該当数",
    "group_n": "群内件数",
    "attr_n": "属性件数",
    "base_n": "母数",
    "base_share": "母集団構成比",
    "group_share": "群内構成比",
    "is_ut": "UT",
    "clean_share": "通常・非販促比率",
    "clean_run": "通常・非販促連続週",
    "exclusion_share": "除外率",
    "excluded_promo_share": "限定・売変除外率",
    "excluded_flat_share": "同値除外率",
}
ID = ["sls_sum_id", "bu_name", "yrssn", "dept_cd_name", "core_category"]
CORE = ["group", *ID, "plan_qty", "week_rate", "gap"]


def csv(d, key):
    # 週次明細は数万行。対応版ではクリックしたときだけ変換する。
    def encode():
        return d.to_csv(index=False).encode("utf-8-sig")

    deferred = tuple(map(int, st.__version__.split(".")[:2])) >= (1, 69)
    st.download_button(
        "CSV保存",
        encode if deferred else encode(),
        f"cpp_{key}.csv",
        "text/csv",
        key="csv_pat_" + key,
        on_click="ignore",
    )


def table(d, key, cols=None):
    if d.empty:
        st.info("対象なし")
        return
    show = d if cols is None else d[cols]
    config = {
        LABEL.get(c, c): st.column_config.NumberColumn(format="percent")
        for c in show
        if c.endswith(("_rate", "_share")) and pd.api.types.is_numeric_dtype(show[c])
    }
    for c in ("span_tol", "iqr_tol", "iqr", "span", "scale"):
        if c in show:
            config[LABEL[c]] = st.column_config.NumberColumn(format="%.5e")
    st.dataframe(
        show.rename(columns=LABEL),
        hide_index=True,
        width="stretch",
        height=min(340, 40 + 36 * len(d)),
        column_config=config,
    )
    csv(d, key)


def fingerprint(raw):
    # 分類と投影を同時に更新し、旧尺度のキャッシュを再利用しない。
    digest = hashlib.sha256(
        pd.util.hash_pandas_object(raw, index=True).values.tobytes()
    ).hexdigest()
    return "scale-v2:" + digest


@st.cache_data(max_entries=12, show_spinner="全体の分類と代表品番を計算中…")
def models(token, scenario, k, _raw):
    result = clusters.analyze(_raw, scenario, chosen_k=k)
    return result, business.build(_raw, result)


@st.cache_data(max_entries=3, show_spinner=False)
def baseline(token, _raw):
    return features(_raw)


def overview(v, target, base, context, mode, matrix_context):
    d = v.items
    metric = st.radio(
        "比較指標",
        ["集約数", "構成比", "計画数量シェア"],
        key="p5_metric",
        horizontal=True,
        label_visibility="collapsed",
    )
    st.caption("16分類はルール固定。分類方式の切替は下の週別図と一覧に適用します。")
    m = charts.matrix(d, metric)
    fig = charts.heat(
        m, ".0f" if metric == "集約数" else ".1%", [[0, "#293c55"], [1, BLUE]]
    )
    fig.update_xaxes(title="計画ピーク周辺")
    fig.update_yaxes(title="立ち上がり")
    if d.pattern.str.contains("対象なし").all():
        st.info("両期間を観測できた集約がないため、16分類は対象なしです。")
        m[:] = float("nan")
    else:
        charts.plot(fig, "matrix", "初期4週 × ピーク±2週 ｜ " + metric, matrix_context)
    missing = d.pattern.str.contains("対象なし").sum()
    st.caption(
        f"母数 {len(d):,} 集約 ・ 計画数量 {d.plan_qty.sum():,.0f} ｜ 期間の観測なし {missing} 集約は枠外。両期間は重複する場合があります。"
    )
    csv(m.rename_axis("初期／ピーク").reset_index(), "matrix")
    a, b = st.columns(2)
    group = a.selectbox(
        "週別表示と一覧の絞り込み", ["すべて", *sorted(d.group.unique())], key="p5_rule"
    )
    ref = b.radio(
        "週の基準",
        key="p5_ref",
        options=["販売開始週", "計画ピーク週"],
        horizontal=True,
    )
    items = d if group == "すべて" else d[d.group == group]
    fig, colors, w = charts.weekly_map(target, items, ref == "計画ピーク週")
    charts.plot(
        fig, "weeks", f"{ref}基準 ｜ {group} ・ {len(items)} 集約", context, 500
    )
    st.markdown(
        "　".join(f'<span style="color:{c}">■</span> {k}' for k, c in colors.items()),
        unsafe_allow_html=True,
    )
    st.caption(
        "分類内で意思入れ率の高い順。空白は未観測。複数ピークは最寄りピークごとに行を分割。"
    )
    csv(w, "weeks")
    delta = compare(base, d)
    with st.expander(
        f"標準判定からの分類変更 ｜ {delta.changed.sum()} / {len(d)} 集約"
    ):
        t = (
            delta.groupby(["standard_pattern", "pattern"])
            .size()
            .reset_index(name="items")
        )
        table(t, "transitions")
        table(
            delta[delta.changed],
            "changed",
            [*ID, "standard_pattern", "pattern", "rate_delta"],
        )
    st.subheader("販売集約一覧")
    if len(items) < 5:
        st.caption("選択した分類は5集約未満です。")
    review.link(items, mode, group, 0)
    table(items, "items", [*CORE, "pattern", "cluster"])


def diagnostics(r, choice):
    with st.expander("分類設定・候補比較・特徴量の検証（全事業・全シーズン）"):
        auto = r.candidates
        options = [None, *auto.k.tolist()]
        pick = st.selectbox(
            "クラスター数",
            options,
            index=options.index(choice),
            format_func=lambda k: "自動" if k is None else str(k),
            key="pat_manual_" + str(choice),
        )
        if pick != choice:
            st.session_state.pat_choice = pick
            st.rerun()
        st.caption(
            "最小群は2件かつ対象の3%以上、群間の中央値差は少なくとも1軸で0.25以上。最高Silhouetteから0.02以内で初期値間ARIが高い候補を優先。手動指定は基準外も選択可能。"
        )
        if not auto.empty:
            fig = go.Figure()
            for c, label, color in [
                ("silhouette", "Silhouette", BLUE),
                ("stability", "安定性（ARI）", TEAL),
            ]:
                fig.add_scatter(x=auto.k, y=auto[c], name=label, line_color=color)
            charts.plot(
                fig, "k", "群数別の分離度と安定性", "全対象 ｜ 意思入れなしを除外", 310
            )
            table(auto, "k")
        else:
            st.info("群数の比較に必要な異なる特徴量が不足しています。")
        st.caption(
            "上方率・下方率・連続性・時期・指数乖離・ばらつき。定数と絶対相関0.95以上の重複を除外。中央値と四分位範囲で調整し±3で制限。"
        )
        inputs = cluster_input(r.items.loc[r.items.adjusted.gt(0)])
        if not inputs.empty:
            feature = st.selectbox(
                "特徴量分布",
                list(inputs.columns),
                format_func={
                    "up_rate": "上方率",
                    "down_rate": "下方率",
                    "continuity": "連続性",
                    "timing": "時期",
                    "magnitude": "指数乖離（対数変換後）",
                    "dispersion": "ばらつき（対数変換後）",
                }.get,
            )
            hist = go.Figure(
                go.Histogram(x=inputs[feature], marker_color=BLUE, nbinsx=30)
            )
            hist.update_yaxes(title="集約数")
            charts.plot(
                hist,
                "hist",
                "特徴量分布 ｜ " + feature,
                f"全対象のうち意思入れあり {len(inputs)} 集約 ｜ 尺度調整前",
                300,
            )
            csv(inputs.reset_index(), "inputs")
        st.caption(
            "準定数は列全体の差が丸め誤差の範囲内のため除外。"
            "一部に差があり四分位範囲だけが極小の場合は母標準偏差を使います。"
        )
        table(r.diagnostics.rename_axis("特徴量").reset_index(), "diagnostics")
        if r.correlation.notna().any().any():
            charts.plot(
                charts.heat(r.correlation, scale="RdBu", mid=0),
                "corr",
                "特徴量の相関",
                "全対象 ｜ Pearson相関",
            )
            csv(r.correlation.reset_index(), "correlation")
        table(
            r.profiles,
            "profiles",
            [
                "cluster",
                "items",
                "hint",
                *ID[0:1],
                "bu_cd",
                "yrssn",
                "week_rate",
                "median_idx",
            ],
        )


def cluster(v, target, r, context, choice, token):
    diagnostics(r, choice)
    projection.render(r, v.items, context, token, csv)
    st.caption(
        f"全体で {r.selected_k} 群（{r.status}） ｜ 意思入れなしは独立。フィルター変更後も群と代表は固定。"
    )
    p = v.impact()
    shares(p, context, "cluster_share")
    table(
        p,
        "clusters",
        [
            "group",
            "items",
            "item_share",
            "plan_qty",
            "plan_share",
            "week_rate",
            "median_idx",
            "small",
        ],
    )
    cols = [
        "up_rate",
        "down_rate",
        "intent_run",
        "initial_share",
        "median_idx",
        "index_iqr",
    ]
    a = v.items[v.items.adjusted.gt(0)]
    if a.empty:
        st.info("意思入れありの集約がないため代表と距離は未定義です。")
        return
    m = a.groupby("group")[cols].median()
    m.columns = ["上方率", "下方率", "連続週", "初期割合", "指数", "指数IQR"]
    scaled = (m - m.min()) / (m.max() - m.min()).replace(0, 1)
    fig = charts.heat(scaled)
    fig.update_traces(
        text=m.round(2).astype(str).values,
        texttemplate="%{text}",
        hovertemplate="%{y} ｜ %{x} %{text}<extra></extra>",
    )
    charts.plot(fig, "features", "群別の特徴量 ｜ 品番別指標の中央値", context)
    st.caption("色は各列内の相対値。率は0〜1、指数IQRは四分位範囲。")
    csv(m.reset_index(), "features")
    g = st.selectbox("代表波形を確認する群", sorted(a.group.unique()), key="p5_cluster")
    d = a[a.group == g].sort_values(["representative", "gap"], ascending=[False, True])
    row = d.iloc[0]
    st.write("全体の特徴　" + r.profiles.set_index("cluster").loc[g, "hint"])
    st.caption(
        "代表品番"
        if row.representative
        else "全体代表は選択範囲外。代表に最も近い選択内の品番を表示。"
    )
    w = weekly(target, tuple(row[c] for c in ITEM))
    mode = axis_mode(w.adjst_val, "自動")
    kind = "全体代表" if row.representative else "選択内の近似例"
    title = (
        chart_title(w.iloc[0], mode)
        + "<br>"
        + escape(f"{g} ・ {kind} ｜ {condition(st.session_state.scenario)}")
    )
    draw(
        waveform(w, mode, LAYERS),
        "pat_wave_" + str(row.sls_sum_id),
        title,
        650,
        top_margin=105 + 24 * title.count("<br>"),
    )
    review.link(d, "cluster", g, 1)
    table(d, "distances", CORE)


def shares(p, context, key):
    fig = go.Figure()
    for col, color in [("item_share", BLUE), ("plan_share", PURPLE)]:
        fig.add_bar(
            x=p.group,
            y=p[col],
            name=LABEL[col],
            marker_color=color,
            hovertemplate="%{x} %{y:.1%}<extra></extra>",
        )
    fig.update_yaxes(tickformat=".0%")
    charts.plot(fig, key, "集約構成比と計画数量シェア", context, 400)


def impact(v, context, mode):
    dims = {
        "事業 × シーズン": ["bu_cd", "yrssn"],
        "事業": ["bu_cd"],
        "シーズン": ["yrssn"],
        "部門": ["dept_cd_name"],
        "コアカテゴリ": ["dept_cd_name", "core_category"],
        "UT比較": ["yrssn", "is_ut"],
    }
    a, b = st.columns(2)
    axis = a.selectbox("比較する属性", list(dims), key="p5_attribute")
    metric = b.radio(
        "表示指標", ["Lift", "群内構成比"], horizontal=True, key="p5_value"
    )
    t = v.attributes(dims[axis])
    names = dict(zip(v.items.bu_cd, v.items.bu_name))
    labels = t[dims[axis]].copy()
    if "bu_cd" in labels:
        labels["bu_cd"] = labels.bu_cd.map(names)
    if "is_ut" in labels:
        labels["is_ut"] = labels.is_ut.map({True: "UT", False: "UT以外"})
    t["属性"] = labels.astype(str).agg(" ・ ".join, axis=1)
    m = t.pivot(
        index="属性",
        columns="group",
        values="lift" if metric == "Lift" else "group_share",
    )
    if len(m) > 18:
        start = 18 * (
            st.number_input("属性ページ", 1, (len(m) + 17) // 18, key="p5_index") - 1
        )
        m = m.iloc[start : start + 18]
    fig = (
        charts.heat(m, scale="RdBu", mid=1)
        if metric == "Lift"
        else charts.heat(m, ".1%")
    )
    charts.plot(
        fig, "lift", axis + " ｜ " + metric, context, max(350, 170 + len(m) * 34)
    )
    st.caption(
        "Lift ＝ 群内の属性構成比 ÷ 選択母集団の属性構成比。1超で相対的に多い。空白は対象なし。"
    )
    if t.small.any():
        st.caption("5集約未満のセルを含みます。件数を確認してください。")
    if not t.available.all():
        st.info("対象なし　" + "、".join(t.loc[~t.available, "属性"].unique()))
    with st.expander("分母・属性別の集計結果"):
        table(
            t,
            "attrs",
            [
                "属性",
                "group",
                "cell_n",
                "group_n",
                "attr_n",
                "base_n",
                "group_share",
                "base_share",
                "lift",
                "small",
            ],
        )
    p = v.impact()
    shares(p, context, "biz_share")
    if p.frontier.notna().any():
        charts.plot(
            charts.priority(p),
            "priority",
            "5指標の優先調査候補 ｜ 面積は計画数量シェア",
            context,
            450,
        )
    st.caption(
        "頻度・広がり・計画数量シェア・指数乖離・連続性を比較します。5指標すべてで同等以上かつ1指標以上で上回る他群がない群を優先候補とします。未定義の群は図の対象外。予測誤差や改善効果は未評価です。"
    )
    table(
        p,
        "priority",
        ["group", "items", *business.AXES, "frontier", "dominated_by", "small"],
    )

    group = st.selectbox(
        "個別に調査する分類", sorted(v.items.group.unique()), key="p5_impact"
    )
    review.link(v.items[v.items.group.eq(group)], mode, group, 2)


def shortlist(v, context, mode):
    a, b = st.columns(2)
    group = a.selectbox(
        "候補の分類", ["すべて", *sorted(v.items.group.unique())], key="p5_group"
    )
    n = b.number_input("各群・理由ごとの上位件数", 1, 50, 3, key="p5_top")

    def subset(d):
        return d if group == "すべて" else d[d.group == group]

    candidates = subset(v.interviews(n))
    flags = {
        "意思入れなし": "none",
        "低頻度": "rare",
        "数量大・指数安定": "stable_high_qty",
        "除外が多い": "many_exclusions",
    }
    with st.expander("抽出閾値の設定"):
        a, b, c = st.columns(3)
        automatic = st.checkbox(
            "数量下限を選択範囲の第3四分位数に合わせる", value=True, key="p5_auto_qty"
        )
        default_qty = max(0.01, float(v.items.plan_qty.quantile(0.75)))
        if automatic or "p5_qty" not in st.session_state:
            st.session_state.p5_qty = default_qty
        qty = a.number_input(
            "計画数量下限",
            min_value=0.01,
            key="p5_qty",
            disabled=automatic,
        )
        run = b.number_input("通常範囲の連続週下限", 1, 100, 4, key="p5_run")
        normal = c.slider("通常・非販促の下限（%）", 1, 100, 80, key="p5_norm")
        rate = a.slider("低頻度の上限（%）", 0, 100, 10, key="p5_rate")
        exc = b.slider("除外率下限（%）", 1, 100, 50, key="p5_exc")
    d = subset(
        v.screen(
            min_qty=qty,
            min_run=run,
            min_normal_share=normal / 100,
            max_adjusted_rate=rate / 100,
            min_excluded_share=exc / 100,
        )
    )
    d = d.assign(
        min_qty=qty,
        min_run=run,
        min_normal_share=normal / 100,
        max_adjusted_rate=rate / 100,
        min_excluded_share=exc / 100,
    )
    counts = d[list(flags.values())].sum()
    fig = go.Figure(
        go.Bar(
            x=counts,
            y=list(flags),
            orientation="h",
            text=counts,
            marker_color=[BLUE, PURPLE, TEAL, "#e4bc70"],
        )
    )
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title="集約数")
    charts.plot(fig, "screen", f"抽出結果 ｜ {group} ・ {len(d)} 集約", context, 300)
    st.caption(
        "条件は重複します。安定候補は数量下限、低頻度上限、数量正かつ非販促で通常範囲の割合と連続週数を満たす集約です。実績との照合が必要です。"
    )
    reason = st.selectbox(
        "一覧を表示",
        ["全ヒアリング候補", *candidates.reason.unique(), *flags],
        key="p5_reason",
    )
    if reason in flags:
        rows = d[d[flags[reason]]]
        cols = [
            *CORE,
            "clean_share",
            "clean_run",
            "exclusion_share",
            "excluded_promo_share",
            "excluded_flat_share",
        ]
    else:
        rows = (
            candidates
            if reason == "全ヒアリング候補"
            else candidates[candidates.reason == reason]
        )
        cols = ["reason", *CORE, "extreme_index", "extreme_week"]
    st.caption(
        f"{len(choices(rows))} 集約 ｜ "
        + ("抽出条件に該当" if reason in flags else "理由が複数ある集約は複数行で表示")
    )
    if not rows.empty:
        labels = choices(rows)
        a, b = st.columns([4, 1])
        pick = a.selectbox(
            "販売集約ID",
            list(labels),
            key="p5_id",
            format_func=labels.get,
            label_visibility="collapsed",
        )
        b.button(
            "④で開く",
            on_click=review.enter,
            args=(
                pick,
                mode,
                group,
                reason,
                n,
                {
                    "min_qty": qty,
                    "min_run": run,
                    "min_normal_share": normal / 100,
                    "max_adjusted_rate": rate / 100,
                    "min_excluded_share": exc / 100,
                },
                3,
            ),
            width="stretch",
        )
    table(rows, "candidates", cols)
    with st.expander("全抽出フラグのCSV"):
        csv(d, "screen_flags")


def render(raw, target, filters, scenario):
    token = fingerprint(raw)
    state = st.session_state
    scope = (token, scenario)
    if state.get("pat_scope") != scope:
        state.update(pat_scope=scope, pat_choice=None)
    choice = state.get("pat_choice")
    model = (scope, choice)
    changed = (
        state.get("pat_display_model", model) != model and "pat_return" not in state
    )
    if changed:
        # 同じ番号でも別モデルの群に対応する。ブラウザ側の旧値も解除する。
        state.update(p5_group="すべて", p5_rule="すべて")
        st.info(
            "分類条件が変わったため、群を選び直してください。群番号は同じモデル内でのみ比較できます。"
        )
    state.pat_display_model = model
    try:
        result, pop = models(token, scenario, choice, raw)
    except (ValueError, RuntimeError) as error:
        st.error(f"分類できませんでした。{error}")
        return
    epoch = state.get("pat_epoch", 0)
    lazy = "on_change" in inspect.signature(st.tabs).parameters
    restored = state.pop("pat_return", None)
    if restored is not None and lazy:
        state[f"pat_tab_{epoch}"] = TABS[restored]
    tab_args = {"key": f"pat_tab_{epoch}", "on_change": "rerun"} if lazy else {}
    if (
        not lazy
        and restored is not None
        and "default" in inspect.signature(st.tabs).parameters
    ):
        tab_args["default"] = TABS[restored]
    tabs = st.tabs(TABS, **tab_args)
    for i, tab in enumerate(tabs):
        if lazy and not tab.open:
            continue
        with tab:
            mode = "cluster"
            if i != 1:
                labels = ["ルール分類", "K-medoids"]
                if (
                    st.radio(
                        "分類方式",
                        labels,
                        index=int(i > 0),
                        horizontal=True,
                        key=f"pat_mode_{epoch}_{i}",
                        label_visibility="collapsed",
                    )
                    == labels[0]
                ):
                    mode = "pattern"
            v = pop.view(filters, mode)
            d = v.items
            if changed:
                if i == 1 and d.adjusted.gt(0).any():
                    state.p5_cluster = min(d.loc[d.adjusted.gt(0), "group"])
                if i == 2:
                    state.p5_impact = min(d.group)
            names = (
                "・".join(sorted(d.bu_name.unique()))
                if d.bu_name.nunique() <= 3
                else f"{d.bu_name.nunique()}事業"
            )
            name = (
                "初期 × ピーク"
                if mode == "pattern"
                else f"K-medoids（k={result.selected_k}）"
            )
            cond = (
                ("販促含む" if scenario.include_promo else "販促除外")
                + "・"
                + ("同値含む" if scenario.include_flat else "同値除外")
            )
            context = f"{names} ｜ {'・'.join(sorted(d.yrssn.unique()))} ｜ {len(d):,}集約 ｜ {name} ｜ {cond}"
            attrs = []
            for c, label in [("dept_cd_name", "部門"), ("core_category", "カテゴリ")]:
                if d[c].nunique() == 1:
                    attrs.append(str(d[c].iloc[0]))
                elif d[c].nunique() < raw[c].nunique():
                    attrs.append(f"{d[c].nunique()}{label}")
            if filters.ut is not None:
                attrs.append("UT" if filters.ut else "UT以外")
            if attrs:
                context += "\n" + " ・ ".join(attrs)
            if len(d) < 5:
                st.warning("5集約未満です。割合の解釈にご注意ください。")
            if i == 0:
                overview(
                    v,
                    target,
                    select(baseline(token, raw), filters)
                    if scenario.include_promo or scenario.include_flat
                    else d,
                    context,
                    mode,
                    context.replace(f" ｜ {name} ｜ ", " ｜ 初期 × ピーク ｜ ", 1),
                )
            elif i == 1:
                cluster(v, target, result, context, choice, token)
            elif i == 2:
                impact(v, context, mode)
            else:
                shortlist(v, context, mode)
    with st.expander("指標の定義と分析上の注意"):
        st.markdown("""- 意思入れ率は全観測週に占める判定あり週の割合。上方は指数1.1以上、下方は0.9以下。実際の操作履歴は未確認です。
- 初期は販売開始から4週。ピークは補正後計画数量が最大の週の前後2週で、実需ピークとは区別します。
- 広がりは群内のあり集約数 ÷ 選択全件。指数乖離はあり週の指数と1の差の絶対値。連続週は各集約の最長連続週数です。
- 分類は全対象で固定。判定条件を変更すると再分類します。別条件で同じ群番号でも内容は異なります。
- グラフ右上のカメラからPNGを保存できます。""")
