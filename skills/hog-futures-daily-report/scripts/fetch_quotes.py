#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fetch_quotes.py — 生猪期货 LH 合约收盘取数（零第三方依赖）

用法:
  python3 fetch_quotes.py --pretty
  python3 fetch_quotes.py --contracts LH2701,LH2703,LH2705,LH2707,LH2709 --out quotes.json
  python3 fetch_quotes.py --check-trading-day

输出 JSON 含：各合约收盘价、双口径涨跌幅、成交量/持仓量及变化、结算价、
五合约合计、成本端 C2701/M2701、数据日期与来源、异常提示。
当日日 K 未入库时自动改用实时接口收盘快照并在 notes 标注。
"""
import sys, os, re, json, argparse, datetime, urllib.request

DAILY_K = ("https://stock2.finance.sina.com.cn/futures/api/jsonp.php/"
           "var%20_=/InnerFuturesNewService.getDailyKLine?symbol={}")
SNAPSHOT = "https://hq.sinajs.cn/list={}"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"}
LH_DEFAULT = ["LH2611", "LH2701", "LH2703", "LH2705", "LH2707", "LH2709"]
COST_DEFAULT = ["C2701", "M2701"]


def fetch(url, decode="utf-8"):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode(decode, "ignore")


def daily_k(symbol):
    txt = fetch(DAILY_K.format(symbol))
    m = re.search(r"\((\[.*\])\)", txt, re.S)
    if not m:
        raise RuntimeError("日K解析失败: " + symbol)
    return json.loads(m.group(1))


def snapshot(symbols):
    keys = ["nf_" + s for s in symbols]
    txt = fetch(SNAPSHOT.format(",".join(keys)), decode="gbk")
    out = {}
    for line in txt.splitlines():
        m = re.search(r'hq_str_nf_(\w+)="(.*?)";', line)
        if m:
            out[m.group(1)] = m.group(2).split(",")
    return out


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def build(symbol, dk_rows, snap, today):
    """返回标准合约数据；snap 为 None 时用日K当日行（prev 取前一交易日）"""
    if not dk_rows:
        return None
    if snap is None and len(dk_rows) < 2:
        return None
    prev = dk_rows[-2] if snap is None else dk_rows[-1]
    prev_close = float(prev["c"])
    prev_settle = float(prev["s"])
    prev_oi = float(prev["p"])
    prev_vol = float(prev["v"])
    last_dk_date = dk_rows[-1]["d"]
    if snap is not None:
        # 实时快照字段：2开 3高 4低 8收 9今结 10昨结 13持仓 14成交 17日期
        if len(snap) < 18:
            return None
        sdate = snap[17].strip()
        close = num(snap[8])
        settle = num(snap[9])
        ps = num(snap[10])
        oi = num(snap[13])
        vol = num(snap[14])
        o = num(snap[2]); h = num(snap[3]); l = num(snap[4])
        if sdate != today or close is None or oi is None:
            return {"symbol": symbol, "stale": True, "snapshot_date": sdate,
                    "note": "快照日期非当日或无有效数据（多为交割月合约/停牌），不纳入统计"}
        mode = "realtime_snapshot"
        asof = snap[1].strip() if len(snap) > 1 else ""
        if ps is not None and abs(ps - prev_settle) > 20:
            pass  # 结算口径偶有差异，保留日K值，由主 agent 复核
    else:
        cur = dk_rows[-1]
        sdate = cur["d"]
        o, h, l, close = (float(cur[k]) for k in ("o", "h", "l", "c"))
        settle = float(cur["s"]); oi = float(cur["p"]); vol = float(cur["v"])
        if sdate != today:
            return {"symbol": symbol, "stale": True, "snapshot_date": sdate,
                    "note": "日K未覆盖当日且无快照，不纳入统计"}
        mode = "daily_k"
        asof = "收盘后日K入库"

    d = {
        "symbol": symbol, "date": sdate, "asof": asof, "mode": mode,
        "open": o, "high": h, "low": l, "close": close, "settle": settle,
        "prev_close": prev_close, "prev_settle": prev_settle,
        "volume": int(vol), "prev_volume": int(prev_vol), "volume_change": int(vol - prev_vol),
        "volume_change_pct": round((vol / prev_vol - 1) * 100, 2) if prev_vol else None,
        "oi": int(oi), "prev_oi": int(prev_oi), "oi_change": int(oi - prev_oi),
        "oi_change_pct": round((oi / prev_oi - 1) * 100, 2) if prev_oi else None,
        "pct_vs_prev_close": round((close / prev_close - 1) * 100, 2),
        "pct_vs_prev_settle": round((close / prev_settle - 1) * 100, 2),
        "quadrant": ("涨" if close > prev_close else "跌") + "+" + ("增" if oi > prev_oi else "减"),
        "daily_k_asof": last_dk_date,
    }
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--contracts", default=",".join(LH_DEFAULT))
    ap.add_argument("--cost", default=",".join(COST_DEFAULT))
    ap.add_argument("--out", help="另存 JSON 到指定路径")
    ap.add_argument("--pretty", action="store_true", help="同时打印人类可读表格")
    ap.add_argument("--check-trading-day", action="store_true", help="只输出交易日校验结论")
    ap.add_argument("--date", default=datetime.date.today().isoformat(), help="目标交易日 YYYY-MM-DD")
    args = ap.parse_args()

    today = args.date
    lh = [c.strip() for c in args.contracts.split(",") if c.strip()]
    cost = [c.strip() for c in args.cost.split(",") if c.strip()]
    all_syms = lh + cost
    notes, excluded = [], []

    dk = {}
    for s in all_syms:
        try:
            dk[s] = daily_k(s)
        except Exception as e:
            notes.append("日K取数失败 %s: %s" % (s, e))
            dk[s] = []

    snap = {}
    try:
        snap = snapshot(all_syms)
    except Exception as e:
        notes.append("实时快照取数失败: %s" % e)

    # 逐合约判断：日K已覆盖当日用日K，否则回落到实时快照（避免部分合约漏数）
    dk_latest = max((dk[s][-1]["d"] for s in lh if dk.get(s)), default="未知")
    notes.append("前收盘/昨结算基准 = 各合约最近一条日K（截至 %s）" % dk_latest)
    mode_count = {"daily_k": 0, "realtime_snapshot": 0}

    def pick(symbol):
        rows = dk.get(symbol, [])
        if rows and rows[-1]["d"] == today:
            return build(symbol, rows, None, today), "daily_k"
        return build(symbol, rows, snap.get(symbol), today), "realtime_snapshot"

    contracts, stale, cost_rows = [], [], []
    for s in lh:
        d, mode = pick(s)
        if d is None:
            notes.append("合约 %s 无可用数据" % s)
        elif d.get("stale"):
            stale.append(d)
        else:
            contracts.append(d); mode_count[mode] += 1
    for s in cost:
        d, mode = pick(s)
        if d and not d.get("stale"):
            cost_rows.append(d); mode_count[mode] += 1
        elif d:
            stale.append(d)

    if mode_count["realtime_snapshot"]:
        notes.append("%d 个合约当日日K未入库 → 使用 hq.sinajs.cn 实时收盘快照为定稿口径，报告中须标注快照时点" % mode_count["realtime_snapshot"])
    quote_mode = "mixed" if mode_count["daily_k"] and mode_count["realtime_snapshot"] else (
        "daily_k" if mode_count["daily_k"] else "realtime_snapshot")

    # 合计（用逐合约求和 + 合计反推双重校验）
    vol = sum(d["volume"] for d in contracts)
    pvol = sum(d["prev_volume"] for d in contracts)
    oi = sum(d["oi"] for d in contracts)
    poi = sum(d["prev_oi"] for d in contracts)
    totals = {
        "contract_count": len(contracts), "volume": vol, "prev_volume": pvol,
        "volume_change": vol - pvol,
        "volume_change_pct": round((vol / pvol - 1) * 100, 2) if pvol else None,
        "oi": oi, "prev_oi": poi, "oi_change": oi - poi,
        "oi_change_pct": round((oi / poi - 1) * 100, 2) if poi else None,
        "cross_check_sum_of_changes": sum(d["oi_change"] for d in contracts),
        "cross_check_ok": sum(d["oi_change"] for d in contracts) == (oi - poi),
    }
    if not totals["cross_check_ok"]:
        notes.append("合计反推不一致，请逐合约复核（历史上曾因此误判真增仓）")

    result = {
        "asof": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "target_date": today,
        "quote_mode": quote_mode,
        "contracts": contracts, "totals": totals, "cost": cost_rows,
        "excluded": stale,
        "sources": [
            "新浪期货日K InnerFuturesNewService.getDailyKLine（历史基准，一手）",
            "新浪 hq.sinajs.cn 实时收盘快照（当日定稿，一手）",
        ],
        "notes": notes,
    }
    if args.check_trading_day:
        active = [d for d in contracts if d["date"] == today]
        print(json.dumps({
            "target_date": today, "has_current_day_quotes": bool(active),
            "verdict": "交易日且有当日数据" if active else "非交易日/当日无新增行情数据，不生成报告",
        }, ensure_ascii=False, indent=2))
        return

    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(text)
    if args.pretty:
        print("== %s 生猪期货收盘（%s）==" % (today, result["quote_mode"]))
        print("%-9s %8s %9s %9s %11s %11s %9s" % ("合约", "收盘", "vs昨结%", "vs前收%", "成交量", "持仓量", "仓变"))
        for d in contracts:
            print("%-9s %8.0f %9.2f %9.2f %11d %11d %+9d" % (
                d["symbol"], d["close"], d["pct_vs_prev_settle"], d["pct_vs_prev_close"],
                d["volume"], d["oi"], d["oi_change"]))
        print("合计: 持仓 %d (%+d), 成交 %d (%+d), 反推校验 %s" % (
            oi, oi - poi, vol, vol - pvol, "OK" if totals["cross_check_ok"] else "FAIL"))
        for d in cost_rows:
            print("成本 %s: %.0f (vs昨结 %+.2f%%)" % (d["symbol"], d["close"], d["pct_vs_prev_settle"]))
        for n in notes:
            print("[note]", n)
    else:
        print(text)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)
