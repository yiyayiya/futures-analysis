#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LH2705 / LH2707 卖出时机与 +5% / -3% 双 barrier 首次触及概率
- 基准价 S0：2026-12-25（上周五）大商所结算价
- 窗口：5 个月（2026-12-26 ~ 2027-05-26）
- 上 barrier：S0 * 1.05（用户目标：比上周五结算价上涨 5%）
- 下 barrier：S0 * 0.97（用户风险约束：最多承受下跌 3%）
- 方法：单 barrier 解析解（GBM 反射原理）+ 双 barrier 蒙特卡洛（Brownian bridge 步内穿越修正 + 子步）
输出 data/clean/sell_timing.json
"""
import json
import math
import os
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "data", "clean", "sell_timing.json")

# ---- 行情输入（来源：大商所日结算价，2026-12-25，生意社/新浪/东财/neodata 多源一致）----
S0 = {"LH2705": 9465.0, "LH2707": 10775.0}
UP = 0.05
DOWN = -0.03
START = "2026-12-26"
END = "2027-05-26"
T = (np.datetime64(END) - np.datetime64(START)) / np.timedelta64(1, "D") / 365.0  # 0.4164 年
N_DAYS = 105          # 约 105 交易日（5 个月）
SUBSTEPS = 4          # 每日 4 子步，降低同一步双穿歧义
N_PATHS = 200000

# 现货锚（沿用工作区 inputs.json multi_contract，基本面温和修复假设）
SPOT_ANCHOR = {"LH2705": 10200.0, "LH2707": 11300.0}

# 年化波动率基准取近20日结算价 RV（LH2705≈27%、LH2707≈25%）
VOL_BASE = {"LH2705": 0.27, "LH2707": 0.25}
VOL_SCEN = {"低波": 0.22, "基准波": None, "高波": 0.35}
DRIFT_SCEN = {"偏空_磨底": -0.10, "中性_无方向": 0.0, "基准_温和修复": None}


def Phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def first_passage_up(S0, B, T, mu, sigma):
    """P(max S_t >= B), GBM 反射原理解析解"""
    b = math.log(B / S0)
    if b <= 0:
        return 1.0
    nu = mu - 0.5 * sigma * sigma
    s = sigma * math.sqrt(T)
    return min(1.0, max(0.0,
        Phi((nu * T - b) / s) + math.exp(2.0 * nu * b / (sigma * sigma)) * Phi((-b - nu * T) / s)))


def first_passage_down(S0, B, T, mu, sigma):
    """P(min S_t <= B), B < S0"""
    b = math.log(B / S0)
    if b >= 0:
        return 1.0
    nu = mu - 0.5 * sigma * sigma
    s = sigma * math.sqrt(T)
    return min(1.0, max(0.0,
        Phi((b - nu * T) / s) + math.exp(2.0 * nu * b / (sigma * sigma)) * Phi((b + nu * T) / s)))


def mc_double_barrier(s0, up_b, down_b, T, mu, sigma, n_paths, n_days, substeps, seed=42):
    """双 barrier 竞速蒙特卡洛：返回 (先到上, 先到下, 都没到) 的比例"""
    rng = np.random.default_rng(seed)
    a = math.log(up_b / s0)
    b = math.log(down_b / s0)
    nu = mu - 0.5 * sigma * sigma
    n_steps = n_days * substeps
    dt = T / n_steps
    sd = sigma * math.sqrt(dt)

    x = np.zeros(n_paths)
    active = np.ones(n_paths, dtype=bool)
    hit_up = np.zeros(n_paths, dtype=bool)
    hit_down = np.zeros(n_paths, dtype=bool)

    for _ in range(n_steps):
        idx = np.flatnonzero(active)
        if idx.size == 0:
            break
        prev = x[idx]
        cur = prev + nu * dt + sd * rng.standard_normal(idx.size)

        # 端点直接穿越
        up_direct = cur >= a
        down_direct = cur <= b
        # 步内 Brownian bridge 穿越概率（未直接穿越时）
        up_bridge = (~up_direct) & (cur < a) & (prev < a)
        down_bridge = (~down_direct) & (cur > b) & (prev > b)
        p_up = np.zeros(idx.size)
        p_down = np.zeros(idx.size)
        if up_bridge.any():
            p_up[up_bridge] = np.exp(-2.0 * (a - prev[up_bridge]) * (a - cur[up_bridge]) / (sigma * sigma * dt))
        if down_bridge.any():
            p_down[down_bridge] = np.exp(-2.0 * (prev[down_bridge] - b) * (cur[down_bridge] - b) / (sigma * sigma * dt))

        u_touch = up_direct | (rng.random(idx.size) < p_up)
        d_touch = down_direct | (rng.random(idx.size) < p_down)
        # 同一步同时触及时，按端点更近者判定（子步下概率极低）
        both = u_touch & d_touch
        if both.any():
            dis_u = np.abs(cur[both] - a)
            dis_d = np.abs(cur[both] - b)
            u_touch[both] = dis_u <= dis_d
            d_touch[both] = ~(dis_u <= dis_d)

        gi = idx[u_touch]
        hit_up[gi] = True
        active[gi] = False
        gi = idx[d_touch & active[idx]]
        hit_down[gi] = True
        active[gi] = False
        x[idx] = cur

    return hit_up.mean(), hit_down.mean(), active.mean()


def drift_for(code, scen):
    if scen == "基准_温和修复":
        return math.log(SPOT_ANCHOR[code] / S0[code]) / T
    return DRIFT_SCEN[scen]


def vol_for(code, scen):
    return VOL_BASE[code] if scen == "基准波" else VOL_SCEN[scen]


results = {
    "meta": {
        "as_of": "2026-12-26",
        "S0_source": "大商所 2026-12-25 日结算价（生意社/新浪财经/东方财富/neodata 多源一致）",
        "S0": S0,
        "up_pct": UP, "down_pct": DOWN,
        "start": START, "end": END, "T_years": round(T, 4),
        "n_paths": N_PATHS, "n_days": N_DAYS, "substeps": SUBSTEPS,
        "drift_base": {c: round(drift_for(c, "基准_温和修复"), 4) for c in S0},
        "vol_base": VOL_BASE,
        "method": "单 barrier 解析解=GBM 反射原理；双 barrier=MC(Brownian bridge + 每日4子步)",
    },
    "matrix": {},
    "horizon": {},
}

for code, s0 in S0.items():
    up_b = s0 * (1 + UP)
    down_b = s0 * (1 + DOWN)
    results["matrix"][code] = {"up_barrier": round(up_b), "down_barrier": round(down_b), "scenarios": []}
    for dk in DRIFT_SCEN:
        mu = drift_for(code, dk)
        for vk in VOL_SCEN:
            sigma = vol_for(code, vk)
            ana_up = first_passage_up(s0, up_b, T, mu, sigma)
            ana_down = first_passage_down(s0, down_b, T, mu, sigma)
            p_up, p_down, p_none = mc_double_barrier(s0, up_b, down_b, T, mu, sigma, N_PATHS, N_DAYS, SUBSTEPS)
            results["matrix"][code]["scenarios"].append({
                "drift": dk, "mu": round(mu, 4), "vol": vk, "sigma": sigma,
                "touch_up_analytic_pct": round(ana_up * 100, 1),
                "touch_down_analytic_pct": round(ana_down * 100, 1),
                "first_up_pct": round(p_up * 100, 1),
                "first_down_pct": round(p_down * 100, 1),
                "neither_pct": round(p_none * 100, 1),
            })

# 主情景下，不同持有时长(1~5个月)的演化，用于判断卖出节奏
for code, s0 in S0.items():
    up_b = s0 * (1 + UP)
    down_b = s0 * (1 + DOWN)
    mu = drift_for(code, "基准_温和修复")
    sigma = vol_for(code, "基准波")
    rows = []
    for m in range(1, 6):
        Tm = m / 12.0
        days = m * 21
        p_up, p_down, p_none = mc_double_barrier(s0, up_b, down_b, Tm, mu, sigma, N_PATHS, days, SUBSTEPS, seed=100 + m)
        rows.append({
            "months": m,
            "touch_up_analytic_pct": round(first_passage_up(s0, up_b, Tm, mu, sigma) * 100, 1),
            "touch_down_analytic_pct": round(first_passage_down(s0, down_b, Tm, mu, sigma) * 100, 1),
            "first_up_pct": round(p_up * 100, 1),
            "first_down_pct": round(p_down * 100, 1),
            "neither_pct": round(p_none * 100, 1),
        })
    results["horizon"][code] = {"mu": round(mu, 4), "sigma": sigma, "rows": rows}

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print("T_years =", round(T, 4), " 基准漂移 =", results["meta"]["drift_base"])
for code in S0:
    print(f"\n=== {code}  S0={S0[code]}  上壁={S0[code]*1.05:.0f}(+5%)  下壁={S0[code]*0.97:.0f}(-3%) ===")
    for r in results["matrix"][code]["scenarios"]:
        print(f"  {r['drift']:12s} μ={r['mu']:+.3f} | {r['vol']:4s} σ={r['sigma']:.2f} | "
              f"触及+5%={r['touch_up_analytic_pct']:5.1f}% 触及-3%={r['touch_down_analytic_pct']:5.1f}% | "
              f"先到+5%={r['first_up_pct']:5.1f}% 先到-3%={r['first_down_pct']:5.1f}% 均未={r['neither_pct']:4.1f}%")
    print("  --- 持有时长演化（基准情景）---")
    for r in results["horizon"][code]["rows"]:
        print(f"  {r['months']}月: 触及+5%={r['touch_up_analytic_pct']:5.1f}% 触及-3%={r['touch_down_analytic_pct']:5.1f}% | "
              f"先到+5%={r['first_up_pct']:5.1f}% 先到-3%={r['first_down_pct']:5.1f}%")
print("\n输出:", OUT)
