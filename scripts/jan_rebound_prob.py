#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
1 月节前反弹窗口：LH2705 高于上周五结算价(9465)的概率（三种口径）
- 窗口：2026-12-26 → 2027-01-31（1月内，36天）与 → 2027-02-04（春节前最后交易日，40天）
- 2027 春节=2月6日，除夕=2月5日（万年历核实）
- 口径A：窗口内「曾高于 9465」= 首次触及上壁=S0，数学上≈100%（无决策意义，仅作点破）
- 口径B：窗口末「收在 9465 以上」= 终值概率 P(S_T>S0)，对漂移敏感
- 口径C：窗口内「触及 +2%/+3%/+5%」= 首次触及解析解
- 漂移按 1 月供应高峰基本面设定：偏空 -0.10 / 中性 0 / 节前备货脉冲 +0.15
- 波动率 σ=0.27（LH2705 近20日RV），敏感性 0.22/0.35
输出 data/clean/jan_rebound.json
"""
import json
import math
import os
import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "data", "clean", "jan_rebound.json")
F0 = 9465.0
R = 0.02
IV = 0.246
SIG_BASE = 0.27
DRIFTS = {"偏空_供应高峰主导": -0.10, "中性_无方向": 0.0, "节前备货脉冲": 0.15}
WINDOWS = {
    "1月内(至01-31)": (datetime.date(2026, 12, 26), datetime.date(2027, 1, 31)),
    "春节前(至02-04)": (datetime.date(2026, 12, 26), datetime.date(2027, 2, 4)),
}
TOUCH_PCTS = [0.02, 0.03, 0.05]


def Phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def first_up(F0, B, T, mu, sigma):
    b = math.log(B / F0)
    if b <= 0:
        return 1.0
    nu = mu - 0.5 * sigma * sigma
    s = sigma * math.sqrt(T)
    return min(1.0, max(0.0, Phi((nu * T - b) / s) + math.exp(2 * nu * b / (sigma * sigma)) * Phi((-b - nu * T) / s)))


def terminal_above(F0, T, mu, sigma):
    """P(S_T > F0) 终值概率"""
    nu = mu - 0.5 * sigma * sigma
    return Phi(nu * T / (sigma * math.sqrt(T)))


def black76(F, K, T, r, sigma):
    if T <= 0:
        return max(F - K, 0.0)
    s = sigma * math.sqrt(T)
    d1 = (math.log(F / K) + 0.5 * sigma * sigma * T) / s
    d2 = d1 - s
    return math.exp(-r * T) * (F * Phi(d1) - K * Phi(d2))


res = {"meta": {
    "as_of": "2026-12-26", "F0": F0,
    "F0_source": "大商所 2026-12-25 LH2705 结算价（生意社/新浪/东财/neodata 一致）",
    "spring_festival": "2027-02-06（除夕 02-05）",
    "sigma_base": SIG_BASE, "sigma_source": "LH2705 近20日结算价收益率年化RV",
    "iv_for_option": IV, "iv_source": "LH2705-C-9600 12-25 IV（neodata）",
    "note": "口径A为起点自触及数学恒等式≈100%无决策意义；口径B/C为决策相关",
}, "windows": {}}

for wname, (d0, d1) in WINDOWS.items():
    T = (d1 - d0).days / 365.0
    res["windows"][wname] = {"days": (d1 - d0).days, "T_years": round(T, 4), "rows": []}
    for dk, mu in DRIFTS.items():
        for sk, sigma in [("低波", 0.22), ("基准波", SIG_BASE), ("高波", 0.35)]:
            row = {
                "drift": dk, "mu": mu, "vol": sk, "sigma": sigma,
                "A_ever_above_pct": round(first_up(F0, F0 * 1.0000001, T, mu, sigma) * 100, 1),
                "B_terminal_above_pct": round(terminal_above(F0, T, mu, sigma) * 100, 1),
                "C_touch_pct": {f"+{int(p*100)}%": round(first_up(F0, F0 * (1 + p), T, mu, sigma) * 100, 1) for p in TOUCH_PCTS},
            }
            res["windows"][wname]["rows"].append(row)

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)

for wname, w in res["windows"].items():
    print(f"\n=== {wname}  {w['days']}天  T={w['T_years']}年 ===")
    for r in w["rows"]:
        if r["vol"] == "基准波":
            print(f"  {r['drift']:12s} μ={r['mu']:+.2f} σ={r['sigma']:.2f} | "
                  f"A曾高于={r['A_ever_above_pct']:.0f}% | "
                  f"B收在上方={r['B_terminal_above_pct']:.1f}% | "
                  f"C触及 +2%={r['C_touch_pct']['+2%']:.1f}% +3%={r['C_touch_pct']['+3%']:.1f}% +5%={r['C_touch_pct']['+5%']:.1f}%")
print("\n输出:", OUT)
