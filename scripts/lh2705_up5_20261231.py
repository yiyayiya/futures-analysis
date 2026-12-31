#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LH2705 从现价 ¥9,545/吨 在交割月前(至 2027-04-30)上涨 5% 的概率测算
数据源：
  1. 用户截图 2026-12-31 14:55 行情：LH2705 = 9,545 元/吨，持仓 118,537，多仓2手浮亏240元
  2. 新浪财经/DCE 日K线 (2026-05-27 ~ 2026-12-30, 149根) -> 真实历史波动率 RV / Parkinson / 经验窗口
  3. 新浪财经/DCE 2026-12-31 14:58 实时 LH2705 期权链 -> 真实隐含波动率 IV (Black-76 & 美式二叉树验证)
方法：
  - GBM 向上首次触及概率解析解 (reflection principle) + 20万条蒙特卡洛(Brownian bridge)交叉验证
  - 期末收在上方概率 (Terminal P(S_T >= B))
  - 双障碍竞速概率 (先触及 +5% vs 先触及 -5% / -10%)
  - 期权隐含风险中性概率 (Black-76 N(d2) + 看涨价差斜率数字期权近似)
输出：data/clean/lh2705_up5_20261231.json
"""
import datetime
import json
import math
import os
import re
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(BASE, "data", "raw", "2026-12-31")
OUT = os.path.join(BASE, "data", "clean", "lh2705_up5_20261231.json")

# ---------- 0. 基础参数 ----------
START = datetime.date(2026, 12, 31)
END_PRE_DELIV = datetime.date(2027, 4, 30)  # 交割月前最后一个交易日(周五)
END_OPT_EXP = datetime.date(2027, 4, 19)    # 2705期权最后交易日(交割月前一个月第12个交易日)

# 大商所 2027 年休市日(不含周末)
HOLIDAYS_WEEKDAY = {
    datetime.date(2027, 1, 1),   # 元旦(周五)
    datetime.date(2027, 2, 5),   # 春节(周五)
    datetime.date(2027, 2, 8),
    datetime.date(2027, 2, 9),
    datetime.date(2027, 2, 10),
    datetime.date(2027, 2, 11),
    datetime.date(2027, 2, 12),  # 春节(周五)
    datetime.date(2027, 4, 5),   # 清明(周一)
}


def count_trading_days(d_start, d_end):
    """统计 (d_start, d_end] 内的交易日数"""
    days = 0
    cur = d_start + datetime.timedelta(days=1)
    while cur <= d_end:
        if cur.weekday() < 5 and cur not in HOLIDAYS_WEEKDAY:
            days += 1
        cur += datetime.timedelta(days=1)
    return days


CAL_DAYS = (END_PRE_DELIV - START).days
TRADING_DAYS = count_trading_days(START, END_PRE_DELIV)
T_CAL = CAL_DAYS / 365.0
T_TRADING = TRADING_DAYS / 243.0  # A股/期货年均约243个交易日

CAL_DAYS_OPT = (END_OPT_EXP - START).days
TRADING_DAYS_OPT = count_trading_days(START, END_OPT_EXP)
T_OPT = CAL_DAYS_OPT / 365.0

# 截图基准价
S0 = 9545.0
TARGET_EXACT = S0 * 1.05               # 10,022.25
TARGET_TICK_UP = 10025.0               # 最小变动价位5元/吨，向上取整 (+5.03%)
TARGET_TICK_DN = 10020.0               # 向下取整 (+4.98%)
DOWN_5 = 9065.0                        # ≈ -5.03% (9545*0.95 = 9067.75)
DOWN_10 = 8590.0                       # ≈ -10.01% (9545*0.90 = 8590.5)
R_FREE = 0.018                         # 近似无风险利率(1年期国债/Shibor低位参考，仅用于期权贴现)

N_PATHS = 200000


def Phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def black76_call(F, K, T, r, sigma):
    if sigma <= 0 or T <= 0:
        return math.exp(-r * T) * max(F - K, 0.0)
    s = sigma * math.sqrt(T)
    d1 = (math.log(F / K) + 0.5 * s * s) / s
    d2 = d1 - s
    return math.exp(-r * T) * (F * Phi(d1) - K * Phi(d2))


def black76_put(F, K, T, r, sigma):
    if sigma <= 0 or T <= 0:
        return math.exp(-r * T) * max(K - F, 0.0)
    s = sigma * math.sqrt(T)
    d1 = (math.log(F / K) + 0.5 * s * s) / s
    d2 = d1 - s
    return math.exp(-r * T) * (K * Phi(-d2) - F * Phi(-d1))


def american_futures_option_crr(F, K, T, r, sigma, opt_type="C", steps=200):
    dt = T / steps
    u = math.exp(sigma * math.sqrt(dt))
    d = 1.0 / u
    p = (1.0 - d) / (u - d)  # futures risk-neutral drift = 0
    disc = math.exp(-r * dt)
    j = np.arange(steps + 1)
    ST = F * (u ** j) * (d ** (steps - j))
    if opt_type == "C":
        vals = np.maximum(ST - K, 0.0)
    else:
        vals = np.maximum(K - ST, 0.0)
    for i in range(steps - 1, -1, -1):
        vals = disc * (p * vals[1:] + (1.0 - p) * vals[:-1])
        Si = F * (u ** np.arange(i + 1)) * (d ** (i - np.arange(i + 1)))
        intrinsic = np.maximum(Si - K, 0.0) if opt_type == "C" else np.maximum(K - Si, 0.0)
        vals = np.maximum(vals, intrinsic)
    return float(vals[0])


def implied_vol_b76(price, F, K, T, r, opt_type="C"):
    intrinsic = math.exp(-r * T) * (max(F - K, 0.0) if opt_type == "C" else max(K - F, 0.0))
    if price <= intrinsic + 1e-6:
        return None
    lo, hi = 0.01, 2.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        val = black76_call(F, K, T, r, mid) if opt_type == "C" else black76_put(F, K, T, r, mid)
        if val > price:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def first_passage_up(S0, B, T, mu, sigma):
    """GBM 向上首次触及概率解析解 P(max_{0<=t<=T} S_t >= B)"""
    b = math.log(B / S0)
    if b <= 0:
        return 1.0
    nu = mu - 0.5 * sigma * sigma
    s = sigma * math.sqrt(T)
    t1 = Phi((nu * T - b) / s)
    t2 = math.exp(2.0 * nu * b / (sigma * sigma)) * Phi((-b - nu * T) / s)
    return min(1.0, max(0.0, t1 + t2))


def first_passage_down(S0, B, T, mu, sigma):
    """将价格取倒数，向下触及等价于倒数价格向上触及。"""
    return first_passage_up(1 / S0, 1 / B, T, sigma**2 - mu, sigma)


def terminal_above(S0, B, T, mu, sigma):
    """GBM 期末高于目标价概率 P(S_T >= B)"""
    b = math.log(B / S0)
    nu = mu - 0.5 * sigma * sigma
    s = sigma * math.sqrt(T)
    return min(1.0, max(0.0, Phi((nu * T - b) / s)))


def mc_simulate(S0, up_B, dn_Bs, T, mu, sigma, n_paths, n_steps, seed=20261231):
    """蒙特卡洛(Brownian bridge修正)：首次触及 + 期末高于 + 双障碍竞速(先涨到up还是先跌到dn)"""
    rng = np.random.default_rng(seed)
    dt = T / n_steps
    nu = mu - 0.5 * sigma * sigma
    sig_dt = sigma * math.sqrt(dt)
    b_up = math.log(up_B / S0)
    b_dns = [math.log(db / S0) for db in dn_Bs]

    x = np.zeros(n_paths)
    hit_up = np.zeros(n_paths, dtype=bool)
    hit_dn = [np.zeros(n_paths, dtype=bool) for _ in dn_Bs]
    up_before_dn = [np.zeros(n_paths, dtype=bool) for _ in dn_Bs]
    dn_before_up = [np.zeros(n_paths, dtype=bool) for _ in dn_Bs]

    for _ in range(n_steps):
        prev = x.copy()
        x = prev + nu * dt + sig_dt * rng.standard_normal(n_paths)

        # 本步是否上穿 up_B
        step_up = x >= b_up
        cand_up = (~step_up) & (prev < b_up) & (x < b_up)
        if cand_up.any():
            p = np.exp(-2.0 * (b_up - prev[cand_up]) * (b_up - x[cand_up]) / (sigma * sigma * dt))
            step_up[cand_up] = rng.random(cand_up.sum()) < p

        # 检查每个下障碍
        for idx, b_dn in enumerate(b_dns):
            step_dn = x <= b_dn
            cand_dn = (~step_dn) & (prev > b_dn) & (x > b_dn)
            if cand_dn.any():
                p = np.exp(-2.0 * (prev[cand_dn] - b_dn) * (x[cand_dn] - b_dn) / (sigma * sigma * dt))
                step_dn[cand_dn] = rng.random(cand_dn.sum()) < p

            neither = (~hit_up) & (~hit_dn[idx])
            both_now = neither & step_up & step_dn
            only_up = neither & step_up & (~step_dn)
            only_dn = neither & step_dn & (~step_up)
            up_before_dn[idx] |= only_up
            dn_before_up[idx] |= only_dn
            # 极罕见同日双穿按步末距离近似(几乎为0)
            if both_now.any():
                up_before_dn[idx] |= both_now & (x >= 0)
                dn_before_up[idx] |= both_now & (x < 0)
            hit_dn[idx] |= step_dn

        hit_up |= step_up

    term_up = x >= b_up
    race = {}
    for idx, db in enumerate(dn_Bs):
        race[str(int(db))] = {
            "up_first_pct": round(float(up_before_dn[idx].mean()) * 100, 2),
            "dn_first_pct": round(float(dn_before_up[idx].mean()) * 100, 2),
            "neither_pct": round(float((~hit_up & ~hit_dn[idx]).mean()) * 100, 2),
            "dn_touch_pct": round(float(hit_dn[idx].mean()) * 100, 2),
        }
    return {
        "mc_touch_up_pct": round(float(hit_up.mean()) * 100, 2),
        "mc_term_up_pct": round(float(term_up.mean()) * 100, 2),
        "race": race,
    }


# ---------- 1. 解析历史日 K 线，计算真实波动率与统计 ----------
with open(os.path.join(RAW_DIR, "lh2705-daily-kline.json"), encoding="utf-8") as f:
    kraw = json.load(f)
bars = kraw["data"]
closes = np.array([float(b["c"]) for b in bars])
settles = np.array([float(b["s"]) for b in bars])
highs = np.array([float(b["h"]) for b in bars])
lows = np.array([float(b["l"]) for b in bars])
dates = [b["d"] for b in bars]

r_c = np.diff(np.log(closes))
r_s = np.diff(np.log(settles))
hl = np.log(highs / lows)

# 也加上 2026-12-31 盘中截图价 9545 (相对于12-30收盘9510/结算9550) 仅作对照，主RV基于已收盘日线至12-30
def rv(arr, n):
    return float(np.std(arr[-n:], ddof=1) * math.sqrt(243))


def parkinson_rv(hl_arr, n):
    return float(math.sqrt(np.mean(hl_arr[-n:] ** 2) / (4.0 * math.log(2.0)) * 243))


rv_stats = {
    "date_range": f"{dates[0]} ~ {dates[-1]}",
    "bars": len(bars),
    "returns": len(r_c),
    "last_close_20261230": float(closes[-1]),
    "last_settle_20261230": float(settles[-1]),
    "max_high": float(highs.max()),
    "max_high_date": dates[int(highs.argmax())],
    "min_low": float(lows.min()),
    "min_low_date": dates[int(lows.argmin())],
    "close_rv": {f"RV{n}": round(rv(r_c, n) * 100, 2) for n in (10, 20, 40, 60, 120)} | {"RV_all": round(rv(r_c, len(r_c)) * 100, 2)},
    "settle_rv": {f"RV{n}": round(rv(r_s, n) * 100, 2) for n in (10, 20, 40, 60, 120)} | {"RV_all": round(rv(r_s, len(r_s)) * 100, 2)},
    "parkinson_rv": {f"PK{n}": round(parkinson_rv(hl, n) * 100, 2) for n in (20, 60)} | {"PK_all": round(parkinson_rv(hl, len(hl)) * 100, 2)},
}

# 历史滚动窗口经验检验，窗口长度与预测期一致
win_h = TRADING_DAYS
emp_hits_close = 0
emp_hits_terminal = 0
emp_hits_high = 0
emp_total = 0
if len(bars) > win_h:
    for i in range(len(bars) - win_h):
        emp_total += 1
        target = closes[i] * 1.05
        if highs[i + 1 : i + 1 + win_h].max() >= target:
            emp_hits_high += 1
        if closes[i + 1 : i + 1 + win_h].max() >= target:
            emp_hits_close += 1
        if closes[i + win_h] >= target:
            emp_hits_terminal += 1
# 也看一下 20日/40日 滚动触及 +5% 频率(作为短期动量参照)
emp_short = {}
for wh in (20, 40):
    hh = sum(1 for i in range(len(bars) - wh) if highs[i + 1 : i + 1 + wh].max() >= closes[i] * 1.05)
    tot = len(bars) - wh
    emp_short[f"{wh}td"] = {"windows": tot, "hits_high": hh, "rate_pct": round(hh / tot * 100, 1)}

rv_stats["empirical_up5"] = {
    f"horizon_{win_h}td": {
        "overlapping_windows": emp_total,
        "hits_intraday_high": emp_hits_high,
        "rate_high_pct": round(emp_hits_high / emp_total * 100, 1) if emp_total else None,
        "hits_close": emp_hits_close,
        "rate_close_pct": round(emp_hits_close / emp_total * 100, 1) if emp_total else None,
        "hits_terminal_close": emp_hits_terminal,
        "rate_terminal_close_pct": round(emp_hits_terminal / emp_total * 100, 1) if emp_total else None,
        "caveat": f"样本仅149根日K线，{win_h}交易日滚动窗口不足2个非重叠样本，仅作描述性参考",
    },
    "shorter_horizons": emp_short,
}

def historical_may_contract(year):
    """上一年最后一个收盘价为基准，统计至交割月前最后一个交易日。"""
    symbol = f"LH{year % 100}05"
    path = os.path.join(RAW_DIR, f"{symbol.lower()}-daily-kline.json")
    with open(path, encoding="utf-8") as f:
        history = json.load(f)["data"]
    base = max((b for b in history if b["d"] < f"{year}-01-01"), key=lambda b: b["d"])
    window = [b for b in history if f"{year}-01-01" <= b["d"] < f"{year}-05-01"]
    if not window or window[-1]["d"] < f"{year}-04-28" or any(int(b["v"]) <= 0 for b in window):
        raise ValueError(f"{symbol} 交割月前行情不完整")
    price = int(float(base["c"]))
    target = math.ceil(price * 105 / 500) * 5
    down_target = price * 95 // 500 * 5
    peak = max(window, key=lambda b: float(b["h"]))
    trough = min(window, key=lambda b: float(b["l"]))
    end = window[-1]
    return {
        "symbol": symbol, "base_date": base["d"], "base_close": price,
        "trading_days": len(window), "target": target,
        "first_touch": next((b["d"] for b in window if float(b["h"]) >= target), None),
        "peak_date": peak["d"], "peak": int(float(peak["h"])),
        "peak_return_pct": round((float(peak["h"]) / price - 1) * 100, 2),
        "down_target": down_target,
        "first_down_touch": next((b["d"] for b in window if float(b["l"]) <= down_target), None),
        "low_date": trough["d"], "low": int(float(trough["l"])),
        "low_return_pct": round((float(trough["l"]) / price - 1) * 100, 2),
        "end_down_hit": float(end["c"]) <= down_target,
        "end_date": end["d"], "end_close": int(float(end["c"])),
        "end_return_pct": round((float(end["c"]) / price - 1) * 100, 2),
        "end_hit": float(end["c"]) >= target,
    }


may_history = [historical_may_contract(year) for year in range(2022, 2027)]

# ---------- 2. 解析实时 LH2705 期权链，反推 IV 与风险中性概率 ----------
opt_quotes = []
curve = {}
with open(os.path.join(RAW_DIR, "lh2705-chain-quotes.txt"), encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        sym = k.replace("var hq_str_", "")
        val = v.strip('";')
        if not val:
            continue
        fields = val.split(",")
        if sym.startswith("nf_LH"):
            curve[sym.replace("nf_", "")] = {
                "time": fields[1],
                "open": float(fields[2]),
                "high": float(fields[3]),
                "low": float(fields[4]),
                "bid": float(fields[6]),
                "ask": float(fields[7]),
                "last": float(fields[8]),
                "prev_settle": float(fields[10]),
                "oi": int(float(fields[13])),
                "vol": int(float(fields[14])),
                "date": fields[17],
            }
        elif sym.startswith("P_OP_lh2705"):
            m = re.search(r"lh2705([CP])(\d+)", sym)
            if not m:
                continue
            otype, strike = m.group(1), int(m.group(2))
            bid_q, bid = int(fields[0]), float(fields[1])
            last = float(fields[2])
            ask, ask_q = float(fields[3]), int(fields[4])
            oi = int(float(fields[5])) if fields[5] else 0
            vol = int(float(fields[41])) if len(fields) > 41 and fields[41] else 0
            ts_q = fields[32] if len(fields) > 32 else ""
            if strike < 9000 or strike > 11000:
                continue
            if (bid > 0 and ask > 0 and ask >= bid) or last > 0:
                spread_pct = (ask - bid) / ((ask + bid) / 2) * 100 if (bid > 0 and ask > 0) else 999.0
                mid = 0.5 * (bid + ask) if (bid > 0 and ask > 0 and spread_pct < 20.0) else last
                if mid <= 0:
                    continue
                F_opt = curve["LH2705"]["last"] if "LH2705" in curve else S0
                iv_b76 = implied_vol_b76(mid, F_opt, strike, T_OPT, R_FREE, otype)
                if iv_b76 is None:
                    continue
                # 美式二叉树反推校验(仅对近值核心档位)
                iv_amer = None
                if strike in (9500, 9600, 9700, 10000, 10200, 10400) and bid > 0 and ask > 0 and spread_pct < 15.0:
                    lo, hi = max(0.05, iv_b76 - 0.05), min(0.80, iv_b76 + 0.05)
                    for _ in range(25):
                        mm = 0.5 * (lo + hi)
                        if american_futures_option_crr(F_opt, strike, T_OPT, R_FREE, mm, otype, steps=120) > mid:
                            hi = mm
                        else:
                            lo = mm
                    iv_amer = round(0.5 * (lo + hi) * 100, 2)
                opt_quotes.append({
                    "symbol": f"lh2705{otype}{strike}",
                    "type": otype,
                    "strike": strike,
                    "bid": bid,
                    "ask": ask,
                    "last": last,
                    "mid_used": round(mid, 2),
                    "spread_pct": round(spread_pct, 1) if spread_pct < 900 else None,
                    "oi": oi,
                    "vol": vol,
                    "time": ts_q,
                    "iv_b76_pct": round(iv_b76 * 100, 2),
                    "iv_american_pct": iv_amer,
                })

# 提取流动最好的近值/微虚值期权(买卖价差<10%, 持仓>=100)
liquid_opts = [
    o for o in opt_quotes
    if o["spread_pct"] is not None and o["spread_pct"] < 10.0 and o["oi"] >= 100 and 9300 <= o["strike"] <= 10500
]
iv_atm_avg = float(np.mean([o["iv_b76_pct"] for o in liquid_opts])) / 100.0 if liquid_opts else 0.25
# 重点看 C10000 (紧邻目标价10022.25, 成交670手/持仓1215手)
c10000 = next((o for o in opt_quotes if o["symbol"] == "lh2705C10000"), None)
c9600 = next((o for o in opt_quotes if o["symbol"] == "lh2705C9600"), None)
c9700 = next((o for o in opt_quotes if o["symbol"] == "lh2705C9700"), None)
c10400 = next((o for o in opt_quotes if o["symbol"] == "lh2705C10400"), None)

iv_c10000 = c10000["iv_b76_pct"] / 100.0 if c10000 else iv_atm_avg

# 数字期权斜率近似：P_Q(F_T >= 10000) ≈ -e^(rT) * (C(10400)-C(9600)) / 800
rn_digital = {}
F_live = curve["LH2705"]["last"]
if c9600 and c10400:
    slope_9600_10400 = -math.exp(R_FREE * T_OPT) * (c10400["mid_used"] - c9600["mid_used"]) / 800.0
    rn_digital["spread_C9600_C10400_mid_10000_pct"] = round(slope_9600_10400 * 100, 1)
if c9700 and c10400:
    slope_9700_10400 = -math.exp(R_FREE * T_OPT) * (c10400["mid_used"] - c9700["mid_used"]) / 700.0
    rn_digital["spread_C9700_C10400_mid_10050_pct"] = round(slope_9700_10400 * 100, 1)
if c9600 and c10000:
    rn_digital["spread_C9600_C10000_mid_9800_pct"] = round(-math.exp(R_FREE * T_OPT) * (c10000["mid_used"] - c9600["mid_used"]) / 400.0 * 100, 1)
if c10000 and c10400:
    rn_digital["spread_C10000_C10400_mid_10200_pct"] = round(-math.exp(R_FREE * T_OPT) * (c10400["mid_used"] - c10000["mid_used"]) / 400.0 * 100, 1)

# Black-76 N(d2) at 10,025 using C10000 IV
rn_nd2_opt = terminal_above(S0, TARGET_TICK_UP, T_OPT, 0.0, iv_c10000)
rn_nd2_pre = terminal_above(S0, TARGET_TICK_UP, T_CAL, 0.0, iv_c10000)
rn_touch_opt = first_passage_up(S0, TARGET_TICK_UP, T_OPT, 0.0, iv_c10000)
rn_touch_pre = first_passage_up(S0, TARGET_TICK_UP, T_CAL, 0.0, iv_c10000)

# ---------- 3. 主矩阵：漂移 × 波动率 ----------
# 波动率档位：低波(22%), RV60, 期权IV(C10000), RV20, 高波(35%)
rv20_s = rv(r_s, 20)
rv60_s = rv(r_s, 60)
vols = {
    "低波_22%": 0.22,
    f"期权IV_{iv_c10000*100:.1f}%": iv_c10000,
    f"RV20_{rv20_s*100:.1f}%": rv20_s,
    f"RV60_{rv60_s*100:.1f}%": rv60_s,
    "高波_35%": 0.35,
}
# 漂移档位：结合当前现货9.19元/公斤、近月7555/8300深度贴水与机构预期(2027Q2 9.2~10.2)
mu_anchor_102 = math.log(10200.0 / S0) / T_CAL  # 现货中枢10.2元/公斤 (原reports基准)
mu_anchor_92 = math.log(9200.0 / S0) / T_CAL    # 国盛Q2预测9.2元/公斤
drifts = {
    "偏空_Q2磨底(9.2)": mu_anchor_92,     # 约 -11.2%/年
    "中性_无方向(市场隐含)": 0.0,
    "弱修复_10.0元/公斤": math.log(10000.0 / S0) / T_CAL,  # 约 +14.2%/年
    "基准修复_10.2元/公斤": mu_anchor_102,  # 约 +20.2%/年
    "乐观去化_11.0元/公斤": math.log(11000.0 / S0) / T_CAL, # 约 +43.2%/年
}

matrix_touch = {}
matrix_term = {}
for dk, mu in drifts.items():
    matrix_touch[dk] = {}
    matrix_term[dk] = {}
    for vk, sig in vols.items():
        matrix_touch[dk][vk] = round(first_passage_up(S0, TARGET_TICK_UP, T_CAL, mu, sig) * 100, 1)
        matrix_term[dk][vk] = round(terminal_above(S0, TARGET_TICK_UP, T_CAL, mu, sig) * 100, 1)

# 精确对照：TARGET_EXACT (10022.25) vs TICK_DN (10020) vs TICK_UP (10025)
tick_check = {}
for label, B in (("10020(+4.98%)", TARGET_TICK_DN), ("10022.25(+5.00%)", TARGET_EXACT), ("10025(+5.03%)", TARGET_TICK_UP)):
    tick_check[label] = {
        "neutral_iv_touch_pct": round(first_passage_up(S0, B, T_CAL, 0.0, iv_c10000) * 100, 2),
        "neutral_rv60_touch_pct": round(first_passage_up(S0, B, T_CAL, 0.0, rv60_s) * 100, 2),
    }

# MC 验证 + 双障碍竞速 (核心情景：无方向市场中性 + 基准修复10.2 + 偏空Q2磨底9.2，配期权IV与RV20/RV60)
validations = []
for dk, mu in [("偏空_Q2磨底(9.2)", drifts["偏空_Q2磨底(9.2)"]), ("中性_无方向(市场隐含)", 0.0), ("基准修复_10.2元/公斤", mu_anchor_102)]:
    for vk, sig in [(f"期权IV_{iv_c10000*100:.1f}%", iv_c10000), (f"RV20_{rv20_s*100:.1f}%", rv20_s), (f"RV60_{rv60_s*100:.1f}%", rv60_s)]:
        ana_t = first_passage_up(S0, TARGET_TICK_UP, T_CAL, mu, sig)
        ana_e = terminal_above(S0, TARGET_TICK_UP, T_CAL, mu, sig)
        mc = mc_simulate(S0, TARGET_TICK_UP, [DOWN_5, DOWN_10], T_CAL, mu, sig, N_PATHS, TRADING_DAYS, seed=20261231)
        validations.append({
            "drift": dk,
            "mu": round(mu, 4),
            "vol": vk,
            "sigma": round(sig, 4),
            "analytic_touch_pct": round(ana_t * 100, 2),
            "mc_touch_pct": mc["mc_touch_up_pct"],
            "diff_touch_pp": round(mc["mc_touch_up_pct"] - ana_t * 100, 2),
            "analytic_term_pct": round(ana_e * 100, 2),
            "mc_term_pct": mc["mc_term_up_pct"],
            "barrier_race": mc["race"],
        })

# 2手多仓持仓盈亏映射 (截图: 现价9545, 多仓2手, 浮亏240元 -> 推算均价9552.5元/吨)
est_avg_cost = S0 + 240.0 / (16.0 * 2)
pos_pnl = {
    "lots": 2,
    "multiplier_ton_per_lot": 16,
    "tick_value_per_lot_yuan": 80,
    "current_price": S0,
    "floating_pnl_screenshot_yuan": -240.0,
    "implied_avg_cost": est_avg_cost,
    "at_10025_pnl_yuan": round((TARGET_TICK_UP - est_avg_cost) * 16 * 2, 2),
    "at_9065_pnl_yuan": round((DOWN_5 - est_avg_cost) * 16 * 2, 2),
    "at_8590_pnl_yuan": round((DOWN_10 - est_avg_cost) * 16 * 2, 2),
    "at_8300_lh2703_pnl_yuan": round((curve["LH2703"]["last"] - est_avg_cost) * 16 * 2, 2),
}

# 期权替代方案：参考单日C10000卖一价、买一价
opt_ref = {
    "C10000_ask_yuan_per_ton": c10000["ask"] if c10000 else None,
    "C10000_lot_cost_yuan": round(c10000["ask"] * 16, 0) if c10000 else None,
    "C10000_breakeven": round(10000 + c10000["ask"], 1) if c10000 else None,
}

with open(os.path.join(RAW_DIR, "lh2705-close.txt"), encoding="utf-8") as f:
    close_fields = next(line for line in f if line.startswith("var hq_str_nf_LH2705=")).split('"')[1].split(",")
close_price = int(float(close_fields[5]))
if close_fields[17] != str(START) or close_price <= 0:
    raise ValueError("LH2705 收盘行情日期或价格异常")
close_target = math.ceil(close_price * 105 / 500) * 5
close_down_target = close_price * 95 // 500 * 5
put_9000 = next(o for o in opt_quotes if o["symbol"] == "lh2705P9000")
down_vols = {
    "C10000_IV": iv_c10000,
    "P9000_IV": put_9000["iv_b76_pct"] / 100,
    "RV60_settle": rv60_s,
    "RV60_close": rv(r_c, 60),
}
down_comparison = {}
for label, sigma in down_vols.items():
    touch = first_passage_down(close_price, close_down_target, T_CAL, 0, sigma)
    terminal = 1 - terminal_above(close_price, close_down_target, T_CAL, 0, sigma)
    down_comparison[label] = {
        "annual_vol_pct": round(100 * sigma, 2),
        "touch_pct": round(100 * touch, 2),
        "terminal_pct": round(100 * terminal, 2),
    }
result = {
    "close_comparison": {
        "date": close_fields[17], "time": close_fields[1], "close": close_price,
        "target": close_target,
        "down_target": close_down_target,
        "neutral_down": down_comparison,
        "put_9000": put_9000,
        "neutral_iv_touch_pct": round(100 * first_passage_up(close_price, close_target, T_CAL, 0, iv_c10000), 2),
        "neutral_iv_terminal_pct": round(100 * terminal_above(close_price, close_target, T_CAL, 0, iv_c10000), 2),
    },
    "may_history": may_history,
    "meta": {
        "as_of": "2026-12-31T14:58:58+08:00",
        "start_date": str(START),
        "end_pre_delivery": str(END_PRE_DELIV),
        "end_option_expiry": str(END_OPT_EXP),
        "calendar_days": CAL_DAYS,
        "trading_days": TRADING_DAYS,
        "T_cal_years": round(T_CAL, 4),
        "T_trading_years": round(T_TRADING, 4),
        "calendar_days_opt": CAL_DAYS_OPT,
        "trading_days_opt": TRADING_DAYS_OPT,
        "T_opt_years": round(T_OPT, 4),
        "S0": S0,
        "target_exact": TARGET_EXACT,
        "target_tick_up": TARGET_TICK_UP,
        "target_tick_dn": TARGET_TICK_DN,
        "down_5": DOWN_5,
        "down_10": DOWN_10,
        "r_free": R_FREE,
        "mc_paths": N_PATHS,
    },
    "curve_20261231": curve,
    "rv_stats": rv_stats,
    "option_summary": {
        "F_live": F_live,
        "liquid_atm_iv_pct": round(iv_atm_avg * 100, 2),
        "C10000_iv_b76_pct": c10000["iv_b76_pct"] if c10000 else None,
        "C10000_iv_american_pct": c10000["iv_american_pct"] if c10000 else None,
        "liquid_options": liquid_opts,
        "digital_spread_probs_opt_expiry": rn_digital,
        "b76_nd2_10025_opt_expiry_pct": round(rn_nd2_opt * 100, 1),
        "b76_nd2_10025_pre_deliv_pct": round(rn_nd2_pre * 100, 1),
        "rn_touch_10025_opt_expiry_pct": round(rn_touch_opt * 100, 1),
        "rn_touch_10025_pre_deliv_pct": round(rn_touch_pre * 100, 1),
        "opt_ref": opt_ref,
    },
    "tick_check": tick_check,
    "drifts_annualized": {k: round(v, 4) for k, v in drifts.items()},
    "vols_annualized": {k: round(v, 4) for k, v in vols.items()},
    "matrix_touch_pct": matrix_touch,
    "matrix_term_pct": matrix_term,
    "validations_and_race": validations,
    "position_2lots": pos_pnl,
}

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

# 打印关键摘要
print(f"=== 时间窗口：{START} -> {END_PRE_DELIV} ({CAL_DAYS}自然日 / {TRADING_DAYS}交易日, T={T_CAL:.4f}年) ===")
print(f"=== 基准价：{S0:.0f} | 目标+5%：{TARGET_EXACT:.2f} (取整 {TARGET_TICK_UP:.0f}, +{(TARGET_TICK_UP/S0-1)*100:.2f}%) ===")
print("\n--- 期限结构 (2026-12-31 14:58) ---")
for c in ("LH2701", "LH2703", "LH2705", "LH2707", "LH2709", "LH2711"):
    q = curve[c]
    chg = (q["last"] / q["prev_settle"] - 1) * 100
    print(f"  {c}: 最新 {q['last']:.0f} ({chg:+.2f}%) 昨结 {q['prev_settle']:.0f} 持仓 {q['oi']}")
print("\n--- 历史波动率 (LH2705日K至12-30, 149根) ---")
print("  收盘RV:", rv_stats["close_rv"])
print("  结算RV:", rv_stats["settle_rv"])
print("  Parkinson:", rv_stats["parkinson_rv"])
print("  历史经验+5%:", rv_stats["empirical_up5"])
print("\n--- 期权链流动性核心档位 & IV ---")
for o in liquid_opts:
    print(f"  {o['symbol']}: 买{o['bid']}/卖{o['ask']}/中{o['mid_used']} 持仓{o['oi']} 成交{o['vol']} | B76_IV={o['iv_b76_pct']}% 美式IV={o['iv_american_pct']}%")
print("  数字价差隐含期末概率(至2027-04-19):", rn_digital)
print(f"  C10000 IV({iv_c10000*100:.2f}%) 风险中性 -> 期权到期(04-19): 期末{rn_nd2_opt*100:.1f}% / 触及{rn_touch_opt*100:.1f}% | 交割月前(04-30): 期末{rn_nd2_pre*100:.1f}% / 触及{rn_touch_pre*100:.1f}%")
print("\n--- 首次触及+5%(10025)概率矩阵 [%] ---")
vol_keys = list(vols.keys())
print("  " + f"{'漂移情景':22s}" + "".join(f"{vk:>15s}" for vk in vol_keys))
for dk in drifts:
    print("  " + f"{dk:22s}" + "".join(f"{matrix_touch[dk][vk]:14.1f}%" for vk in vol_keys))
print("\n--- 期末收在10025上方概率矩阵 [%] ---")
for dk in drifts:
    print("  " + f"{dk:22s}" + "".join(f"{matrix_term[dk][vk]:14.1f}%" for vk in vol_keys))
print("\n--- MC验证 & 双障碍竞速 (先涨5% vs 先跌5%/10%) ---")
for v in validations:
    r5 = v["barrier_race"][str(int(DOWN_5))]
    r10 = v["barrier_race"][str(int(DOWN_10))]
    print(f"  {v['drift']} | {v['vol']}: 解析{v['analytic_touch_pct']}% / MC{v['mc_touch_pct']}% (差{v['diff_touch_pp']:+.2f}pp) | 先涨5%={r5['up_first_pct']}% vs 先跌5%={r5['dn_first_pct']}% (未触及{r5['neither_pct']}%) | 触及-10%={r10['dn_touch_pct']}%")
print("\n--- 2手多仓盈亏参考 ---")
print(" ", pos_pnl)
print("\n已写入:", OUT)
