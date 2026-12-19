#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全市场商品期货 ±10% 触及概率横截面排序
- 窗口: 2026-12-19 -> 2027-01-15 (T≈0.074 年, 19 个交易日)
- 模型: GBM, mu=0 中性漂移; 波动率用 60 日已实现波动率(年化)
- 输出: 每个品种的 P(+10%) / P(-10%) / P(任一方向±10%)
- 方法: 解析解(单/双 barrier) + 蒙特卡洛(布朗桥步内穿越修正) 交叉验证
所有输入来自 data/clean/market_snapshot.json, 输出 data/clean/cross_results.json
"""
import json
import math
import os
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN = os.path.join(BASE, "data", "clean", "market_snapshot.json")
OUT = os.path.join(BASE, "data", "clean", "cross_results.json")

with open(IN, encoding="utf-8") as f:
    cfg = json.load(f)

contracts = cfg["contracts"]
meta = cfg["meta"]
T = float(meta["window"]["T_years"])
n_steps = int(meta["window"]["trading_days"])
N_PATHS = 200000
MU = 0.0
UP = math.log(1.10)     # +10% 的对数障碍
DN = math.log(0.90)     # -10% 的对数障碍 (负)


def Phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def analytic_up(S0, B, T, mu, sigma):
    """P(max_{<=T} S >= B), B>S0, ln GBP 首次触及解析解"""
    a = math.log(B / S0)
    if a <= 0:
        return 1.0
    nu = mu - 0.5 * sigma ** 2
    s = sigma * math.sqrt(T)
    p = Phi((nu * T - a) / s) + math.exp(2 * nu * a / sigma ** 2) * Phi((-a - nu * T) / s)
    return min(1.0, max(0.0, p))


def analytic_dn(S0, B, T, mu, sigma):
    """P(min_{<=T} S <= B), B<S0. 令 Y=ln(S/S0) 漂移 nu; 对 -Y 用 up 公式, 障碍 c=-ln(B/S0)"""
    a = math.log(B / S0)
    if a >= 0:
        return 1.0
    c = -a
    nu = mu - 0.5 * sigma ** 2
    s = sigma * math.sqrt(T)
    # -Y 的漂移为 -nu
    p = Phi((-nu * T - c) / s) + math.exp(-2 * nu * c / sigma ** 2) * Phi((-c + nu * T) / s)
    return min(1.0, max(0.0, p))


def mc_both(S0, sigma, T, mu, n_paths, n_steps, seed=42):
    """MC 同时跟踪上/下障碍, 布朗桥修正步内穿越. 返回 (P_up, P_dn, P_either)"""
    rng = np.random.default_rng(seed)
    dt = T / n_steps
    nu = mu - 0.5 * sigma ** 2
    sd = sigma * math.sqrt(dt)
    x = np.zeros(n_paths)
    hit_up = np.zeros(n_paths, dtype=bool)
    hit_dn = np.zeros(n_paths, dtype=bool)
    for _ in range(n_steps):
        prev = x
        x = prev + nu * dt + sd * rng.standard_normal(n_paths)
        hit_up |= (x >= UP)
        hit_dn |= (x <= DN)
        # 布朗桥: 仅在尚未触及且两端都在障碍同侧时, 补步内穿越概率
        alive_up = (~hit_up) & (prev < UP) & (x < UP)
        if alive_up.any():
            b = UP - prev[alive_up]
            c = UP - x[alive_up]
            p = np.exp(-2.0 * b * c / (sigma ** 2 * dt))
            hit_up[alive_up] |= (rng.random(p.shape[0]) < p)
        alive_dn = (~hit_dn) & (prev > DN) & (x > DN)
        if alive_dn.any():
            b = prev[alive_dn] - DN
            c = x[alive_dn] - DN
            p = np.exp(-2.0 * b * c / (sigma ** 2 * dt))
            hit_dn[alive_dn] |= (rng.random(p.shape[0]) < p)
    either = hit_up | hit_dn
    return hit_up.mean(), hit_dn.mean(), either.mean()


rows = []
for c in contracts:
    S0 = float(c["S0"])
    sigma = float(c["sigma"])
    name = c["name"]

    a_up = analytic_up(S0, S0 * 1.10, T, MU, sigma)
    a_dn = analytic_dn(S0, S0 * 0.90, T, MU, sigma)
    m_up, m_dn, m_either = mc_both(S0, sigma, T, MU, N_PATHS, n_steps, seed=42)

    rows.append({
        "name": name,
        "symbol": c["symbol"],
        "contract": c["contract"],
        "S0": S0,
        "sigma": sigma,
        "up_10_yuan": round(S0 * 1.10, 2),
        "dn_10_yuan": round(S0 * 0.90, 2),
        "analytic_up_pct": round(a_up * 100, 1),
        "analytic_dn_pct": round(a_dn * 100, 1),
        "mc_up_pct": round(m_up * 100, 1),
        "mc_dn_pct": round(m_dn * 100, 1),
        "mc_either_pct": round(m_either * 100, 1),
        "diff_up_pp": round((m_up - a_up) * 100, 2),
        "diff_dn_pp": round((m_dn - a_dn) * 100, 2),
    })

# ---------- 波动率敏感性: TOP3 在 sigma 缩放情景下的 P(任一±10%) ----------
def analytic_either_approx(sigma, T, mu=0.0):
    """双barrier任一触及: 用 MC 求(单barrier解析解无法直接给并集), 小样本即可"""
    _, _, e = mc_both(1.0, sigma, T, mu, 50000, n_steps, seed=7)
    return e * 100


sens = {}
for r in sorted(rows, key=lambda x: x["mc_either_pct"], reverse=True)[:3]:
    base_sigma = r["sigma"]
    sens[r["symbol"]] = {
        "name": r["name"],
        "sigma_scenarios": {
            f"×{m}": round(analytic_either_approx(base_sigma * m, T), 1)
            for m in [0.7, 0.85, 1.0, 1.15]
        },
    }

by_either = sorted(rows, key=lambda r: r["mc_either_pct"], reverse=True)
by_up = sorted(rows, key=lambda r: r["mc_up_pct"], reverse=True)
by_dn = sorted(rows, key=lambda r: r["mc_dn_pct"], reverse=True)

results = {
    "meta": {
        "as_of": cfg["meta"]["as_of"],
        "quote_date": cfg["meta"]["quote_date"],
        "window": meta["window"],
        "mu": MU,
        "n_paths": N_PATHS,
        "n_steps": n_steps,
        "method": "解析解=GBM首次触及(上下单barrier); MC=布朗桥步内穿越修正, 同时跟踪双barrier; 任一方向=up∪down",
        "price_source": meta["price_source"],
        "vol_source": meta["vol_source"],
    },
    "ranking_by_either": by_either,
    "ranking_by_up": [{"name": r["name"], "symbol": r["symbol"], "mc_up_pct": r["mc_up_pct"]} for r in by_up[:10]],
    "ranking_by_dn": [{"name": r["name"], "symbol": r["symbol"], "mc_dn_pct": r["mc_dn_pct"]} for r in by_dn[:10]],
    "top3": by_either[:3],
    "sensitivity": sens,
    "validation": {
        "max_abs_diff_up_pp": round(max(abs(r["diff_up_pp"]) for r in rows), 2),
        "max_abs_diff_dn_pp": round(max(abs(r["diff_dn_pp"]) for r in rows), 2),
    },
}

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print("=== 按 P(任一方向±10%%) 排序 (mu=0, T=%.4f年, %d交易日) ===" % (T, n_steps))
print(f"{'排名':<4}{'品种':<10}{'代码':<6}{'60日RV':>8}{'+10%':>8}{'-10%':>8}{'任一±10%':>10}{'解析+':>8}{'解析-':>8}")
for i, r in enumerate(by_either[:20], 1):
    print(f"{i:<4}{r['name']:<10}{r['symbol']:<6}{r['sigma']*100:>7.1f}%{r['mc_up_pct']:>7.1f}%{r['mc_dn_pct']:>7.1f}%{r['mc_either_pct']:>9.1f}%{r['analytic_up_pct']:>7.1f}%{r['analytic_dn_pct']:>7.1f}%")
print("\n=== TOP 3 (任一方向±10%) ===")
for i, r in enumerate(by_either[:3], 1):
    print(f"{i}. {r['name']}({r['symbol']}) {r['contract']} S0={r['S0']} 60日RV={r['sigma']*100:.1f}% "
          f"P(+10%)={r['mc_up_pct']}% P(-10%)={r['mc_dn_pct']}% P(任一)={r['mc_either_pct']}%")
print("\n=== 单向概率榜 TOP5 ===")
print("上涨: " + " | ".join(f"{r['name']} {r['mc_up_pct']}%" for r in by_up[:5]))
print("下跌: " + " | ".join(f"{r['name']} {r['mc_dn_pct']}%" for r in by_dn[:5]))
print("\n=== 解析 vs MC 验证 (最大绝对误差) ===")
print(f"P(up): {results['validation']['max_abs_diff_up_pp']}pp | P(dn): {results['validation']['max_abs_diff_dn_pp']}pp")
print(f"\n结果已写入: {OUT}")
