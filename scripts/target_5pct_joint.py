#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
完整持仓「期货涨 5% 全部卖出」达成概率
持仓：LH2705-C-9000 + LH2705-C-9300（美式，到期 2027-04-19）+ LH2707 期货多头
资金期限 5 个月：2026-12-26 → 2027-05-26（151 天）
关键约束：2705 期权 2027-04-19 到期（114 天），早于 5 个月期限
- 单腿触及 +5% 概率（解析解 + MC 验证）
- 双合约联合触及 +5% 概率（相关 GBM，ρ 敏感性 0.80/0.90/0.95）
- 共同窗口=至 4-19（期权存续期，决定「全部卖出」能否连期权一起完成）
输出 data/clean/target_5pct_joint.json
"""
import json
import math
import os
import datetime
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "data", "clean", "target_5pct_joint.json")
START = datetime.date(2026, 12, 26)
EXP_OPT = datetime.date(2027, 4, 19)   # 2705 期权到期
END_5M = datetime.date(2027, 5, 26)    # 5 个月资金期限
WINDOWS = {
    "至04-19(期权到期,114天)": (EXP_OPT - START).days / 365.0,
    "至05-26(5个月,151天)": (END_5M - START).days / 365.0,
}
S0 = {"LH2705": 9465.0, "LH2707": 10775.0}
SIG = {"LH2705": 0.27, "LH2707": 0.25}
UP = 0.05
DRIFTS = {"偏空_磨底": -0.10, "中性_无方向": 0.0, "基准_温和修复": {"LH2705": 0.181, "LH2707": 0.115}}
RHOS = [0.80, 0.90, 0.95]
N_PATHS = 200000
N_DAYS = 151
SUB = 4


def Phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def first_up(F0, B, T, mu, sigma):
    b = math.log(B / F0)
    if b <= 0:
        return 1.0
    nu = mu - 0.5 * sigma * sigma
    s = sigma * math.sqrt(T)
    return min(1.0, max(0.0, Phi((nu * T - b) / s) + math.exp(2 * nu * b / (sigma * sigma)) * Phi((-b - nu * T) / s)))


def joint_touch(T, mu5, mu7, rho, seed=42):
    """相关双 GBM 在 [0,T] 内各自触及 +5% 的联合/边缘概率（Brownian bridge 修正）"""
    rng = np.random.default_rng(seed)
    s5, s7 = SIG["LH2705"], SIG["LH2707"]
    b5, b7 = math.log(1 + UP), math.log(1 + UP)
    nu5, nu7 = mu5 - 0.5 * s5 * s5, mu7 - 0.5 * s7 * s7
    n_steps = N_DAYS * SUB
    dt = T / n_steps
    cov = np.array([[1.0, rho], [rho, 1.0]])
    L = np.linalg.cholesky(cov)
    x5 = np.zeros(N_PATHS)
    x7 = np.zeros(N_PATHS)
    a5 = np.zeros(N_PATHS, dtype=bool)
    a7 = np.zeros(N_PATHS, dtype=bool)
    for _ in range(n_steps):
        z = rng.standard_normal((2, N_PATHS))
        e5 = L[0, 0] * z[0] + L[0, 1] * z[1]
        e7 = L[1, 0] * z[0] + L[1, 1] * z[1]
        p5, p7 = x5.copy(), x7.copy()
        x5 = p5 + nu5 * dt + s5 * math.sqrt(dt) * e5
        x7 = p7 + nu7 * dt + s7 * math.sqrt(dt) * e7
        # Brownian bridge 步内上穿
        u5 = (x5 >= b5) | ((~a5) & (x5 < b5) & (p5 < b5) &
             (rng.random(N_PATHS) < np.exp(-2 * np.maximum(b5 - p5, 0) * np.maximum(b5 - x5, 0) / (s5 * s5 * dt))))
        u7 = (x7 >= b7) | ((~a7) & (x7 < b7) & (p7 < b7) &
             (rng.random(N_PATHS) < np.exp(-2 * np.maximum(b7 - p7, 0) * np.maximum(b7 - x7, 0) / (s7 * s7 * dt))))
        a5 |= u5
        a7 |= u7
    return float((a5 & a7).mean()), float(a5.mean()), float(a7.mean())


res = {"meta": {
    "as_of": "2026-12-26",
    "holdings": ["LH2705-C-9000(美式,到期2027-04-19)", "LH2705-C-9300(美式,到期2027-04-19)", "LH2707期货多头"],
    "S0": S0, "up_pct": UP,
    "barriers": {c: round(v * 1.05) for c, v in S0.items()},
    "sigma": SIG,
    "S0_source": "大商所 2026-12-25 结算价（多源一致）",
    "sigma_source": "近20日结算价收益率年化RV",
    "opt_expiry": "2027-04-19", "fund_horizon": "2027-05-26",
    "n_paths": N_PATHS, "rho_sensitivity": RHOS,
    "method": "单腿解析解GBM反射原理；联合=相关GBM蒙特卡洛+Brownian bridge",
}, "single": {}, "joint": {}}

for wname, T in WINDOWS.items():
    res["single"][wname] = {}
    for dk in DRIFTS:
        mus = DRIFTS[dk] if isinstance(DRIFTS[dk], dict) else {c: DRIFTS[dk] for c in S0}
        res["single"][wname][dk] = {
            c: round(first_up(S0[c], S0[c] * (1 + UP), T, mus[c], SIG[c]) * 100, 1) for c in S0
        }

res["joint"]["至04-19(期权到期,114天)"] = []
T = WINDOWS["至04-19(期权到期,114天)"]
for dk in DRIFTS:
    mus = DRIFTS[dk] if isinstance(DRIFTS[dk], dict) else {c: DRIFTS[dk] for c in S0}
    for rho in RHOS:
        pj, p5, p7 = joint_touch(T, mus["LH2705"], mus["LH2707"], rho)
        res["joint"]["至04-19(期权到期,114天)"].append({
            "drift": dk, "rho": rho,
            "both_pct": round(pj * 100, 1),
            "lh2705_pct": round(p5 * 100, 1),
            "lh2707_pct": round(p7 * 100, 1),
        })

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)

print("上壁 +5%:", res["meta"]["barriers"])
for wname, d in res["single"].items():
    print(f"\n=== 单腿触及+5% [{wname}] ===")
    for dk, v in d.items():
        print(f"  {dk:12s}: LH2705={v['LH2705']:5.1f}%  LH2707={v['LH2707']:5.1f}%")
print("\n=== 联合「两腿都触及+5%」[至04-19 期权到期] ===")
for r in res["joint"]["至04-19(期权到期,114天)"]:
    print(f"  {r['drift']:12s} ρ={r['rho']:.2f}: 都达成={r['both_pct']:5.1f}% (2705={r['lh2705_pct']:.1f}% 2707={r['lh2707_pct']:.1f}%)")
print("\n输出:", OUT)
