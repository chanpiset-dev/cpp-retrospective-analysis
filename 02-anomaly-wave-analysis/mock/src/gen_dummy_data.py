"""ダミーデータ生成。実データ・外部テーブルには一切アクセスしない。

出力（mock/data/）
- sales_agg_master.csv        販売集約の属性・販売期間
- plan_snapshot_weekly.csv    タスク①の sls_sum_weekly_sales_plan_snapshot を模した週次計画（販売集約 × 週）
- plan_agg_master.csv         計画集約の属性
- plan_agg_weekly.csv         CPP波形・実績・欠品補正（計画集約 × 週）
- agg_mapping.csv             販売集約 ↔ 計画集約の対応（重複・未対応を含む）
- dummy_truth_labels.csv      仕込んだ異常の正解ラベル（検出力の動作確認にだけ使う）

列名・粒度は仮置き。実テーブルの定義は未確認。
"""
import numpy as np
import pandas as pd

from common import (
    ACTUAL_CUTOFF, BUS, DATA_DIR, EVAL_WINDOW, HORIZON_END, HORIZON_START,
    SEASONS, SNAPSHOT_WK,
)

SEED = 20260101
N_SALES_PER_BU_SSN = 60
DEPTS = ["11", "12", "13", "21", "22", "31", "32", "41", "51", "61"]

START_CHOICES = {
    "Sp": [(2025, 10), (2025, 11), (2025, 11), (2025, 12), (2025, 12), (2026, 1)],
    "Su": [(2025, 11), (2025, 12), (2025, 12), (2026, 1), (2026, 2), (2026, 3)],
}
END_CHOICES = {
    "Sp": [(2026, 5), (2026, 6), (2026, 7), (2026, 7), (2026, 8), (2026, 8)],
    "Su": [(2026, 6), (2026, 7), (2026, 8), (2026, 8), (2026, 8), (2026, 8)],
}
INTENT_TYPES = ["none", "auto_small", "const_run", "up_mid", "up_strong",
                "down_mid", "down_strong", "spike_week", "mixed"]
INTENT_P = [0.40, 0.12, 0.07, 0.12, 0.07, 0.08, 0.04, 0.05, 0.05]
ERROR_TYPES = ["none", "peak_shift", "total_over", "total_under", "spike",
               "double_peak", "ramp_miss", "noise_high"]
ERROR_P = [0.60, 0.09, 0.06, 0.06, 0.05, 0.05, 0.06, 0.03]

WEEKS = pd.date_range(HORIZON_START, HORIZON_END, freq="W-MON")
N = len(WEEKS)


def week_idx(year: int, month: int, rng, spread: int = 3) -> int:
    first = pd.Timestamp(year=year, month=month, day=1)
    i = int(WEEKS.searchsorted(first))
    return int(np.clip(i + rng.integers(0, spread), 0, N - 1))


def base_wave(s: int, e: int, rng) -> np.ndarray:
    """販売期間 s〜e の需要波形（単峰＋立上り）。"""
    idx = np.arange(N)
    length = e - s + 1
    c = s + length * rng.uniform(0.2, 0.55)
    sigma = max(length * rng.uniform(0.12, 0.22), 2.0)
    w = np.exp(-0.5 * ((idx - c) / sigma) ** 2) + 0.08
    w = w * np.minimum(1.0, (idx - s + 1) / 4.0)
    w[(idx < s) | (idx > e)] = 0.0
    total = rng.lognormal(np.log(8000), 0.8)
    return w / w.sum() * total


def shift(x: np.ndarray, k: int) -> np.ndarray:
    out = np.zeros_like(x)
    if k >= 0:
        out[k:] = x[: N - k]
    else:
        out[:k] = x[-k:]
    return out


def make_adjst(kind: str, cand: np.ndarray, rng) -> np.ndarray:
    adj = np.ones(N)
    if len(cand) < 12:
        return adj

    def run(length, lo, hi):
        length = min(length, len(cand))
        st = rng.integers(0, len(cand) - length + 1)
        sel = cand[st: st + length]
        adj[sel] = np.round(rng.uniform(lo, hi, len(sel)), 2)
        return sel

    if kind == "auto_small":
        sel = rng.choice(cand, size=max(3, len(cand) // 4), replace=False)
        adj[sel] = np.round(rng.uniform(0.93, 1.07, len(sel)), 2)
    elif kind == "const_run":
        length = int(rng.integers(3, 7))
        st = rng.integers(0, len(cand) - length + 1)
        adj[cand[st: st + length]] = round(float(rng.uniform(1.15, 1.4)), 2)
    elif kind == "up_mid":
        run(int(rng.integers(4, 11)), 1.15, 1.4)
    elif kind == "up_strong":
        run(int(rng.integers(3, 9)), 1.5, 2.2)
    elif kind == "down_mid":
        run(int(rng.integers(4, 11)), 0.65, 0.85)
    elif kind == "down_strong":
        run(int(rng.integers(3, 9)), 0.3, 0.5)
    elif kind == "spike_week":
        for w in rng.choice(cand, size=int(rng.integers(1, 3)), replace=False):
            adj[w] = round(float(rng.choice([rng.uniform(2.5, 3.5), rng.uniform(0.15, 0.3)])), 2)
    elif kind == "mixed":
        length = int(rng.integers(6, 11))
        st = rng.integers(0, len(cand) - length + 1)
        sel = cand[st: st + length]
        half = len(sel) // 2
        adj[sel[:half]] = np.round(rng.uniform(1.2, 1.5, half), 2)
        adj[sel[half:]] = np.round(rng.uniform(0.6, 0.85, len(sel) - half), 2)
    return adj


def main():
    rng = np.random.default_rng(SEED)
    DATA_DIR.mkdir(exist_ok=True)
    sales_rows, snap_rows, plan_master, plan_weekly, mapping, truth = [], [], [], [], [], []
    sales_counter = 0

    for bu in BUS:
        for ssn in SEASONS:
            lo, hi = EVAL_WINDOW[ssn]
            eval_mask = (WEEKS >= lo) & (WEEKS <= hi)
            # 計画集約へのグルーピング（1〜3販売集約）
            groups, remaining = [], N_SALES_PER_BU_SSN
            while remaining > 0:
                g = min(int(rng.choice([1, 1, 1, 2, 2, 3])), remaining)
                groups.append(g)
                remaining -= g
            sales_ids_all = []
            for pi, gsize in enumerate(groups):
                plan_cd = f"P-{bu}-{ssn}-{pi:03d}"
                members = []
                for _ in range(gsize):
                    sales_counter += 1
                    sid = f"S-{bu}-{ssn}-{sales_counter:04d}"
                    dept = str(rng.choice(DEPTS + ["81", "82"], p=[0.094] * 10 + [0.03, 0.03]))
                    md_cat = int(rng.choice([1, 2, 3, 4], p=[0.4, 0.3, 0.22, 0.08]))
                    sy, sm = START_CHOICES[ssn][rng.integers(0, 6)]
                    ey, em = END_CHOICES[ssn][rng.integers(0, 6)]
                    s = week_idx(sy, sm, rng)
                    e = max(week_idx(ey, em, rng), s + 12)
                    e = min(e, N - 1)
                    has_wave = bool(rng.random() > 0.08)
                    before = base_wave(s, e, rng)
                    active = np.where(before > 0)[0]
                    cand = np.array([i for i in active if eval_mask[i]])
                    kind = str(rng.choice(INTENT_TYPES, p=INTENT_P))
                    adj = make_adjst(kind, cand, rng)
                    prom = np.zeros(N)
                    mkdn = np.zeros(N)
                    if len(cand) > 10 and rng.random() < 0.12:
                        st = rng.integers(0, len(cand) - 4)
                        sel = cand[st: st + int(rng.integers(2, 5))]
                        prom[sel] = 1
                    if len(cand) > 10 and rng.random() < 0.08:
                        st = rng.integers(0, len(cand) - 3)
                        sel = cand[st: st + int(rng.integers(2, 4))]
                        mkdn[sel] = np.round(rng.uniform(0.1, 0.3), 2)
                    flagged = (prom > 0) | (mkdn > 0)
                    over = flagged & (rng.random(N) < 0.5)
                    adj[over] = np.round(rng.uniform(1.3, 1.8, over.sum()), 2)
                    in_snapshot = bool(rng.random() > 0.05)
                    sales_rows.append(dict(
                        bu=bu, ssn=ssn, sls_sum_cd=sid, dept_cd=dept, md_cat=md_cat,
                        sale_start=WEEKS[s], sale_end=WEEKS[e], has_cpp_wave=has_wave,
                        in_snapshot=in_snapshot))
                    truth.append(dict(level="sales", agg_cd=sid, bu=bu, ssn=ssn,
                                      dept_cd=dept, truth_type=kind))
                    if in_snapshot:
                        for i in active:
                            snap_rows.append((SNAPSHOT_WK, bu, ssn, sid, dept, md_cat,
                                              WEEKS[i], adj[i], round(before[i] * adj[i], 2),
                                              int(prom[i]), mkdn[i]))
                    members.append(dict(sid=sid, before=before, kind=kind, dept=dept,
                                        md_cat=md_cat, s=s, e=e, has_wave=has_wave))
                    sales_ids_all.append((sid, plan_cd))
                # 計画集約: メンバーの合算波形をCPP波形とする
                cpp = sum(m["before"] for m in members)
                s_p = min(m["s"] for m in members)
                e_p = max(m["e"] for m in members)
                dept_p = members[0]["dept"]
                up_intent = any(m["kind"] in ("up_mid", "up_strong") for m in members)
                kind = str(rng.choice(ERROR_TYPES, p=ERROR_P))
                if kind == "none" and up_intent and rng.random() < 0.4:
                    kind = "total_under"  # 仕込み: 上方意思入れが入った集約は予測不足が多い
                if kind == "none" and bu == "KR" and dept_p == "12" and rng.random() < 0.35:
                    kind = "peak_shift"  # 仕込み: KR×部門12はピークずれが多い
                act = cpp.copy()
                active = np.where(cpp > 0)[0]
                a_eval = np.array([i for i in active if eval_mask[i]])
                if kind == "peak_shift":
                    act = shift(cpp, int(rng.choice([-4, -3, -2, 2, 3, 4])))
                elif kind == "total_over":
                    act = cpp * rng.uniform(0.55, 0.7)
                elif kind == "total_under":
                    act = cpp * rng.uniform(1.4, 1.8)
                elif kind == "double_peak":
                    act = (0.5 * cpp + 0.5 * shift(cpp, int(rng.integers(8, 11))))
                    act *= cpp.sum() / max(act.sum(), 1e-9)
                elif kind == "ramp_miss":
                    k = max(int(len(active) * 0.25), 1)
                    act[active[:k]] *= rng.uniform(0.3, 0.5)
                    act[active[k:]] *= 1.1
                elif kind == "spike" and len(a_eval) > 0:
                    act[rng.choice(a_eval)] *= rng.uniform(3.5, 6.0)
                sd = 0.35 if kind == "noise_high" else 0.10
                act = act * rng.lognormal(0, sd, N)
                # 欠品: ピーク付近の連続数週で実績が欠ける。多くは補正量あり、一部は補正なし
                sdays = np.zeros(N)
                raw = act.copy()
                corr = np.zeros(N)
                stockout_type = "none"
                if rng.random() < 0.18 and len(active) > 8:
                    pk = int(np.argmax(act))
                    st = max(pk - int(rng.integers(0, 3)), 0)
                    sel = np.arange(st, min(st + int(rng.integers(3, 7)), N))
                    sdays[sel] = rng.integers(3, 8, len(sel))
                    frac = sdays[sel] / 7 * rng.uniform(0.5, 0.9, len(sel))
                    raw[sel] = act[sel] * (1 - frac)
                    if rng.random() < 0.85:
                        corr[sel] = act[sel] * frac * rng.uniform(0.85, 1.05, len(sel))
                        stockout_type = "corrected"
                    else:
                        corr[sel] = np.nan
                        stockout_type = "uncorrected"
                avail = WEEKS <= ACTUAL_CUTOFF
                raw = np.where(avail, raw, np.nan)
                corr = np.where(avail, corr, np.nan)
                missing = False
                if rng.random() < 0.05 and len(a_eval) > 6:
                    miss = rng.choice(a_eval, size=int(rng.integers(2, 4)), replace=False)
                    raw[miss] = np.nan
                    corr[miss] = np.nan
                    missing = True
                if rng.random() < 0.03 and len(a_eval) > 8:
                    keep = rng.choice(a_eval, size=5, replace=False)
                    mask = np.zeros(N, bool)
                    mask[keep] = True
                    raw = np.where(mask, raw, np.nan)
                    corr = np.where(mask, corr, np.nan)
                    kind = "short_actual"  # 実績が数週しかない（対象週不足の例）
                if rng.random() < 0.03:
                    raw = np.where(avail, 0.0, np.nan)
                    corr = np.where(avail, 0.0, np.nan)
                    kind = "zero_actual"
                has_wave_p = any(m["has_wave"] for m in members)
                plan_master.append(dict(
                    bu=bu, ssn=ssn, plan_agg_cd=plan_cd, dept_cd=dept_p,
                    md_cat=members[0]["md_cat"], sale_start=WEEKS[s_p],
                    sale_end=WEEKS[e_p], has_cpp_wave=has_wave_p))
                truth.append(dict(level="plan", agg_cd=plan_cd, bu=bu, ssn=ssn,
                                  dept_cd=dept_p, truth_type=kind,
                                  stockout_type=stockout_type, has_missing_weeks=missing))
                for i in range(N):
                    plan_weekly.append((bu, ssn, plan_cd, WEEKS[i], round(cpp[i], 2),
                                        raw[i], sdays[i], corr[i]))
                # 対応表
                for m in members:
                    r = rng.random()
                    if r < 0.05:
                        continue  # 未対応
                    method = "sku_based" if r < 0.11 else "master_direct"
                    mapping.append((bu, ssn, m["sid"], plan_cd, method, 1))
            # 重複対応（同一販売集約が別の計画集約にも紐づく）
            plan_codes = [f"P-{bu}-{ssn}-{i:03d}" for i in range(len(groups))]
            for sid, pc in sales_ids_all:
                if rng.random() < 0.04:
                    other = str(rng.choice([c for c in plan_codes if c != pc]))
                    mapping.append((bu, ssn, sid, other, "master_direct", 2))
    # 重複側の n_candidates を揃える
    map_df = pd.DataFrame(mapping, columns=["bu", "ssn", "sls_sum_cd", "plan_agg_cd",
                                            "mapping_method", "n_candidates"])
    cnt = map_df.groupby("sls_sum_cd")["plan_agg_cd"].transform("nunique")
    map_df["n_candidates"] = cnt

    pd.DataFrame(sales_rows).to_csv(DATA_DIR / "sales_agg_master.csv", index=False)
    pd.DataFrame(snap_rows, columns=[
        "snapshot_wk", "bu", "ssn", "sls_sum_cd", "dept_cd", "md_cat", "wk_start_dt",
        "adjst_val", "sls_qty", "prom_perd", "mkdn_rtio"]).to_csv(
        DATA_DIR / "plan_snapshot_weekly.csv", index=False)
    pd.DataFrame(plan_master).to_csv(DATA_DIR / "plan_agg_master.csv", index=False)
    pd.DataFrame(plan_weekly, columns=[
        "bu", "ssn", "plan_agg_cd", "wk_start_dt", "cpp_qty", "actual_raw_qty",
        "stockout_days", "stockout_corr_qty"]).to_csv(DATA_DIR / "plan_agg_weekly.csv", index=False)
    map_df.to_csv(DATA_DIR / "agg_mapping.csv", index=False)
    pd.DataFrame(truth).to_csv(DATA_DIR / "dummy_truth_labels.csv", index=False)
    print({p.name: p.stat().st_size // 1024 for p in DATA_DIR.glob("*.csv")})


if __name__ == "__main__":
    main()
