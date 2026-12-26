"""dashboard/ で streamlit run app.py を実行する。"""

import os
import sys
from pathlib import Path

import streamlit as st

# 隣接する report と dashboard の両パッケージを同じルートから解決する。
root = str(Path(__file__).resolve().parents[1])
if root not in sys.path:
    sys.path.insert(0, root)

from dashboard.components.sidebar import PAGES, sidebar
from dashboard.data_logic import populations
from dashboard.data_source import load_data
from dashboard.logic.classification import classify
from dashboard.views import product, timing
from dashboard.views.overview import render

st.set_page_config(page_title="CPP｜意思入れ分析", layout="wide")
st.markdown(
    """<style>
[data-testid="stAppDeployButton"]{display:none}
[data-testid="stMainBlockContainer"]{padding:3.9rem 3.2% 3rem}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-top:0}
[data-testid="stSidebar"] h3{color:#73b6f4;font-size:1.18rem}
[data-testid="stSidebar"] button{min-height:36px}
[data-testid="stVerticalBlock"]{gap:.75rem}
h1{font-size:1.85rem!important;padding:0!important}
h2{font-size:1.27rem!important;padding:.5rem 0 0!important}
.kpis{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px}
.kpi{background:#1c293c;border:1px solid #34445a;border-radius:10px;padding:15px}
.kpi span,.kpi small{color:#b8c6d8;font-size:13px}
.kpi b{display:block;font-size:clamp(23px,2.25vw,36px);font-variant-numeric:tabular-nums;margin:4px 0}
.timing-cards{grid-template-columns:repeat(4,minmax(0,1fr))}
@media(max-width:1150px){.kpis{grid-template-columns:repeat(3,1fr)}}
@media(max-width:650px){.kpis{grid-template-columns:repeat(2,1fr)}.kpi{padding:10px}}
</style>""",
    unsafe_allow_html=True,
)

try:
    raw = load_data(refresh=st.session_state.pop("refresh", False))
except (ValueError, RuntimeError, TypeError, ImportError) as error:
    st.error(f"週次データを読み込めません。{error}")
    st.button("再試行", on_click=st.session_state.update, args=({"refresh": True},))
    st.stop()

filters = sidebar(raw)
scenario = st.session_state.scenario
target, peers = populations(classify(raw, scenario), filters)
page = st.session_state.page
st.title(page)
source = (
    "ダミーデータ"
    if os.getenv("DATA_SOURCE", "synthetic") == "synthetic"
    else "BigQuery"
)
standard = not (scenario.include_flat or scenario.include_promo)
st.caption(
    f"{source}　 ｜　 評価断面 {raw.snapshot_week.iloc[0]:%Y-%m-%d}　 ｜　 "
    f"{len(filters.businesses)}事業　・　{' / '.join(filters.seasons) or 'シーズン未選択'}　 ｜　 "
    + ("標準判定（限定・売変、同値3週以上を除外）" if standard else "判定条件を変更中")
)
if not standard:
    st.warning(
        "限定・売変を"
        + ("含む" if scenario.include_promo else "除外")
        + " ／ 同値3週以上を"
        + ("含む" if scenario.include_flat else "除外")
    )
if page in (PAGES[1], PAGES[3], PAGES[4]):
    timing.controls()
if page == PAGES[3]:
    from dashboard.views import drilldown, patterns

    drilldown.render(target, raw, filters, patterns)
elif target.empty:
    st.info("対象なし。分析条件を変更するか、条件を初期化してください。")
else:
    missing = sorted(set(filters.seasons) - set(target.yrssn))
    if missing:
        st.info("対象なし　" + "、".join(missing))
    if page == PAGES[1]:
        timing.render(target)
    elif page == PAGES[2]:
        product.render(target, peers, raw, filters)
    elif page == PAGES[4]:
        from dashboard.views import patterns

        patterns.render(raw, target, filters, scenario)
    else:
        render(target)
