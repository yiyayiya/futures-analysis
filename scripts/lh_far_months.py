"""获取生猪远月期货及期权一档快照，复算保护性多头、领口和看涨期权。"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo

from lh_protection import MULTIPLIER, fetch, parse_quotes


MONTHS = ("2705", "2707", "2709", "2711")
CHAIN_URL = "https://stock.finance.sina.com.cn/futures/api/openapi.php/OptionService.getOptionData"
SHANGHAI = ZoneInfo("Asia/Shanghai")
SCENARIOS = (12000, 13000, 14000)
REFERENCE_TRADES = {
    "2705": ("P9600", "P10000", "P9600/C10800", "C9600/C11000"),
    "2707": ("P10000", "P10400", "P10800", "P11200", "P12000", "P10800/C12400", "P11200/C12800", "C11200/C12800", "C12000/C13600"),
    "2709": ("P11200", "P11600", "P12000", "P12800", "P12000/C13200", "P12000/C14000", "C12000/C13200", "C12000/C14000"),
    "2711": ("P11600", "P12000", "P12400", "P12000/C14400", "C12400/C14400", "C12800/C14400", "C13200/C14400"),
}
OUTRIGHT_CALLS = {
    "2705": (9600, 10000, 10200, 10400, 10600),
    "2707": (10800, 11200, 11600, 12000, 12400, 12800),
    "2709": (11600, 12000, 12400, 12800, 13200, 13600, 14000),
    "2711": (12000, 12400, 12800, 13200, 13600, 14000, 14400),
}


def fetch_month(month):
    query = urlencode(dict(type="futures", product="lh_o", exchange="dce", pinzhong=f"lh{month}"))
    with urlopen(f"{CHAIN_URL}?{query}", timeout=10) as response:
        chain = json.load(response)["result"]["data"]
    symbols = [f"nf_LH{month}"]
    symbols.extend(f"P_OP_{row[-1]}" for side in ("up", "down") for row in chain[side])
    raw = fetch(symbols)
    return {"collected_at": datetime.now(SHANGHAI).isoformat(timespec="seconds"), "quotes": raw}


def trade_leg(quotes, month, option, is_buy):
    quote = quotes.get(f"P_OP_lh{month}{option}")
    if not quote or float(quote[3 if is_buy else 1]) <= 0 or int(quote[4 if is_buy else 0]) <= 0:
        raise ValueError(f"{option} 缺少{'卖一' if is_buy else '买一'}")
    print(
        f"  {option} {quote[32]} 买一 {quote[1]}×{quote[0]} "
        f"卖一 {quote[3]}×{quote[4]} 成交 {quote[41]}"
    )
    return float(quote[3 if is_buy else 1])


def evaluate(quotes, month, trade, futures_ask):
    buy, _, sell = trade.partition("/")
    premium = trade_leg(quotes, month, buy, is_buy=True)
    if sell:
        premium -= trade_leg(quotes, month, sell, is_buy=False)
    floor = int(buy[1:])
    cost = futures_ask + premium if buy.startswith("P") else floor + premium
    cap = int(sell[1:]) if sell else float("inf")
    pnl = [(min(max(price, floor), cap) - cost) * MULTIPLIER for price in SCENARIOS]
    print(
        f"  {trade} 净权利金 {premium * MULTIPLIER:g} "
        f"最大亏损 {max(cost - floor, 0) * MULTIPLIER:g} 保本 {cost:g} "
        f"最大盈利 {(cap - cost) * MULTIPLIER:g} 情景盈亏 {pnl}"
    )


def analyze(snapshot, include_calls=False):
    print(f"到期情景 {SCENARIOS} 元/吨，盈亏按元/组，未计交易费用")
    for month in MONTHS:
        source = snapshot[month]
        quotes = parse_quotes(source["quotes"])
        future = quotes[f"nf_LH{month}"]
        change = float(future[8]) / float(future[10]) - 1
        print(
            f"LH{month} 获取时刻 {source['collected_at']} 行情 {future[17]} {future[1]} "
            f"最新 {future[8]} 涨跌 {change:+.2%} 买一 {future[6]}×{future[11]} "
            f"卖一 {future[7]}×{future[12]} 成交/持仓 {future[14]}/{future[13]}"
        )
        trades = REFERENCE_TRADES[month]
        if include_calls:
            trades += tuple(f"C{strike}" for strike in OUTRIGHT_CALLS[month])
        for trade in trades:
            try:
                evaluate(quotes, month, trade, float(future[7]))
            except ValueError as error:
                print(f"  {trade} 未计算（{error}）")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--save", type=Path)
    modes.add_argument("--replay", type=Path)
    parser.add_argument("--calls", action="store_true", help="加算单买看涨期权")
    args = parser.parse_args()
    if args.save:
        with ThreadPoolExecutor() as executor:
            snapshot = dict(zip(MONTHS, executor.map(fetch_month, MONTHS)))
        with args.save.open("x", encoding="utf-8") as output:
            json.dump(snapshot, output, ensure_ascii=False, indent=2)
            output.write("\n")
    else:
        snapshot = json.loads(args.replay.read_text(encoding="utf-8"))
    analyze(snapshot, include_calls=args.calls)


if __name__ == "__main__":
    main()
