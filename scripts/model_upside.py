#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
四合约(LH2703/2705/2707/2709)从现价上涨10%/20%的触及概率
方法与 model.py 完全一致：GBM 首次触及概率解析解 + 蒙特卡洛(Brownian bridge)交叉验证
漂移按各合约交割月现货中枢映射：mu = ln(现货中枢*1000/现价)/T
输出 data/clean/results_upside.json
"""
import json
import math
import os
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(BASE, "data", "clean", "inputs.json"), encoding="utf-8") as f:
    cfg = json.load(f)

mc = cfg["multi_contract"]
vol = cfg["model"]["vol_scenarios"]
vols = {"低波": float(vol["低波"]), "基准波": float(vol["基准波"]), "高波": float(vol["高波"])}
upside = [float(x) for x in mc["upside_pct"]]
shift = mc["drift_shift"]
n_paths = int(cfg["model"]["mc_paths"])


def Phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def first_passage_up(S0, B, T, mu, sigma):
    b = math.log(B / S0)
    if b <= 0:
        return 1.0
    nu = mu - 0.5 * sigma * sigma
    s = sigma * math.sqrt(T)
    t1 = Phi((nu * T - b) / s)
    t2 = math.exp(2.0 * nu * b / (sigma * sigma)) * Phi((-b - nu * T) / s)
    return min(1.0, max(0.0, t1 + t2))


def mc_hit(S0, Bs, T, mu, sigma, n_paths, n_steps, seed):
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


results = {"meta": {
    "as_of": "2026-12-19",
    "quote_date": "2026-12-18",
    "method": "GBM首次触及概率解析解 + MC(Brownian bridge)验证；目标价=现价×(1+涨幅)",
    "source": mc["source"],
    "n_paths": n_paths,
}, "contracts": {}}

for i, c in enumerate(mc["contracts"]):
    code = c["code"]
    S0 = float(c["S0"])
    T = float(c["T"])
    anchor = float(c["spot_anchor"])
    anchor_fut = anchor * 1000.0
    mu_base = math.log(anchor_fut / S0) / T
    # 交易日步数按时间窗口比例
    n_steps = max(10, int(round(91 * T / 0.3616)))
    barriers = [S0 * (1.0 + p) for p in upside]

    # 四漂移情景
    drift_scen = {
        "悲观": mu_base + float(shift["悲观"]),
        "中性": 0.0,
        "基准": mu_base,
        "乐观": mu_base + float(shift["乐观"]),
    }

    matrix = {}
    for dk, mu in drift_scen.items():
        matrix[dk] = {}
        for vk, sigma in vols.items():
            matrix[dk][vk] = {
                f"+{int(p*100)}%": round(first_passage_up(S0, B, T, mu, sigma) * 100, 1)
                for p, B in zip(upside, barriers)
            }

    # 主情景: 基准漂移 + 基准波动；MC验证
    ana = [first_passage_up(S0, B, T, mu_base, vols["基准波"]) for B in barriers]
    mcres = mc_hit(S0, barriers, T, mu_base, vols["基准波"], n_paths, n_steps, seed=100 + i)
    validation = [
        {"upside": f"+{int(p*100)}%", "B": round(B),
         "analytic_pct": round(a * 100, 2), "mc_pct": round(float(mc_) * 100, 2),
         "diff_pctpt": round((float(mc_) - a) * 100, 2)}
        for p, B, a, mc_ in zip(upside, barriers, ana, mcres)
    ]

    results["contracts"][code] = {
        "S0": S0,
        "T": T,
        "end_date": c["end"],
        "spot_anchor": anchor,
        "futures_anchor": round(anchor_fut),
        "mu_base": round(mu_base, 4),
        "barriers": {f"+{int(p*100)}%": round(B) for p, B in zip(upside, barriers)},
        "reason": c["reason"],
        "matrix": matrix,
        "primary": {f"+{int(p*100)}%": round(a * 100, 1) for p, a in zip(upside, ana)},
        "validation": validation,
    }

with open(os.path.join(BASE, "data", "clean", "results_upside.json"), "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

# 打印汇总
print("=== 四合约上涨触及概率（基准漂移 + 基准波动28%）===")
for code, r in results["contracts"].items():
    print(f"{code}: S0={r['S0']}, T={r['T']}, 基准漂移={r['mu_base']:+.3f}, "
          f"目标价 {r['barriers']}")
    print(f"   +10%={r['primary']['+10%']}%   +20%={r['primary']['+20%']}%")
print("\n=== 基准漂移×基准波动：四漂移情景对照 (+10% / +20%) ===")
for code, r in results["contracts"].items():
    row = []
    for dk in ["悲观", "中性", "基准", "乐观"]:
        p10 = r["matrix"][dk]["基准波"]["+10%"]
        p20 = r["matrix"][dk]["基准波"]["+20%"]
        row.append(f"{dk}:{p10}/{p20}")
    print(f"{code}: " + "  ".join(row))
print("\n=== MC 验证 (基准情景) ===")
for code, r in results["contracts"].items():
    for v in r["validation"]:
        print(f"{code} {v['upside']}: 解析{v['analytic_pct']}% | MC{v['mc_pct']}% | 差{v['diff_pctpt']}pp")
print("\n结果已写入 data/clean/results_upside.json")
