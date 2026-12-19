#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
方向性 ±10% 触及概率: 上涨TOP3 / 下跌TOP3
- 方向来自近1月动量外推(可追溯), nu = ln(1+r)/T 缩尾至 ±1.0 年化
- 同时给出 半动量(nu×0.5) 与 零动量(nu=0) 两档对照, 检验方向结论稳健性
- 解析解=GBM首次触及上下barrier; MC=布朗桥修正双验证
"""
import json
import math
import os
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name):
    with open(os.path.join(BASE, "data", "clean", name), encoding="utf-8") as f:
        return json.load(f)


snap = load("market_snapshot.json")
mom = load("momentum.json")
T = float(snap["meta"]["window"]["T_years"])
n_steps = int(snap["meta"]["window"]["trading_days"])
N = 200000
UP = math.log(1.10)
DN = math.log(0.90)
MOM_T = 30 / 365.0  # 近1月动量的时间跨度


def Phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def analytic(sigma, nu, up=True):
    """给定对数漂移 nu 与 sigma, 首次触及 +10%/-10% 概率"""
    s = sigma * math.sqrt(T)
    if up:
        a = UP
        return min(1.0, max(0.0, Phi((nu * T - a) / s) + math.exp(2 * nu * a / sigma**2) * Phi((-a - nu * T) / s)))
    else:
        c = -DN
        return min(1.0, max(0.0, Phi((-nu * T - c) / s) + math.exp(-2 * nu * c / sigma**2) * Phi((-c + nu * T) / s)))


def mc_one(sigma, nu, up, seed=42):
    rng = np.random.default_rng(seed)
    dt = T / n_steps
    sd = sigma * math.sqrt(dt)
    x = np.zeros(N)
    hit = np.zeros(N, dtype=bool)
    bar = UP if up else DN
    for _ in range(n_steps):
        prev = x
        x = prev + nu * dt + sd * rng.standard_normal(N)
        if up:
            hit |= (x >= bar)
            alive = (~hit) & (prev < bar) & (x < bar)
            if alive.any():
                b = bar - prev[alive]; c = bar - x[alive]
                p = np.exp(-2.0 * b * c / (sigma**2 * dt))
                hit[alive] |= (rng.random(p.shape[0]) < p)
        else:
            hit |= (x <= bar)
            alive = (~hit) & (prev > bar) & (x > bar)
            if alive.any():
                b = prev[alive] - bar; c = x[alive] - bar
                p = np.exp(-2.0 * b * c / (sigma**2 * dt))
                hit[alive] |= (rng.random(p.shape[0]) < p)
    return hit.mean()


# 构造每个品种的 nu 三档
mmap = mom["momentum"]
rows = []
for c in snap["contracts"]:
    sym = c["symbol"]
    sigma = float(c["sigma"])
    m = mmap.get(sym)
    if m:
        r = m["r_1m_pct"] / 100.0
        nu_full = math.log(1.0 + r) / MOM_T
        nu_full = max(-1.0, min(1.0, nu_full))
        r_1m = m["r_1m_pct"]
        rollover = m["rollover"]
    else:
        r_1m = None
        nu_full = 0.0
        rollover = "无同源动量数据, nu=0"

    row = {
        "name": c["name"], "symbol": sym, "contract": c["contract"],
        "S0": c["S0"], "sigma": sigma,
        "r_1m_pct": r_1m, "rollover": rollover,
    }
    for label, nu in [("full", nu_full), ("half", nu_full * 0.5), ("zero", 0.0)]:
        au = analytic(sigma, nu, True)
        ad = analytic(sigma, nu, False)
        row[f"nu_{label}"] = round(nu, 4)
        row[f"pup_{label}"] = round(au * 100, 1)
        row[f"pdn_{label}"] = round(ad * 100, 1)
    rows.append(row)

# MC 验证 TOP 候选(full 档)
for r in sorted(rows, key=lambda x: x["pup_full"], reverse=True)[:3]:
    r["mc_pup_full"] = round(mc_one(r["sigma"], r["nu_full"], True) * 100, 1)
for r in sorted(rows, key=lambda x: x["pdn_full"], reverse=True)[:3]:
    r["mc_pdn_full"] = round(mc_one(r["sigma"], r["nu_full"], False) * 100, 1)

by_up_full = sorted(rows, key=lambda x: x["pup_full"], reverse=True)
by_dn_full = sorted(rows, key=lambda x: x["pdn_full"], reverse=True)
by_up_half = sorted(rows, key=lambda x: x["pup_half"], reverse=True)
by_dn_half = sorted(rows, key=lambda x: x["pdn_half"], reverse=True)

results = {
    "meta": {
        "as_of": snap["meta"]["as_of"],
        "window": snap["meta"]["window"],
        "T_years": T,
        "mu_note": "nu=对数漂移=ln(1+r_1m)/T_1m, 缩尾±1.0; full=全动量, half=半动量, zero=零动量(对照)",
        "source_momentum": mom["meta"]["source"],
        "caveat": mom["meta"]["caveat"],
        "n_paths": N,
        "method": "GBM首次触及解析解(上下barrier) + 布朗桥MC验证",
    },
    "ranking_up_full": by_up_full,
    "ranking_dn_full": by_dn_full,
    "top3_up_full": by_up_full[:3],
    "top3_dn_full": by_dn_full[:3],
    "top3_up_half": by_up_half[:3],
    "top3_dn_half": by_dn_half[:3],
    "all": rows,
}

OUT = os.path.join(BASE, "data", "clean", "directional_results.json")
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print("=== 上涨 +10% 概率 TOP10 (全动量) ===")
for i, r in enumerate(by_up_full[:10], 1):
    print(f"{i}. {r['name']}({r['symbol']}) P(up)={r['pup_full']}% nu={r['nu_full']:+.2f} "
          f"r1m={r['r_1m_pct']}% | 半动量 {r['pup_half']}% | 零动量 {r['pup_zero']}%")
print("\n=== 下跌 -10% 概率 TOP10 (全动量) ===")
for i, r in enumerate(by_dn_full[:10], 1):
    print(f"{i}. {r['name']}({r['symbol']}) P(dn)={r['pdn_full']}% nu={r['nu_full']:+.2f} "
          f"r1m={r['r_1m_pct']}% | 半动量 {r['pdn_half']}% | 零动量 {r['pdn_zero']}%")
print("\n=== 稳健性: 半动量 TOP3 ===")
print("上涨: " + " | ".join(f"{r['name']} {r['pup_half']}%" for r in by_up_half[:3]))
print("下跌: " + " | ".join(f"{r['name']} {r['pdn_half']}%" for r in by_dn_half[:3]))
print("\n=== MC 验证 ===")
for r in rows:
    if "mc_pup_full" in r:
        print(f"{r['name']} P(up) 解析{r['pup_full']}% vs MC{r['mc_pup_full']}%")
    if "mc_pdn_full" in r:
        print(f"{r['name']} P(dn) 解析{r['pdn_full']}% vs MC{r['mc_pdn_full']}%")
print(f"\n结果已写入: {OUT}")
