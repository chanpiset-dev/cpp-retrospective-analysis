"""画面① 全体サマリー。"""

import streamlit as st
from dashboard.components.charts import BLUE, PURPLE, TEAL, bands, draw, heatmap, timing
from dashboard.logic.metrics import PERIODS, summary
from dashboard.logic.overview import comparisons, distribution

RATES = {
    "意思入れあり集約率": "item_rate",
    "意思入れ率": "week_rate",
    "ピーク近傍あり集約率": "near_item_rate",
    "計画数量シェア": "plan_share",
}
NAMES = {
    "yrssn": "シーズン",
    "bu_name": "事業",
    "bu_cd": "事業コード",
    "period_id": "期間",
    "items": "対象集約数",
    "adjusted_items": "あり集約数",
    "near_items": "ピーク近傍あり集約数",
    "weeks": "対象集約×週",
    "adjusted": "あり集約×週",
    "up_n": "上方件数",
    "down_n": "下方件数",
    "up_share": "上方割合",
    "down_share": "下方割合",
    "median_idx": "指数中央値",
    "mean_idx": "指数平均",
    "plan_qty": "計画数量",
    "adjusted_plan_qty": "あり集約の計画数量",
    "direction": "方向",
    "count": "件数",
    "share": "構成比",
    "index_band": "指数区分",
    **{v: k for k, v in RATES.items()},
}


def cards(m):
    def ratio(key):
        return f"{m[key]:.1%}" if m[key] is not None else "—"

    def counts(a, b):
        return f"{m[a]:,} / {m[b]:,}"

    info = [
        ("対象販売集約数", f"{m['items']:,}", f"{m['weeks']:,} 集約×週", "#edf3fb"),
        (
            "意思入れあり集約率",
            ratio("item_rate"),
            counts("adjusted_items", "items") + " 集約",
            BLUE,
        ),
        (
            "意思入れ率",
            ratio("week_rate"),
            counts("adjusted", "weeks") + " 集約×週",
            BLUE,
        ),
        (
            "上方指数割合",
            ratio("up_share"),
            counts("up_n", "adjusted") + " 件" if m["adjusted"] else "算出不可",
            TEAL,
        ),
        (
            "意思入れ指数の中央値",
            f"{m['median_idx']:.2f}" if m["adjusted"] else "—",
            "意思入れあり週のみ",
            PURPLE,
        ),
    ]
    html = "".join(
        f'<div class="kpi"><span>{name}</span><b style="color:{color}">{value}</b><small>{note}</small></div>'
        for name, value, note, color in info
    )
    st.markdown(f'<div class="kpis">{html}</div>', unsafe_allow_html=True)


def detail(data, key):
    with st.expander("集計明細・CSVダウンロード"):
        frame = data.assign(
            period_id=data.period_id.map(dict(enumerate(PERIODS)))
        ).rename(columns=NAMES)
        st.dataframe(frame, hide_index=True, width="stretch")
        st.download_button(
            "CSVを保存",
            frame.to_csv(index=False).encode("utf-8-sig"),
            f"cpp_{key}.csv",
            "text/csv",
            key="csv_" + key,
        )


def render(x):
    m = summary(x)
    cards(m)
    if m["items"] < 5:
        st.warning("対象が5集約未満です。割合と併せて件数をご確認ください。")
    st.caption(
        "意思入れはルールによる判定です。指数の方向だけで実際の数量変更は判断できません。"
    )
    with st.expander("指標の定義・分析上の注意"):
        st.markdown("""
- **対象販売集約数**は事業・季・販売集約IDの組数。**あり集約率**は1週以上ありの集約数 ÷ 対象集約数。
- **意思入れ率**はありの集約×週数 ÷ 全対象の集約×週数。数量ゼロ週も分母に含めます。
- **上方・下方割合**はありのうち指数1.1以上・0.9以下の割合。指数の中央値・平均もあり週のみです。分母ゼロは「—」です。
- **ピーク近傍あり集約率**はピーク±2週で1回以上ありの集約数 ÷ 全対象集約数。**計画数量シェア**はあり集約の全週数量 ÷ 全計画数量。
- 標準判定は計画数量ゼロ、通常範囲（0.9より大きく1.1未満）、同値3週以上連続、限定・売変の順に除外します。
- 判定は操作履歴ではありません。指数の適用仕様は未確認で、補正前CPP数量がないため補正前後の高さ・傾き・ピーク移動は比較できません。
- ピークは補正後の計画数量が最大の週で、実需ピークとは異なり得ます。評価期間が途中で終わるため終売前は対象外です。
""")
    all_data = comparisons(x)
    d = all_data[all_data.bu_cd.isna()].sort_values(["yrssn", "period_id"])
    st.header("時期別の比較")
    st.caption(
        "全期間は販売開始前を含みます。初期4週（開始週から4週）と計画ピーク±2週は重複する場合があります。"
    )
    height = max(305, 105 + len(d) * 33)
    freq, direction = timing(d)
    left, right = st.columns(2)
    with left:
        draw(freq, "frequency", "意思入れ率", height)
    with right:
        draw(direction, "direction", "意思入れあり週の方向", height)
    detail(all_data, "periods")
    st.header("事業・シーズン別の比較")
    name = st.radio(
        "比較指標",
        list(RATES),
        horizontal=True,
        key="overview_rate",
        label_visibility="collapsed",
    )
    table = all_data[all_data.period_id.eq(0)]
    draw(
        heatmap(table, RATES[name]),
        "business",
        name,
        110 + table.bu_name.nunique() * 39,
    )
    st.caption(
        "色が濃い青から明るい青になるほど高い値です。空欄は対象なし。各セルにカーソルを合わせると分子・分母を確認できます。"
    )
    detail(table, "business")
    st.header("意思入れ指数の分布")
    a, b = st.columns(2)
    p = a.selectbox("対象期間", PERIODS, key="overview_period")
    mode = b.radio("表示単位", ["件数", "構成比"], horizontal=True, key="overview_mode")
    data = distribution(x, PERIODS.index(p))
    if data.adjusted.sum():
        draw(
            bands(data, "count" if mode == "件数" else "share"),
            "bands",
            f"{p} ｜ 指数区分別の{mode}",
            360,
        )
        st.caption(
            "破線の左は下方、右は上方。構成比の分母は各シーズンの意思入れありの集約×週数です。"
        )
    else:
        st.info("この期間に意思入れありの週はありません。")
    detail(data, "distribution")
    st.caption(
        "各グラフ右上のカメラからPNGを保存できます。CSVの割合は0〜1で出力します。"
    )
