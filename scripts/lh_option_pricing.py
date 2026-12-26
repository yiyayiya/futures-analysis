#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LH2705-C-9000 / LH2705-C-9300 看涨期权买方分析（Black-76 期货期权模型）
- 标的 F0 = 9465（LH2705 2026-12-25 结算价，大商所）
- 到期 T = 2027-04-19（美式，16吨/手）
- 隐含波动率基准 0.246：取同标的同到期日 LH2705-C-9600 2026-12-25 结算价反推 IV
  （来源 neodata 期权行情；9000/9300 档结算价与 IV 数据源缺档，故用模型推算，非交易所结算价）
- 输出：理论权利金、Greeks、标的涨跌情景下的期权价值与盈亏、概率映射
输出 data/clean/lh_option.json
"""
import json
import math
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "data", "clean", "lh_option.json")

F0 = 9465.0
EXPIRY = "2027-04-19"
START = "2026-12-26"
T_YEARS = ( __import__("datetime").date(2027, 4, 19) - __import__("datetime").date(2026, 12, 26) ).days / 365.0
R = 0.02
IV_BASE = 0.246  # LH2705-C-9600 2026-12-25 IV（neodata）
STRIKES = [9000.0, 9300.0]


def Phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def phi(x):
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def black76_call(F, K, T, r, sigma):
    """期货看涨期权（Black-76）价格与 Greeks"""
    if T <= 0:
        return max(F - K, 0.0), {}
    df = math.exp(-r * T)
    s = sigma * math.sqrt(T)
    d1 = (math.log(F / K) + 0.5 * sigma * sigma * T) / s
    d2 = d1 - s
    price = df * (F * Phi(d1) - K * Phi(d2))
    delta = df * Phi(d1)
    gamma = df * phi(d1) / (F * s)
    vega = df * F * phi(d1) * math.sqrt(T) / 100.0  # per 1% IV
    theta = -(df * F * phi(d1) * sigma / (2 * math.sqrt(T)) + r * K * df * Phi(d2)) / 365.0  # per day
    return price, {"delta": round(delta, 3), "gamma": round(gamma, 6),
                   "vega_per_1pct_iv": round(vega, 2), "theta_per_day": round(theta, 2)}


res = {
    "meta": {
        "as_of": "2026-12-26",
        "underlying": "LH2705 期货",
        "F0": F0,
        "F0_source": "大商所 2026-12-25 结算价（生意社/新浪/东财/neodata 一致）",
        "expiry": EXPIRY,
        "T_years": round(T_YEARS, 4),
        "days_to_expiry": ( __import__("datetime").date(2027, 4, 19) - __import__("datetime").date(2026, 12, 26) ).days,
        "contract_unit_ton": 16,
        "exercise": "美式",
        "r": R,
        "iv_base": IV_BASE,
        "iv_source": "LH2705-C-9600 2026-12-25 结算价反推 IV（neodata）；9000/9300 档数据源缺档，权利金为 Black-76 模型推算，非交易所结算价",
        "iv_sensitivity": {"低波": 0.22, "基准波": IV_BASE, "高波": 0.30},
    },
    "quotes": {},
    "scenarios": {},
}

for K in STRIKES:
    code = f"LH2705-C-{int(K)}"
    p, g = black76_call(F0, K, T_YEARS, R, IV_BASE)
    res["quotes"][code] = {
        "K": K, "intrinsic": round(max(F0 - K, 0.0), 1),
        "model_premium_yuan_per_ton": round(p, 1),
        "model_premium_yuan_per_lot": round(p * 16, 0),
        "time_value": round(p - max(F0 - K, 0.0), 1),
        "greeks": g,
    }

# 标的期货情景 -> 两张期权价值（基准 IV 不变，静态；并给到期内在价值）
pcts = [-0.10, -0.05, -0.03, 0.0, 0.02, 0.03, 0.05, 0.08, 0.10]
rows = []
for pct in pcts:
    F = F0 * (1 + pct)
    row = {"pct": pct, "F": round(F)}
    for K in STRIKES:
        code = f"LH2705-C-{int(K)}"
        p0 = res["quotes"][code]["model_premium_yuan_per_ton"]
        p_now, _ = black76_call(F, K, T_YEARS, R, IV_BASE)
        p_exp = max(F - K, 0.0)
        row[code] = {
            "value_now": round(p_now, 1),
            "pnl_pct": round((p_now / p0 - 1) * 100, 1),
            "value_at_expiry": round(p_exp, 1),
        }
    rows.append(row)
res["scenarios"]["underlying_shock"] = rows

# 权利金亏 3% 对应的标的跌幅（反解）：用二分法
def prem(K, F, sigma=IV_BASE):
    return black76_call(F, K, T_YEARS, R, sigma)[0]

res["risk_map"] = {}
for K in STRIKES:
    code = f"LH2705-C-{int(K)}"
    p0 = prem(K, F0)
    def solve_f(target_prem):
        lo, hi = 0.1, F0
        for _ in range(100):
            mid = (lo + hi) / 2
            if prem(K, mid) > target_prem:
                hi = mid
            else:
                lo = mid
        return (lo + hi) / 2
    f3 = solve_f(p0 * 0.97)
    f50 = solve_f(p0 * 0.50)
    res["risk_map"][code] = {
        "premium_drop_3pct_at_underlying": round(f3),
        "underlying_pct_for_premium_drop_3pct": round((f3 / F0 - 1) * 100, 2),
        "premium_drop_50pct_at_underlying": round(f50),
        "underlying_pct_for_premium_drop_50pct": round((f50 / F0 - 1) * 100, 2),
    }

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)

print("T_years =", res["meta"]["T_years"], " 天数 =", res["meta"]["days_to_expiry"], " IV_base =", IV_BASE)
print("\n=== 理论权利金（Black-76 推算，非结算价）===")
for code, v in res["quotes"].items():
    print(f"  {code}: 内在 {v['intrinsic']} + 时间价值 {v['time_value']} = {v['model_premium_yuan_per_ton']} 元/吨 "
          f"({v['model_premium_yuan_per_lot']:.0f} 元/手) | Greeks {v['greeks']}")
print("\n=== 标的期货情景 -> 期权价值 / 相对当前权利金涨跌 ===")
for r in rows:
    a = r["LH2705-C-9000"]
    b = r["LH2705-C-9300"]
    print(f"  标的 {r['pct']*100:+5.1f}% ({r['F']}): "
          f"C9000 {a['value_now']:6.1f} ({a['pnl_pct']:+6.1f}%) | "
          f"C9300 {b['value_now']:6.1f} ({b['pnl_pct']:+6.1f}%)")
print("\n=== 权利金亏 3% 对应标的跌幅 ===")
for code, v in res["risk_map"].items():
    print(f"  {code}: 标的跌到 {v['premium_drop_3pct_at_underlying']} ({v['underlying_pct_for_premium_drop_3pct']}%) 时权利金 −3%")
print("\n输出:", OUT)
