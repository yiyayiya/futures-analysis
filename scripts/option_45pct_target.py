#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
完整持仓目标重算：期权腿目标=权利金涨45%，期货腿目标=标的涨5%
持仓：LH2705-C-9000 + LH2705-C-9300（到期 2027-04-19，114天）+ LH2707 期货多头
资金期限 5 个月（至 2027-05-26，151天）
- 等价加速：期权价格随标的单调增、随剩余时间递减(Theta)，故每个时点 τ 存在唯一标的门槛
  F*(τ) 使 Black-76 价格 = 1.45 × P0；路径中只需判断 F_t >= F*(τ_t)
- 相关双 GBM ρ=0.90（敏感性 0.80/0.95），20万条
输出 data/clean/option_45pct.json
"""
import json
import math
import os
import datetime
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "data", "clean", "option_45pct.json")
START = datetime.date(2026, 12, 26)
EXP_OPT = datetime.date(2027, 4, 19)
END_5M = datetime.date(2027, 5, 26)
OPT_DAYS = (EXP_OPT - START).days      # 114
TOT_DAYS = (END_5M - START).days       # 151
F0_5, F0_7 = 9465.0, 10775.0
S5, S7 = 0.27, 0.25
K_LIST = [9000.0, 9300.0]
IV, R = 0.246, 0.02
OPT_MULT = 1.45
FUT_MULT = 1.05
DRIFTS = {"偏空_磨底": -0.10, "中性_无方向": 0.0, "基准_温和修复": {"LH2705": 0.181, "LH2707": 0.115}}
RHOS = [0.80, 0.90, 0.95]
N_PATHS = 200000
SUB = 2
N_STEPS = TOT_DAYS * SUB


def Phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def b76(F, K, tau):
    if tau <= 0:
        return max(F - K, 0.0)
    s = IV * math.sqrt(tau)
    d1 = (math.log(F / K) + 0.5 * IV * IV * tau) / s
    d2 = d1 - s
    return math.exp(-R * tau) * (F * Phi(d1) - K * Phi(d2))


T0 = OPT_DAYS / 365.0
P0 = {K: b76(F0_5, K, T0) for K in K_LIST}
targetP = {K: P0[K] * OPT_MULT for K in K_LIST}


def fstar(K, tau):
    """使 b76(F,K,tau)=targetP[K] 的标的门槛 F*"""
    if tau <= 1e-6:
        return K + targetP[K]
    lo, hi = K, F0_5 * 2
    for _ in range(80):
        mid = (lo + hi) / 2
        if b76(mid, K, tau) < targetP[K]:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# 预计算每个时点的标的门槛（数组，长度 N_STEPS+1）
FSTAR = {}
for K in K_LIST:
    arr = np.zeros(N_STEPS + 1)
    for step in range(N_STEPS + 1):
        day = step / SUB
        tau = max((OPT_DAYS - day) / 365.0, 0.0)
        arr[step] = fstar(K, tau)
    FSTAR[K] = arr

STATIC = {int(K): [round(FSTAR[K][0]), round((FSTAR[K][0] / F0_5 - 1) * 100, 1)] for K in K_LIST}
STATIC_END = {int(K): [round(FSTAR[K][OPT_DAYS * SUB]), round((FSTAR[K][OPT_DAYS * SUB] / F0_5 - 1) * 100, 1)] for K in K_LIST}


def simulate(mu5, mu7, rho, seed=42):
    rng = np.random.default_rng(seed)
    nu5, nu7 = mu5 - 0.5 * S5 * S5, mu7 - 0.5 * S7 * S7
    L = np.linalg.cholesky(np.array([[1.0, rho], [rho, 1.0]]))
    dt = (TOT_DAYS / 365.0) / N_STEPS
    f5 = np.full(N_PATHS, F0_5)
    f7 = np.full(N_PATHS, F0_7)
    hit_opt = {K: np.zeros(N_PATHS, dtype=bool) for K in K_LIST}
    hit_fut = np.zeros(N_PATHS, dtype=bool)
    fut_bar = F0_7 * FUT_MULT
    for step in range(N_STEPS):
        z = rng.standard_normal((2, N_PATHS))
        e5 = L[0, 0] * z[0] + L[0, 1] * z[1]
        e7 = L[1, 0] * z[0] + L[1, 1] * z[1]
        f5 = f5 * np.exp(nu5 * dt + S5 * math.sqrt(dt) * e5)
        f7 = f7 * np.exp(nu7 * dt + S7 * math.sqrt(dt) * e7)
        if step < OPT_DAYS * SUB:
            for K in K_LIST:
                hit_opt[K] |= (f5 >= FSTAR[K][step + 1])
        hit_fut |= (f7 >= fut_bar)
    out = {"fut_pct": round(float(hit_fut.mean()) * 100, 1)}
    for K in K_LIST:
        out[f"opt_{int(K)}_pct"] = round(float(hit_opt[K].mean()) * 100, 1)
        out[f"both_{int(K)}_pct"] = round(float((hit_opt[K] & hit_fut).mean()) * 100, 1)
    out["both_any_opt_pct"] = round(float(((hit_opt[K_LIST[0]] | hit_opt[K_LIST[1]]) & hit_fut).mean()) * 100, 1)
    return out


res = {"meta": {
    "as_of": "2026-12-26",
    "holdings": ["LH2705-C-9000(到期04-19)", "LH2705-C-9300(到期04-19)", "LH2707期货多头"],
    "S0": {"LH2705": F0_5, "LH2707": F0_7},
    "opt_target": "权利金 >= 1.45 × 当前(12-26)理论权利金",
    "fut_target": "LH2707 >= 11314 (+5%)",
    "P0_model": {str(int(K)): round(v, 1) for K, v in P0.items()},
    "static_underlying_for_45pct_now": STATIC,
    "static_underlying_for_45pct_at_expiry": STATIC_END,
    "opt_window_days": OPT_DAYS, "fut_window_days": TOT_DAYS,
    "sigma": {"LH2705": S5, "LH2707": S7}, "iv": IV, "r": R,
    "n_paths": N_PATHS, "rho_sensitivity": RHOS,
    "method": "相关双GBM路径模拟+时变标的门槛F*(τ)(Black-76等价,含Theta)/04-19期权硬截止",
}, "results": {}}

for dk in DRIFTS:
    mus = DRIFTS[dk] if isinstance(DRIFTS[dk], dict) else {c: DRIFTS[dk] for c in ("LH2705", "LH2707")}
    for rho in RHOS:
        res["results"][f"{dk}|rho={rho}"] = simulate(mus["LH2705"], mus["LH2707"], rho)

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)

print("P0 理论权利金:", res["meta"]["P0_model"])
print("权利金×1.45 所需标的(现在 → 到期前):", STATIC, "→", STATIC_END)
print("\n=== 逐情景概率（期权到04-19 / 期货到05-26）===")
for key, v in res["results"].items():
    if "rho=0.90" in key:
        print(f"  {key:28s}: 期货+5%={v['fut_pct']:5.1f}% | 期权C9000+45%={v['opt_9000_pct']:5.1f}% C9300+45%={v['opt_9300_pct']:5.1f}% | "
              f"两腿都达成(C9000)={v['both_9000_pct']:5.1f}% (C9300)={v['both_9300_pct']:5.1f}%")
print("\n输出:", OUT)
