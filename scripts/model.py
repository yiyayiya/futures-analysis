#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LH2705 现货价格推算 + 触及概率模型
- 现货：供需弹性法（供给冲击来自能繁/仔猪传导，需求冲击来自4-5月季节性）
- 期货：几何布朗运动首次触及概率（解析解）+ 蒙特卡洛（Brownian bridge 修正）交叉验证
所有输入来自 data/clean/inputs.json，输出 data/clean/results.json
"""
import json
import math
import os
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN = os.path.join(BASE, "data", "clean", "inputs.json")
OUT = os.path.join(BASE, "data", "clean", "results.json")

with open(IN, encoding="utf-8") as f:
    cfg = json.load(f)

m = cfg["model"]
S0 = float(m["S0"])
T = float(m["T_years"])
barriers = [float(x) for x in m["barriers"]]
drifts = {k: float(v) for k, v in m["drift_scenarios"].items()}
vols = {k: float(v) for k, v in m["vol_scenarios"].items()}
n_steps = int(m["trading_days"])
n_paths = int(m["mc_paths"])


def Phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def first_passage_up(S0, B, T, mu, sigma):
    """GBM 向上首次触及概率：P(max_{0<=t<=T} S_t >= B)
    X_t = ln(S_t/S0), nu = mu - sigma^2/2, b = ln(B/S0)
    P = Phi((nuT-b)/(sigma sqrtT)) + exp(2*nu*b/sigma^2)*Phi((-b-nuT)/(sigma sqrtT))
    """
    b = math.log(B / S0)
    if b <= 0:
        return 1.0
    nu = mu - 0.5 * sigma * sigma
    s = sigma * math.sqrt(T)
    t1 = Phi((nu * T - b) / s)
    t2 = math.exp(2.0 * nu * b / (sigma * sigma)) * Phi((-b - nu * T) / s)
    return min(1.0, max(0.0, t1 + t2))


def mc_hit(S0, Bs, T, mu, sigma, n_paths, n_steps, seed=42):
    """蒙特卡洛触及概率，含 Brownian bridge 步内穿越修正"""
    rng = np.random.default_rng(seed)
    dt = T / n_steps
    nu = mu - 0.5 * sigma * sigma
    bl = np.log(np.asarray(Bs, dtype=float) / S0)
    nb = len(bl)
    hit = np.zeros((n_paths, nb), dtype=bool)
    x = np.zeros(n_paths)
    for _ in range(n_steps):
        prev = x.copy()
        x = prev + nu * dt + sigma * math.sqrt(dt) * rng.standard_normal(n_paths)
        hit |= (x[:, None] >= bl[None, :])
        below = (~hit) & (x[:, None] < bl[None, :])
        if below.any():
            bmat = bl[None, :] - prev[:, None]
            cmat = bl[None, :] - x[:, None]
            p = np.exp(-2.0 * bmat * cmat / (sigma * sigma * dt))
            p = np.where(below, p, 0.0)
            hit |= (rng.random((n_paths, nb)) < p)
    return hit.mean(axis=0)


# ---------- 1. 现货价格推算（供需弹性法） ----------
spot = cfg["seasonality_apr_may"]
base_spot = (spot["spot_2026_04_yuan_per_kg"] + spot["spot_2026_05_yuan_per_kg"]) / 2.0

# 供给冲击：有效猪肉供给同比（已含 MSY 提升、出栏均重高位对冲）
#   依据：能繁26年6月末同比-6.5%/7月三方-3.5~-6.6%（10个月传导→27年4-5月）
#         仔猪26年10-11月同比约-2.4%（6个月传导→27年4-5月）
#         但涌益6-11月累计同比+7.19%、出栏均重129kg高位 → 绝对量仍高，故有效供给降幅温和
supply_shock = {"悲观": -0.01, "基准": -0.03, "乐观": -0.06}
# 需求冲击：4-5月淡季，环比Q1增5-10%但同比受消费疲弱/替代压制
demand_shock = {"悲观": 0.00, "基准": 0.01, "乐观": 0.02}
EPS_S, EPS_D = 0.10, -0.35  # 短期供给/需求价格弹性

spot_scen = {}
for k in ["悲观", "基准", "乐观"]:
    dP = (demand_shock[k] - supply_shock[k]) / (EPS_S - EPS_D)
    price = base_spot * (1.0 + dP)
    fut = price * 1000.0
    mu_imp = math.log(fut / S0) / T
    spot_scen[k] = {
        "supply_shock": supply_shock[k],
        "demand_shock": demand_shock[k],
        "price_change_pct": round(dP * 100, 2),
        "spot_yuan_per_kg": round(price, 2),
        "futures_anchor_yuan_per_ton": round(fut),
        "implied_annual_drift": round(mu_imp, 4),
    }

# ---------- 2. 触及概率矩阵（解析解） ----------
prob_matrix = {}
for dk, mu in drifts.items():
    prob_matrix[dk] = {}
    for vk, sigma in vols.items():
        prob_matrix[dk][vk] = {
            str(B): round(first_passage_up(S0, B, T, mu, sigma) * 100, 1) for B in barriers
        }

# ---------- 3. 主情景 + 中性情景蒙特卡洛验证 ----------
primary_mu = float(m["primary"]["mu"])
primary_sigma = float(m["primary"]["sigma"])
mc_primary = mc_hit(S0, barriers, T, primary_mu, primary_sigma, n_paths, n_steps, seed=42)
mc_neutral = mc_hit(S0, barriers, T, 0.0, primary_sigma, n_paths, n_steps, seed=7)

ana_primary = [first_passage_up(S0, B, T, primary_mu, primary_sigma) for B in barriers]
ana_neutral = [first_passage_up(S0, B, T, 0.0, primary_sigma) for B in barriers]

check = [
    {"scenario": "基准", "B": B,
     "analytic_pct": round(a * 100, 2),
     "mc_pct": round(float(mc) * 100, 2),
     "diff_pctpt": round((float(mc) - a) * 100, 2)}
    for B, a, mc in zip(barriers, ana_primary, mc_primary)
]
check += [
    {"scenario": "中性", "B": B,
     "analytic_pct": round(a * 100, 2),
     "mc_pct": round(float(mc) * 100, 2),
     "diff_pctpt": round((float(mc) - a) * 100, 2)}
    for B, a, mc in zip(barriers, ana_neutral, mc_neutral)
]

results = {
    "meta": {
        "as_of": cfg["meta"]["as_of"],
        "S0": S0,
        "T_years": T,
        "window": m["start_date"] + " 至 " + m["end_date"] + "（交割月前）",
        "n_paths": n_paths,
        "n_steps": n_steps,
        "method": "解析解=GBM首次触及概率；MC=Brownian bridge修正，日频离散",
    },
    "spot_base_2026_apr_may": round(base_spot, 3),
    "spot_scenarios": spot_scen,
    "prob_matrix": prob_matrix,
    "primary": {
        "label": m["primary"]["label"],
        "mu": primary_mu,
        "sigma": primary_sigma,
        "prob_pct": {str(B): round(a * 100, 1) for B, a in zip(barriers, ana_primary)},
    },
    "validation": check,
}
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print("=== 现货推算 (2027年4-5月) ===")
for k, v in spot_scen.items():
    print(f"{k}: 价格变动 {v['price_change_pct']:+.1f}% -> {v['spot_yuan_per_kg']} 元/公斤 "
          f"(期货锚 {v['futures_anchor_yuan_per_ton']}, 隐含漂移 {v['implied_annual_drift']})")
print("\n=== 触及概率矩阵 [%] (行=漂移/现货情景, 列=波动率) ===")
for dk in prob_matrix:
    for vk in prob_matrix[dk]:
        pr = prob_matrix[dk][vk]
        print(f"{dk:22s} | {vk:6s}: " + "  ".join(f"{B}={pr[str(B)]:5.1f}" for B in barriers))
print(f"\n=== 主情景 {results['primary']['label']} (mu={primary_mu}, sigma={primary_sigma}) ===")
for B, a in zip(barriers, ana_primary):
    print(f"  触及 {B}: {a*100:.1f}%")
print("\n=== 解析 vs 蒙特卡洛验证 ===")
for c in check:
    print(f"{c['scenario']} {c['B']}: 解析 {c['analytic_pct']}% | MC {c['mc_pct']}% | 差 {c['diff_pctpt']}pp")
print(f"\n结果已写入: {OUT}")
