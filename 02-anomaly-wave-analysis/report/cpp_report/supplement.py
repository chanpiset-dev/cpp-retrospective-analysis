"""本番PDF 図9〜11。SQLの集計結果だけを描画する。"""
import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter, MaxNLocator
from . import report_logic as rl, report_plots as rp, heatmap_style as hm

PHASES = ["急下降","緩下降","横ばい","緩上昇","急上昇","当週0","前週0","前週なし"]
PHASE_NOTE = "補正後の前週比。急変は±30%以上、横ばいは±5%以内。前週なしは初週・週抜け。前週0を当週0より優先。"
SCOPE = "限定・売変、数量ゼロを含む評価期間。欠週で区切り、同値は丸めずに判定。"
BANDS = rl.BAND_LABELS
COLORS = [rp.DOWN_COLOR, "#929eaa", rp.UP_COLOR]


def pct(x,n):
    return f"{x/n:.1%}" if n else "—"


def table(title,note,headers,rows,group=1):
    fig,ax = plt.subplots(figsize=(18,max(6,len(rows)*.35+2.7)))
    fig.suptitle(title,x=.025,ha="left",fontsize=16,fontweight="bold")
    fig.text(.025,.925,note,fontsize=9)
    ax.axis("off")
    fig.subplots_adjust(left=.025,right=.975,bottom=.06,top=.87)
    t = ax.table(cellText=rows,colLabels=headers,cellLoc="center",bbox=[0,0,1,1])
    t.auto_set_font_size(False)
    t.set_fontsize(9)
    for (r,c),cell in t.get_celld().items():
        cell.set_edgecolor("white")
        if r==0:
            cell.set_facecolor("#193b59")
            cell.set_text_props(color="white",weight="bold")
        else:
            cell.set_facecolor("#eef5f9" if ((r-1)//group)%2 else "#dcebf3")
    fig.text(.025,.018,rp.PRIORITY_NOTE+" "+rp.FOOTER_EXTRA,fontsize=7,color=rp.MUTED)
    return fig


def panels(df,title,note,draw):
    rows = rl.bu_list(df)+[rl.TOTAL]
    fig,axes = rp._grid(rows,title,note,figsize=(18,3*len(rows)+2))
    for (i,j),ax in np.ndenumerate(axes):
        bu,ssn = rows[i],rl.SEASONS[j]
        sub = df[(df.bu_name==bu)&(df.yrssn==ssn)]
        ax.set_title(f"{bu} × {ssn}",loc="left",fontsize=10)
        ax.tick_params(labelsize=7)
        if sub.empty:
            rp._empty(ax)
        else:
            draw(ax,sub)
    rp._finish(fig)
    return fig


def rate_axis(ax):
    ax.set_ylim(0,1.26)
    ax.set_yticks(np.linspace(0,1,5))
    ax.yaxis.set_major_formatter(PercentFormatter(1,decimals=0))
    ax.set_axisbelow(True)
    ax.grid(axis="y",alpha=.18)
    ax.legend(loc="upper center",ncol=3,frameon=False,fontsize=8)


def promo_pages(ctx):
    def dist(ax,d):
        for i,label in enumerate(["限定・売変なし","限定・売変あり"]):
            s = d[d.flag==i].set_index("band").n.reindex(BANDS,fill_value=0)
            ax.bar(np.arange(10)+(.2 if i else -.2),s/s.sum() if s.sum() else np.full(10,np.nan),
                   width=.39,color=[rp.LINE_QTY,rp.PROMO_COLOR][i],label=f"{label}（n={s.sum():,}）")
        ax.set_xticks(range(10),BANDS,rotation=15)
        rate_axis(ax)
    a = panels(ctx[ctx.view_id==0],"図9a　限定・売変の有無別に見た指数分布",
        "計画数量が正の集約×週。判定区分によらず元の限定・売変条件で分類。各群内の構成比。n=0 は算出不可。",dist)
    rows = []
    for (ssn,bu),d in ctx[ctx.view_id==1].groupby(["yrssn","bu_name"]):
        rates = []
        for flag in [0,1]:
            g = d[d.flag==flag]
            prefix = [ssn,bu,["なし","あり"][flag]]
            if g.empty:
                rows.append(prefix+[0]+["—"]*9)
                rates.append(None)
                continue
            r = g.iloc[0]
            rates.append(r.hits/r.n)
            diff = f"{100*(rates[1]-rates[0]):+.1f}" if flag and None not in rates else "—"
            rows.append(prefix+[f"{r.n:,}",pct(r.outside_n,r.n),pct(r.current_n,r.n),pct(r.hits,r.n),diff,
                pct(r.up_n,r.hits),pct(r.down_n,r.hits),f"{r.median_idx:.2f}" if r.hits else "—",
                pct(r.high_n,r.hits),pct(r.extreme_n,r.hits)])
    b = table("図9b　限定・売変の有無で指数の傾向はどう違うか",
        "n＝計画数量が正の集約×週。補足は限定・売変のみ除外を解除。差はあり−なし（ポイント）。方向・中央値・高指数は補足該当分が分母。人による操作を示すものではない。",
        ["期","事業","限定・売変","n","通常範囲外","現行率","補足率","補足率差","上方","下方","指数中央値","5以上","100以上"],rows,2)
    def peak(ax,d):
        xs = np.arange(-8,9)
        ax.axvspan(-2.5,2.5,color="#e6e9ee")
        for i,label in enumerate(["現行・全対象","補足・限定売変なし","補足・限定売変あり"]):
            g = (d if i==0 else d[d.flag==i-1]).groupby("pos")[["current_n","hits","n"]].sum().reindex(xs)
            ax.plot(xs,g["hits" if i else "current_n"]/g.n,marker="o",ms=3,
                    color=["#283849",rp.LINE_QTY,rp.PROMO_COLOR][i],label=label)
            if i:
                rp._count_row(ax,xs,g.n,["なし","あり"][i-1],i-1)
        ax.set_xticks(xs)
        rate_axis(ax)
    c = panels(ctx[ctx.view_id==2],"図9c　ピーク周辺の現行率と限定・売変別の補足率",
        "0＝計画ピーク。灰色帯は±2週。現行率は図4aと同じ全対象、補足率は各群内。図9a・9bと異なり数量ゼロも分母に含む。下段は群別の集約×週数。— は観測なし。",peak)
    return [a,b,c]


def heat(df,title,note,xs,labels):
    def draw(ax,d):
        m = d.pivot_table(index="band",columns="pos",values="n",aggfunc="sum").reindex(
            index=BANDS,columns=xs).fillna(0)
        n = m.sum()
        img = hm.draw_rate(ax,(m/n.replace(0,np.nan)).to_numpy())
        ax.set_yticks(range(10),BANDS)
        ax.set_xticks(range(len(xs)),labels)
        rp._count_row(ax,np.arange(len(xs)),n,"n")
        bar = ax.figure.colorbar(img,ax=ax,pad=.012,format=PercentFormatter(1,decimals=0))
        bar.ax.tick_params(labelsize=7)
    return panels(df,title,note+"　列内の指数構成比。灰色は該当なし。",draw)


def maximum_summary(runs):
    rows = []
    for (ssn,bu,v),d in runs[runs.view_id.isin([1,2])].groupby(["yrssn","bu_name","view_id"]):
        n = d.n.sum()
        freq = d.groupby("pos").n.sum().sort_index()
        cum = freq.cumsum()
        med = np.mean([cum.index[cum.searchsorted(k)] for k in [(n+1)//2,n//2+1]])
        outside = d[~d.band.isin([BANDS[3],"none"])]
        rows.append([ssn,bu,"全指数" if v==1 else "範囲外",n,f"{d.sum_w.sum()/n:.1f}",f"{med:g}",d.pos.max(),
            pct(d[d.pos>=3].n.sum(),n),pct(d.half_n.sum(),n),pct(d.full_n.sum(),n),
            pct(d.one_n.sum(),n) if v==1 else "—",pct(outside.full_n.sum(),n)])
    return table("図10f　販売集約ごとの最大同値連続週数",
        "率の分母は全集約。範囲外＝0.9以下・1.1以上（該当なしは0週）。半分・全期間は事業×シーズンの観測開始週から最終週までが基準。全期間1.0は全指数行のみ。",
        ["期","事業","対象指数","集約数","平均週数","中央値","最大週数","3週以上","半分以上","全期間同値","全期間1.0","全期間範囲外同値"],rows,2)


def run_pages(runs):
    end = int(runs.pos.max())
    xs = np.arange(1,end+1)
    sections = runs[runs.view_id==0]
    def hist(ax,d):
        bottom = np.zeros(end)
        for bands,color,label in zip([BANDS[:3],BANDS[3:4],BANDS[4:]],COLORS,["下方","通常範囲","上方"]):
            counts = d[d.band.isin(bands)].groupby("pos").n.sum().reindex(xs,fill_value=0)
            ax.bar(xs,counts,bottom=bottom,color=color,label=label)
            bottom += counts.to_numpy()
        decorate(ax,xs)
    def decorate(ax,x):
        ax.set_xticks(x)
        ax.axvline(2.5,ls="--",color="#555555",lw=1)
        ax.set_ylim(0,max(1,ax.get_ylim()[1]*1.24))
        ax.yaxis.set_major_locator(MaxNLocator(integer=True,nbins=5))
        ax.legend(ncol=3,loc="upper center",fontsize=8,frameon=False)
    a = panels(sections,"図10a　同じ指数が何週続いたか（区間数）",SCOPE+"　横軸は週数。破線の右が3週以上。",hist)
    b = heat(sections,"図10b　連続週数別の指数分布",SCOPE+"　n＝区間数。",xs,xs)
    rows = []
    for (ssn,bu),g in runs.groupby(["yrssn","bu_name"]):
        top = g[g.view_id==3].sort_values(["n","items_n","exact_idx"],ascending=[False,False,True])
        for j,r in enumerate(top.itertuples(),1):
            rows.append([ssn,bu,j,str(r.exact_idx),r.n,r.items_n,f"{r.sum_w/r.n:.2f}",r.longest])
        if top.empty:
            rows.append([ssn,bu,"—","該当なし",0,0,"—","—"])
    c = [table("図10c　同値3週以上の指数ランキング（各事業・全事業で上位10件）",
        "区間数の多い順。同数は該当集約数の多い順、次に指数の小さい順。同一集約の別区間は別件。通常範囲・限定売変も対象。",
        ["期","事業","順位","指数","区間数","該当集約数","平均連続週数","最大連続週数"],rows[i:i+40]) for i in range(0,len(rows),40)]
    maxima = runs[runs.view_id.isin([1,2])]
    def max_hist(ax,d):
        x = np.arange(end+1)
        for i in [1,2]:
            sub = d[d.view_id==i]
            counts = sub.groupby("pos").n.sum().reindex(x,fill_value=0)
            ax.bar(x+(-.2 if i==1 else .2), counts,width=.4,color=[rp.LINE_QTY,rp.PROMO_COLOR][i-1],
                   label=("全指数" if i==1 else "通常範囲外")+f"（全期間同値 {sub.full_n.sum()}件）")
        decorate(ax,x)
    d = panels(maxima,"図10d　販売集約ごとの最長連続週数（集約数）",
        "横軸は週数。通常範囲外は0.9以下・1.1以上の区間で集約ごとに再選択。該当なしは0週。破線の右が3週以上。",max_hist)
    e = [heat(maxima[(maxima.view_id==v)&(maxima.pos>0)],"図10e　最大連続週数別の指数分布　｜　"+label,
        "同率最長は最初の区間を採用。横軸は週数。n＝集約数。該当なしの0週は図10d参照。",xs,xs)
        for v,label in [(1,"全指数"),(2,"通常範囲外")]]
    return [a,b,*c,d,*e,maximum_summary(runs)]


def phase_pages(ctx):
    data = ctx[ctx.view_id==3]
    xs = np.arange(8)
    def draw(ax,d,direction):
        g = d.groupby("pos")[["n","up_n","down_n","hits"]].sum().reindex(xs)
        if direction:
            up = g.up_n/g.n
            ax.bar(xs,up,color=rp.UP_COLOR,label="上方／対象")
            ax.bar(xs,g.down_n/g.n,bottom=up,color=rp.DOWN_COLOR,label="下方／対象")
            values = g.hits/g.n
            rp._count_row(ax,xs,g.hits,"あり",1)
        else:
            values = g.n/g.n.sum()
            ax.bar(xs,values,color=[rp.LINE_QTY]*5+["#939eaa"]*3,label="全対象に占める割合")
        for x,y in enumerate(values):
            if pd.notna(y):
                ax.text(x,y+.02,f"{y:.1%}",ha="center",fontsize=7)
        ax.set_xticks(xs,PHASES)
        rp._count_row(ax,xs,g.n,"n")
        rate_axis(ax)
    a = panels(data,"図11a　計画数量の前週比の分布",PHASE_NOTE+"　n＝集約×週数。",lambda ax,d:draw(ax,d,False))
    b = panels(data,"図11b　波形の局面別に見た意思入れ率と方向",PHASE_NOTE+"　分母は局面別の全対象 n。補正後の局面から修正意図は判断できない。",lambda ax,d:draw(ax,d,True))
    c = heat(data,"図11c　波形の局面別に見た指数分布",PHASE_NOTE+"　n＝意思入れなしを含む集約×週数。",xs,PHASES)
    return [a,b,c]
