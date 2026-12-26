#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
策略评估：是否在 1 月先卖出、春节后再买回？
持仓：LH2705-C-9000 + LH2705-C-9300（到期 2027-04-19）+ LH2707 期货多头
- 卖出时点 t_sell=34天(约1-29)，买回时点 t_rebuy 敏感: 51天(2-15节后首日)/62天(2-26)/77天(3-13)
- 核心：计算「卖价 - 买回价」的价差分布（高抛低吸能否赚到、踏空风险）
- 期权权利金含 Theta（横盘时卖高买低天然有利）
- 策略对比：A 持有到目标(+45%期权/+5%期货) vs B 1月末卖、春节后买回再持有到目标
- 同一组漂移(不人为给1月单独塞负漂移)，差异只来自路径本身
输出 data/clean/jan_sell_rebuy.json
"""
import json
import math
import os
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "data", "clean", "jan_sell_rebuy.json")
F0_5, F0_7 = 9465.0, 10775.0
S5, S7 = 0.27, 0.25
K_LIST = [9000.0, 9300.0]
IV, R = 0.246, 0.02
OPT_DAYS = 114
TOT_DAYS = 151
T_SELL = 34          # 1-29 周五
REBUYS = {"节后首日(2-15,51天)": 51, "2月底(2-26,62天)": 62, "3月中(3-13,77天)": 77}
OPT_MULT = 1.45
FUT_MULT = 1.05
DRIFTS = {"偏空_磨底": -0.10, "中性_无方向": 0.0, "基准_温和修复": {"LH2705": 0.181, "LH2707": 0.115}}
RHO = 0.90
N_PATHS = 100000


_vPhi = np.vectorize(lambda x: 0.5 * (1.0 + math.erf(x / math.sqrt(2.0))))


def Phi(x):
    return _vPhi(np.asarray(x, dtype=float))


def b76(F, K, tau):
    if tau <= 0:
        return np.maximum(F - K, 0.0)
    s = IV * math.sqrt(tau)
    d1 = (np.log(F / K) + 0.5 * IV * IV * tau) / s
    d2 = d1 - s
    return np.exp(-R * tau) * (F * Phi(d1) - K * Phi(d2))


T0 = OPT_DAYS / 365.0
P0 = {K: b76(F0_5, K, T0) for K in K_LIST}
targetP = {K: P0[K] * OPT_MULT for K in K_LIST}


def fstar45(K, tau):
    if tau <= 1e-6:
        return K + targetP[K]
    lo, hi = K, F0_5 * 2
    for _ in range(70):
        mid = (lo + hi) / 2
        if b76(mid, K, tau) < targetP[K]:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


FSTAR = {K: np.array([fstar45(K, max((OPT_DAYS - d) / 365.0, 0.0)) for d in range(OPT_DAYS + 1)]) for K in K_LIST}


def pct_stats(arr):
    return {
        "mean": round(float(arr.mean()) * 100, 2),
        "median": round(float(np.median(arr)) * 100, 2),
        "p10": round(float(np.percentile(arr, 10)) * 100, 2),
        "p90": round(float(np.percentile(arr, 90)) * 100, 2),
    }


def run(mu5, mu7, seed=42):
    rng = np.random.default_rng(seed)
    nu5, nu7 = mu5 - 0.5 * S5 * S5, mu7 - 0.5 * S7 * S7
    L = np.linalg.cholesky(np.array([[1.0, RHO], [RHO, 1.0]]))
    f5 = np.full(N_PATHS, F0_5)
    f7 = np.full(N_PATHS, F0_7)
    # 记录 t<=T_SELL 是否已触及各目标
    hit_before_sell = {"opt_9000": np.zeros(N_PATHS, bool), "opt_9300": np.zeros(N_PATHS, bool), "fut": np.zeros(N_PATHS, bool)}
    snap = {}   # 关键时点快照
    key_days = set([T_SELL] + list(REBUYS.values()))
    fut_bar = F0_7 * FUT_MULT
    dt = 1.0 / 365.0
    sd5, sd7 = S5 * math.sqrt(dt), S7 * math.sqrt(dt)
    for d in range(1, TOT_DAYS + 1):
        z = rng.standard_normal((2, N_PATHS))
        e5 = L[0, 0] * z[0] + L[0, 1] * z[1]
        e7 = L[1, 0] * z[0] + L[1, 1] * z[1]
        f5 = f5 * np.exp(nu5 * dt + sd5 * e5)
        f7 = f7 * np.exp(nu7 * dt + sd7 * e7)
        if d <= T_SELL:
            for K in K_LIST:
                hit_before_sell[f"opt_{int(K)}"] |= (f5 >= FSTAR[K][d])
            hit_before_sell["fut"] |= (f7 >= fut_bar)
        if d in key_days:
            snap[d] = {"f5": f5.copy(), "f7": f7.copy()}
    return snap, hit_before_sell


res = {"meta": {
    "as_of": "2026-12-26", "F0": {"LH2705": F0_5, "LH2707": F0_7},
    "t_sell_day": T_SELL, "rebuys": REBUYS, "opt_expiry_days": OPT_DAYS,
    "P0_model": {str(int(K)): round(P0[K], 1) for K in K_LIST},
    "sigma": {"LH2705": S5, "LH2707": S7}, "iv": IV, "r": R, "rho": RHO,
    "n_paths": N_PATHS,
    "method": "相关双GBM日频路径；价差=(卖出价-买回价)/卖出价；期权权利金Black-76含Theta；同一漂移不人为给1月加负漂移",
    "note": "价差为正=高抛低吸赚到；为负=卖飞/买回更贵。期权横盘时因Theta天然价差为正",
}, "scenarios": {}}

for dk in DRIFTS:
    mus = DRIFTS[dk] if isinstance(DRIFTS[dk], dict) else {c: DRIFTS[dk] for c in ("LH2705", "LH2707")}
    snap, hit_before = run(mus["LH2705"], mus["LH2707"])
    sc = {"hit_before_sell_pct": {k: round(float(v.mean()) * 100, 1) for k, v in hit_before.items()}, "rebuys": {}}
    for rb_name, rb_day in REBUYS.items():
        fs5, fs7 = snap[T_SELL]["f5"], snap[T_SELL]["f7"]
        fr5, fr7 = snap[rb_day]["f5"], snap[rb_day]["f7"]
        # 期货2707价差
        dif_fut = (fs7 - fr7) / fs7
        # 期权价差（卖时点权利金 vs 买回时点权利金）
        tau_s = (OPT_DAYS - T_SELL) / 365.0
        tau_r = (OPT_DAYS - rb_day) / 365.0
        entry = {
            "fut2707_buyback_cheaper_pct": round(float((dif_fut > 0).mean()) * 100, 1),
            "fut2707_spread": pct_stats(dif_fut),
            "opt": {},
        }
        for K in K_LIST:
            ps = b76(fs5, K, tau_s)
            pr = b76(fr5, K, tau_r)
            dif = (ps - pr) / P0[K]   # 以初始权利金归一化，避免 ps→0 除零
            entry["opt"][f"C{int(K)}"] = {
                "buyback_cheaper_pct": round(float((pr < ps).mean()) * 100, 1),
                "spread": pct_stats(dif),
            }
        sc["rebuys"][rb_name] = entry
    res["scenarios"][dk] = sc

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)

print("=== 1月末卖出前已触及目标(则直接止盈,无需买回) ===")
for dk, sc in res["scenarios"].items():
    print(f"  {dk:12s}: {sc['hit_before_sell_pct']}")
print("\n=== 卖价-买回价 价差（正=高抛低吸赚到；买回更便宜概率）===")
for dk, sc in res["scenarios"].items():
    for rb, e in sc["rebuys"].items():
        o9, o93 = e["opt"]["C9000"], e["opt"]["C9300"]
        print(f"  {dk:12s} | {rb:18s}: 期货2707买回更便宜={e['fut2707_buyback_cheaper_pct']:5.1f}% 均值价差={e['fut2707_spread']['mean']:+.2f}% | "
              f"期权C9000={o9['buyback_cheaper_pct']:5.1f}% 均值{o9['spread']['mean']:+.2f}% | C9300={o93['buyback_cheaper_pct']:5.1f}% 均值{o93['spread']['mean']:+.2f}%")
print("\n输出:", OUT)
