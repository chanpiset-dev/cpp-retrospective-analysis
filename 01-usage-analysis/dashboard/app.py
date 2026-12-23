from html import escape
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import numpy as np
from data_logic import (
    aggregate, METRICS, DATE, DEPARTMENT, CATEGORY_KEYS, BUSINESS_NAMES,
    numeric_matrix, table_column_order,
)
from data_source import load_data

st.set_page_config(page_title="CPP活用状況分析", layout="wide")
BG, PANEL, INK, MUTED, GRID = "#111b2c", "#1c293c", "#edf3fb", "#a4b5cb", "#34445a"
BUS = dict(zip(BUSINESS_NAMES.values(), px.colors.qualitative.Dark24))
BUS.update({"UQJP":"#73b6f4","UQUS":"#52c5b2","UQHK":"#e4bc70","UQEU":"#b4a1e5","UQAU":"#df919f"})
NAMES = dict(zip(METRICS, ["発注あり（個数ベース）","発注あり（数量ベース）","全体（個数ベース）","全体（数量ベース）"]))
LABELS = {"bu_cd":"事業コード","bu_name":"事業","yr_ssn":"シーズン",DATE:"計画断面日",DEPARTMENT:"部門",
    "total_count":"全対象集約数","ordered_count":"発注あり集約数",
    "unadjusted_count":"意思入れなし集約数",
    "ordered_unadjusted_count":"発注あり・意思入れなし集約数",
    "total_plan_qty":"全計画数量","unadjusted_plan_qty":"意思入れなし計画数量",
    "ordered_plan_qty":"発注あり計画数量",
    "ordered_unadjusted_plan_qty":"発注あり・意思入れなし計画数量", **NAMES}
CATS = list(CATEGORY_KEYS)
for label, key in CATEGORY_KEYS.items():
    LABELS[f"{key}_count"] = label + "（集約数）"
    LABELS[f"{key}_plan_qty"] = label + "（計画数量）"
STATUS = {
    "意思入れなし・発注あり": "#52c5b2",
    "意思入れあり・発注あり": "#e4bc70",
    "意思入れなし・発注なし": "#73b6f4",
    "意思入れあり・発注なし": "#8795aa",
}
st.markdown("""<style>
[data-testid="stMetric"] {padding:0;}
[data-testid="stHeadingWithActionElements"] h1 {font-size:1.875rem;font-weight:700;}
[data-testid="stHeadingWithActionElements"] h2, [data-testid="stHeadingWithActionElements"] h3 {font-weight:600;}
[data-testid="stAppDeployButton"] {display:none;}
.kpi-card {background:#1c293c;border:1px solid #34445a;border-radius:10px;padding:16px;min-height:132px;}
.kpi-label {font-size:14px;color:#b8c6d8;}
.kpi-value {font-size:clamp(26px,3vw,38px);font-weight:700;color:#73b6f4;line-height:1.25;margin:8px 0;font-variant-numeric:tabular-nums;}
.kpi-subject {font-size:16px;font-weight:600;color:#edf3fb;margin-bottom:3px;}
.kpi-detail {font-size:13px;color:#b8c6d8;font-variant-numeric:tabular-nums;}
[data-testid="stSidebar"] button {min-height:36px;}
[data-testid="stSidebar"] a {color:#a4b5cb;text-decoration:none;}
[data-testid="stSidebar"] a:hover {color:#73b6f4;}
@media (max-width: 760px) { [data-testid="stHorizontalBlock"] {flex-wrap:wrap;} [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {min-width: min(100%, 260px);flex:1 1 260px;} }
[data-testid="stMetricValue"] {font-variant-numeric:tabular-nums;color:#73b6f4;}
[data-testid="stMetricLabel"] {color:#a4b5cb;}
[data-testid="stSidebar"] h3 {color:#73b6f4;}
[data-testid="stHeadingWithActionElements"] h2 {font-size:1.65rem;}
[data-testid="stHeadingWithActionElements"] h3 {font-size:1.3rem;}
[data-testid="stVerticalBlock"] {gap:0.85rem;}
[data-testid="stMainBlockContainer"] {padding-top:2.5rem;}
</style>""", unsafe_allow_html=True)

CACHE_TTL_SECONDS = 6 * 60 * 60

@st.cache_data(ttl=CACHE_TTL_SECONDS)
def load():
    return load_data()

def chart(fig, height=330, percent=False, percent_max=1):
    fig.update_layout(template="plotly_dark", paper_bgcolor=PANEL, plot_bgcolor=PANEL,
        font=dict(color=INK,size=14), height=height, margin=dict(l=30,r=30,t=48,b=38),
        legend=dict(orientation="h",y=1.02,yanchor="bottom",title_text="",font=dict(size=12)),
        hoverlabel=dict(bgcolor=PANEL,font_color=INK))
    fig.update_xaxes(gridcolor=GRID,tickfont=dict(size=12,color=MUTED),automargin=True)
    if any(pd.api.types.is_datetime64_any_dtype(pd.Series(trace.x)) for trace in fig.data if getattr(trace,"x",None) is not None):
        values=sorted({pd.Timestamp(v) for trace in fig.data if getattr(trace,"x",None) is not None for v in trace.x})
        fig.update_xaxes(tickformat="%y/%m/%d",tickmode="array",tickvals=values[::max(1,(len(values)+9)//10)])
    fig.update_yaxes(gridcolor=GRID,tickfont=dict(size=12,color=MUTED),automargin=True)
    if percent:
        fig.update_yaxes(range=[0,percent_max],tickformat=".0%")
    st.plotly_chart(fig,use_container_width=True,config={"displaylogo":False,"displayModeBar":False})

def metric_choice(key, options=None):
    return st.selectbox("指標",list(METRICS) if options is None else options,format_func=NAMES.get,key=key)

def section(label, anchor):
    st.subheader(label,anchor=anchor)

def table_config(frame):
    cfg={}
    for col in frame.columns:
        if col in NAMES.values():
            cfg[col]=st.column_config.NumberColumn(format="percent")
        elif pd.api.types.is_numeric_dtype(frame[col]):
            cfg[col]=st.column_config.NumberColumn(format="localized")
    return cfg

def metric_card(column, label, value, caption, subject=""):
    with column:
        subject_html = f'<div class="kpi-subject">{escape(subject)}</div>' if subject else ""
        st.markdown(
            f'<div class="kpi-card"><div class="kpi-label">{escape(label)}</div>'
            f'<div class="kpi-value">{escape(value)}</div>{subject_html}'
            f'<div class="kpi-detail">{escape(caption)}</div></div>',
            unsafe_allow_html=True)

def detail(frame, filename):
    section("集計明細","detail")
    with st.expander("明細を表示"):
        dimensions = ["bu_name","bu_cd","yr_ssn",DEPARTMENT,DATE]
        display = frame[table_column_order(frame, dimensions)].rename(columns=LABELS).copy()
        if LABELS[DATE] in display:
            display[LABELS[DATE]]=pd.to_datetime(display[LABELS[DATE]]).dt.strftime("%Y/%m/%d")
        st.dataframe(display,use_container_width=True,hide_index=True,column_config=table_config(display))
        st.download_button("CSVをダウンロード",display.to_csv(index=False).encode("utf-8-sig"),filename)

def number_mode(key, columns, cells):
    mode=st.segmented_control("数値表示",["自動","表示","非表示"],default="自動",key=key) or "自動"
    return mode=="表示" or (mode=="自動" and columns<=26 and cells<=260)

def heatmap(x, dimension, m, key):
    n,d = METRICS[m]
    y = aggregate(x,[dimension,DATE])
    weeks = pd.date_range(y[DATE].min(),y[DATE].max(),freq="W-MON")
    h = y.pivot(index=dimension,columns=DATE,values=m).reindex(columns=weeks)
    def matrix(col):
        return numeric_matrix(y.pivot(index=dimension,columns=DATE,values=col).reindex(index=h.index,columns=weeks))
    show = number_mode(key,len(weeks),h.size)
    z=numeric_matrix(h)
    fig=go.Figure(go.Heatmap(z=np.where(np.isnan(z),1,np.nan),x=weeks,y=h.index,
        colorscale=[[0,"#596477"],[1,"#596477"]],showscale=False,hoverinfo="skip"))
    fig.add_trace(go.Heatmap(z=z,x=weeks,y=h.index,zmin=0,zmax=1,
        colorscale="YlGnBu",
        colorbar=dict(tickformat=".0%",title="活用率"),xgap=1,ygap=1,
        customdata=np.stack([matrix(n),matrix(d)],axis=-1),
        hovertemplate=LABELS[dimension]+": %{y}<br>断面: %{x|%Y/%m/%d}<br>活用率: %{z:.1%}<br>"+LABELS[n]+": %{customdata[0]:,.0f}<br>"+LABELS[d]+": %{customdata[1]:,.0f}<extra></extra>"))
    if show:
        for i,row in enumerate(z):
            for j,v in enumerate(row):
                if np.isfinite(v):
                    fig.add_annotation(x=weeks[j],y=h.index[i],text=f"{v:.0%}",showarrow=False,
                        font=dict(size=12 if len(weeks)<=16 else 10,color=BG if v<.6 else INK))
    fig.update_xaxes(title="計画断面",tickformat="%y/%m/%d",nticks=min(12,len(weeks)))
    fig.update_yaxes(title=None,autorange="reversed",tickfont=dict(size=10,color=MUTED))
    chart(fig,height=max(260,90+len(h)*18))
    if np.isnan(z).any():
        st.caption("灰色：データなし、または分母がゼロ。")

st.title("CPP活用状況分析")
if "analysis_page" not in st.session_state:
    st.session_state.analysis_page = "事業別分析"
for name in ["事業別分析","部門別分析"]:
    if st.sidebar.button(name, key="nav_"+name, use_container_width=True,
                         type="primary" if st.session_state.analysis_page==name else "secondary"):
        st.session_state.analysis_page=name
        st.rerun()
page=st.session_state.analysis_page
sections = [("部門別ランキング","ranking"),("部門 × 計画断面","department-heat"),("集計明細","detail")] if page=="部門別分析" else [("全対象断面の活用率","overview"),("活用率の推移","trend"),("対象規模の推移","population"),("意思入れ・発注状況の内訳","composition"),("事業 × 計画断面","business-heat"),("事業・シーズン比較","comparison"),("集計明細","detail")]
with st.sidebar.expander("ページ内目次", expanded=False):
    for label,anchor in sections:
        st.markdown(f"[{label}](#{anchor})")
x=load()
st.sidebar.header("分析条件")
businesses=sorted(x.bu_name.unique())
seasons=sorted(x.yr_ssn.unique())
departments=sorted(x[DEPARTMENT].dropna().unique())
def reset_filters():
    st.session_state["filter_bu"]=businesses
    st.session_state["filter_season"]=["26Su"] if "26Su" in seasons else seasons
    st.session_state["filter_department"]=departments
    for key in list(st.session_state):
        if key.startswith("dates-"):
            del st.session_state[key]
st.sidebar.button("初期化",on_click=reset_filters,use_container_width=True)
def multi(label, options, default, key):
    st.sidebar.caption(label)
    left,right=st.sidebar.columns(2)
    left.button("全選択",key=key+"_all",on_click=lambda:st.session_state.update({key:options}),use_container_width=True)
    right.button("全解除",key=key+"_none",on_click=lambda:st.session_state.update({key:[]}),use_container_width=True)
    return st.sidebar.multiselect(label,options,default=default,key=key,label_visibility="collapsed")
b=multi("事業",businesses,businesses,"filter_bu")
s=multi("シーズン",seasons,["26Su"] if "26Su" in seasons else seasons,"filter_season")
d=multi("部門",departments,departments,"filter_department")
x=x[x.bu_name.isin(b)&x.yr_ssn.isin(s)&x[DEPARTMENT].isin(d)]
if x.empty:
    st.info("対象データがありません。分析条件を変更してください。")
    st.stop()
lo,hi=x[DATE].min().date(),x[DATE].max().date()
dates=st.sidebar.date_input("対象断面",(lo,hi),min_value=lo,max_value=hi,key=f"dates-{lo}-{hi}")
if len(dates)!=2:
    st.info("対象断面の開始日と終了日を指定してください。")
    st.stop()
x=x[x[DATE].dt.date.between(*dates)]
if x.empty:
    st.info("対象データがありません。分析条件を変更してください。")
    st.stop()
st.header(page)
st.caption(f"事業：{'、'.join(b)} ｜ シーズン：{'、'.join(s)} ｜ 対象断面：{dates[0]:%Y/%m/%d} ～ {dates[1]:%Y/%m/%d}")
st.markdown("**:green[活用]：意思入れなし**")
with st.expander("活用率の定義"):
    for m,(n,d) in METRICS.items():
        st.markdown(f"**{NAMES[m]}**：{LABELS[n]} / {LABELS[d]}")
    st.caption("集約数は販売集約×計画断面の延べ集約数。発注有無は評価母集団の条件。数量はすべて計画数量。複数断面・事業・シーズンの活用率は分子・分母をそれぞれ合算して算出。")

if page=="部門別分析":
    scope=st.segmented_control("集計対象",["発注あり","全体"],default="発注あり",key="department_scope") or "発注あり"
    metrics=[m for m in METRICS if m.startswith(scope)]
    rank=aggregate(x,[DEPARTMENT])
    for c,m in zip(st.columns(2),metrics):
        valid=rank.dropna(subset=[m]).sort_values(m,ascending=False)
        n,d=METRICS[m]
        if valid.empty:
            metric_card(c,"最高活用率・"+("個数ベース" if "個数" in m else "数量ベース"),"—","対象なし")
        else:
            top=valid.iloc[0]
            tied=valid.loc[valid[m].eq(top[m]),DEPARTMENT].astype(str)
            metric_card(c,"最高活用率・"+("個数ベース" if "個数" in m else "数量ベース"),f"{top[m]:.1%}",f"{top[n]:,.0f} / {top[d]:,.0f} "+("集約" if "個数" in m else "点") if len(tied)==1 else "",subject="、".join(tied))
    section("部門別ランキング","ranking")
    order=st.segmented_control("並び順",["個別順位","共通順序"],default="個別順位",key="rank_order") or "個別順位"
    for c,m in zip(st.columns(2),metrics):
        with c:
            n,d=METRICS[m]
            ordered=rank.sort_values(metrics[0] if order=="共通順序" else m,ascending=False,na_position="last")
            st.markdown("**"+NAMES[m]+"**")
            fig=px.bar(ordered,x=m,y=DEPARTMENT,orientation="h",hover_data=[n,d],labels=LABELS,
                text=ordered[m].map(lambda v:f"{v:.1%}" if pd.notna(v) else ""),
                color_discrete_sequence=["#73b6f4" if "個数" in m else "#52c5b2"])
            fig.update_traces(textposition="outside",textfont=dict(color=INK,size=10),texttemplate="<b>%{text}</b>",cliponaxis=False)
            fig.update_yaxes(autorange="reversed",title=None,showgrid=False,categoryorder="array",
                categoryarray=ordered[DEPARTMENT].tolist(),tickmode="array",
                tickvals=ordered[DEPARTMENT].tolist(),ticktext=ordered[DEPARTMENT].tolist(),
                tickfont=dict(size=9,color=MUTED))
            fig.update_xaxes(range=[0,1.1],tickformat=".0%",title=None)
            chart(fig,height=max(280,80+len(ordered)*18))
    rank_display=rank[table_column_order(rank,[DEPARTMENT])].sort_values(metrics[0],ascending=False).rename(columns=LABELS)
    st.dataframe(rank_display,hide_index=True,use_container_width=True,column_config=table_config(rank_display))
    section("部門 × 計画断面","department-heat")
    m=metric_choice("department_heat_metric_"+scope,metrics)
    heatmap(x,DEPARTMENT,m,"department_labels")
    detail(x,"department_summary.csv")
    st.stop()

x=aggregate(x,["bu_name","yr_ssn",DATE])
k=aggregate(x,[]).iloc[0]
section("全対象断面の活用率","overview")
for c,m in zip(st.columns(4),METRICS):
    n,d=METRICS[m]
    metric_card(c,NAMES[m],f"{k[m]:.1%}" if pd.notna(k[m]) else "—",f"{k[n]:,.0f} / {k[d]:,.0f} {'集約' if '個数' in m else '点'}")
trend=aggregate(x,[DATE,"bu_name"])
section("活用率の推移","trend")
for i in range(0,4,2):
    for c,m in zip(st.columns(2),list(METRICS)[i:i+2]):
        with c:
            st.markdown("**"+NAMES[m]+"**")
            fig=px.line(trend,x=DATE,y=m,color="bu_name",labels=LABELS,color_discrete_map=BUS,markers=True)
            fig.update_traces(marker_size=4)
            chart(fig,percent=True)
w=aggregate(x,[DATE])
section("対象規模の推移","population")
basis=st.segmented_control("集計基準",["個数ベース","数量ベース"],default="個数ベース",key="population_basis") or "個数ベース"
fields=["total_count","ordered_count","unadjusted_count","ordered_unadjusted_count"] if basis=="個数ベース" else ["total_plan_qty","ordered_plan_qty","unadjusted_plan_qty","ordered_unadjusted_plan_qty"]
fig=px.line(w.rename(columns=LABELS),x=LABELS[DATE],y=[LABELS[c] for c in fields],
    labels={"value":"集約数" if basis=="個数ベース" else "数量（点）","variable":"区分"},
    color_discrete_sequence=["#a4b5cb","#73b6f4","#52c5b2","#e4bc70"],
    markers=True, symbol_sequence=["circle"])
fig.update_traces(marker_symbol="circle")
chart(fig)

section("意思入れ・発注状況の内訳","composition")
basis=st.segmented_control("集計基準",["個数ベース","数量ベース"],default="個数ベース",key="composition_basis") or "個数ベース"
# 個数・数量とも同じ集計済みデータから内訳を取得する。
suffix = "count" if basis == "個数ベース" else "plan_qty"
amounts = w.set_index(DATE)[[f"{key}_{suffix}" for key in CATEGORY_KEYS.values()]]
amounts.columns = CATS
unit = "集約" if basis == "個数ベース" else "点"
shares=amounts.div(amounts.sum(axis=1).replace(0,np.nan),axis=0)
show=number_mode("composition_labels",len(shares),shares.size)
fig=go.Figure()
for cat in CATS:
    vals=shares[cat]
    fig.add_bar(x=shares.index,y=vals,name=cat,marker_color=STATUS[cat],
        customdata=amounts[cat],text=[f"{v:.0%}" if show and pd.notna(v) and v>=.05 else "" for v in vals],
        textposition="outside",textfont=dict(color=INK,size=10),cliponaxis=False,
        hovertemplate=cat+"<br>断面: %{x|%Y/%m/%d}<br>割合: %{y:.1%}<br>"+("集約数" if unit=="集約" else "計画数量")+": %{customdata:,.0f} "+unit+"<extra></extra>")
fig.update_layout(barmode="stack",uniformtext_minsize=9,uniformtext_mode="hide",legend_traceorder="normal")
fig.update_yaxes(title="割合")
chart(fig,percent=True,percent_max=1.1)
st.caption("分母：各断面の"+("全対象集約数" if unit=="集約" else "全計画数量"))
section("事業 × 計画断面","business-heat")
m=metric_choice("business_metric")
heatmap(x,"bu_name",m,"business_labels")
section("事業・シーズン比較","comparison")
scope=st.segmented_control("集計対象",["発注あり","全体"],default="発注あり",key="business_comparison_scope") or "発注あり"
c=aggregate(x,["bu_name","yr_ssn"])
metrics=[m for m in METRICS if m.startswith(scope)]
for col,m in zip(st.columns(2),metrics):
    with col:
        st.markdown("**"+NAMES[m]+"**")
        n,d=METRICS[m]
        fig=px.bar(c,x="bu_name",y=m,color="yr_ssn",barmode="group",labels=LABELS,hover_data=[n,d],
            text=c[m].map(lambda v:f"{v:.1%}" if pd.notna(v) else ""),color_discrete_sequence=list(BUS.values()))
        fig.update_traces(textposition="outside",textfont=dict(color=INK,size=13),texttemplate="<b>%{text}</b>",cliponaxis=False)
        fig.update_yaxes(title="活用率")
        chart(fig,percent=True,percent_max=1.1)
detail(x,"usage_summary.csv")
