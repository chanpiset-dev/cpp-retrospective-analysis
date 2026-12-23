"""対象集約の絞り込みと表FをPDF内で確認するための数値表。"""
from pathlib import Path

import pandas as pd
from matplotlib import pyplot as plt

FILTER_SQL = Path(__file__).resolve().parents[2] / "sql" / "00_check_filter_impact.sql"
KEY = ["bu_name", "yrssn"]


def synthetic_counts(summary):
    """本番の条件判定を代替しない、表示確認専用の架空件数。"""
    x = summary.groupby(KEY, as_index=False).sls_sum_cnt.sum().rename(columns={"sls_sum_cnt": "final_n"})
    n = x.final_n
    # 例示用にMDだけ不適合、開始だけ不適合、終了だけ不適合の集約を追加。
    x = x.assign(base_n=n+9, md_n=n+7, start_n=n+6, end_n=n+5,
                 md_start_n=n+4, md_end_n=n+3, dates_n=n+2)
    return pd.concat([x, x.assign(yrssn="ALL"), x.assign(bu_name="ALL"),
                      x.assign(bu_name="ALL", yrssn="ALL")]).groupby(KEY, as_index=False).sum()


def prepare_counts(raw, summary):
    x = raw.copy()
    if x.duplicated(KEY).any():
        raise ValueError("対象集約数に事業・シーズンの重複があります")
    detail = x[(x.bu_name != "ALL") & (x.yrssn != "ALL")]
    a = detail.set_index(KEY).final_n
    b = summary.groupby(KEY).sls_sum_cnt.sum()
    if not a.sub(b, fill_value=0).eq(0).all():
        raise ValueError("対象確認SQLの最終集約数と表Fが不一致です。中間テーブルの更新日と対象条件を確認してください。")
    for col in ["base_n","md_n","md_start_n","final_n","start_n","end_n","dates_n","md_end_n"]:
        totals = x.set_index(KEY)[col]
        for (bu, ss), count in totals.items():
            rows = detail
            if bu != "ALL":
                rows = rows[rows.bu_name == bu]
            if ss != "ALL":
                rows = rows[rows.yrssn == ss]
            if rows[col].sum() != count:
                raise ValueError(f"{bu} {ss} の {col} 合計が一致しません")
    for label, before, after in [("drop_md","base_n","md_n"), ("drop_start","md_n","md_start_n"),
                                 ("drop_end","md_start_n","final_n"), ("drop_total","base_n","final_n")]:
        x[label] = x[before] - x[after]
        if x[label].lt(0).any():
            raise ValueError("除外後に件数が増加しています")
    x["keep_rate"] = x.final_n / x.base_n.where(x.base_n > 0)
    x["drop_rate"] = 1 - x.keep_rate
    return x


def _page(title, note, synthetic):
    fig = plt.figure(figsize=(16.54, 11.69))
    fig.text(.035,.935,title,fontsize=20,color="#19354b",weight="bold")
    fig.text(.035,.89,note,fontsize=11,color="#334b5d")
    fig.text(.035,.03,"CPP 26SS   /   評価断面 2025-08-25     •     — は分母ゼロまたは値なし",fontsize=9)
    if synthetic:
        fig.text(.965,.94,"ダミーデータ",ha="right",color="#ac4b1d",fontsize=12)
    return fig


def _table(fig, frame, columns, rect, emphasis=()):
    ax = fig.add_axes(rect)
    ax.axis("off")
    def fmt(v, spec):
        if pd.isna(v):
            return "—"
        return "合計" if v == "ALL" else format(v, spec)
    values = [[fmt(row[k],spec) for k,_,spec in columns] for _,row in frame.iterrows()]
    grid = ax.table(cellText=values, colLabels=[label for _,label,_ in columns],
                    cellLoc="center", bbox=[0,0,1,1])
    grid.auto_set_font_size(False)
    grid.set_fontsize(10)
    for (r,c),cell in grid.get_celld().items():
        cell.set_edgecolor("white")
        if r == 0:
            cell.set_facecolor("#08665e" if c in emphasis else "#213f58")
            cell.get_text().set_color("white")
            cell.set_height(cell.get_height()*1.5)
        else:
            total = "合計" in values[r-1][:2]
            cell.set_facecolor("#d9e7f0" if total else "#daf2ec" if c in emphasis else
                               "#f3f6f9" if r % 2 else "#eaf0f5")
            if total:
                cell.get_text().set_weight("bold")


LABELS = [("bu_name","事業",""), ("yrssn","シーズン","")]


def count_page(x, synthetic=False, comparison=False):
    if comparison:
        fig = _page("参考　条件の組み合わせ別に残る販売集約数",
                    "各列は同じ基準母集団に見出しの条件だけを適用した結果。複数の条件は同一単品で満たす必要がある。", synthetic)
        fields = [("base_n","基準"),("md_n","MDのみ"),("start_n","開始のみ"),("end_n","終了のみ"),
                  ("md_start_n","MD＋開始"),("md_end_n","MD＋終了"),("dates_n","開始＋終了"),("final_n","全条件")]
        columns = LABELS + [(k,l,",.0f") for k,l in fields]
        emphasis = [9]
    else:
        fig = _page("評価対象　条件ごとの販売集約数",
                    "基準は評価期間内の計画数量合計が正の販売集約（80番台部門を除く）。MD、開始日、終了日の順に条件を追加。各除外数はその段階で減った集約数。", synthetic)
        fields = [("base_n","基準"),("drop_md","MDで除外"),("md_n","MD適用後"),
                  ("drop_start","開始日で除外"),("md_start_n","開始日適用後"),("drop_end","終了日で除外"),
                  ("final_n","最終対象"),("drop_total","除外合計")]
        columns = LABELS + [(k,l,",.0f") for k,l in fields] + [
            ("drop_rate","除外率",".1%"),("keep_rate","残存率",".1%")]
        emphasis = [8,11]
    _table(fig,x,columns,[.035,.16,.93,.69],emphasis)
    fig.text(.035,.115,"MDは1・2・3。26Spは2025年11〜12月開始、2026年7月31日以降終了。26Suは2025年12月〜2026年2月開始、2026年8月31日以降終了。",fontsize=10)
    note = ("例として「開始＋終了」はMDを問わず、同じ単品が両方の日付条件を満たす集約数。各列には重複があるため合算しない。" if comparison else
            "同じ単品が全条件を満たせば集約を採用。除外合計＝基準 − 最終対象。除外率＝除外合計 ÷ 基準。残存率＝最終対象 ÷ 基準。")
    fig.text(.035,.078,note + " 合計は延べ集約数。",fontsize=10)
    return fig


def summary_page(s, synthetic=False):
    fig = _page("表F　事業・シーズン別の実数と割合",
                "上段は販売集約数。「あり」は1週以上、「近傍にあり」は計画数量が最大の週とその前後2週のいずれかに意思入れがある集約。どちらの率も分母は「対象」。", synthetic)
    top = [("sls_sum_cnt","対象"),("adjusted_count","あり"),("adjusted_near_peak_sls_sum_cnt","近傍にあり"),
           ("up_sls_sum_cnt","上方あり"),("down_sls_sum_cnt","下方あり"),("both_sls_sum_cnt","両方向"),
           ("multi_peak_sls_sum_cnt","複数ピーク")]
    rates = ["意思入れあり集約率","ピーク近傍の意思入れあり集約率","上方調整を含む集約の割合"]
    _table(fig,s,LABELS+[(k,l,",.0f") for k,l in top]+[(k,l,".1%") for k,l in zip(rates,
           ["あり率","近傍あり率","上方あり\n÷あり"])],[.035,.515,.93,.34],[3,9])
    fig.text(.035,.49,"「両方向」は上方あり・下方ありの両方に含む。上方ありの割合は「あり」が分母。「複数ピーク」は計画数量が最大の週が2週以上ある集約。",fontsize=10)
    fig.text(.035,.445,"下段は販売集約×週で数える。あり週率＝あり週数 ÷ 対象週数。数量シェア＝あり集約の全評価期間の計画数量（意思入れなしの週を含む）÷ 全計画数量。",fontsize=10)
    _table(fig,s,LABELS+[
        ("plan_week_count","対象週数",",.0f"),("adjusted_week_count","あり週数",",.0f"),
        ("意思入れ率","あり週率",".1%"),("total_plan_qty","全計画数量",",.1f"),
        ("adjusted_plan_qty","あり集約の数量",",.1f"),("意思入れあり数量シェア","数量シェア",".1%"),
        ("median_adjusted_deviation","指数乖離",".3f")],[.035,.10,.93,.32],[4,7])
    fig.text(.035,.066,"指数乖離は意思入れありの週だけで |指数 − 1| を集約ごとに平均し、部門ごとの中央値を求め、さらにその中央値を表示。",fontsize=10)
    return fig
