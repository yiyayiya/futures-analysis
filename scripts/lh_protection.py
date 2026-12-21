"""抓取新浪生猪期货和期权一档行情，或按已保存的快照复算到期盈亏。"""

import argparse
import re
from pathlib import Path
from urllib.request import Request, urlopen


MULTIPLIER = 16
FUTURES = [f"LH27{month:02d}" for month in range(1, 12, 2)]
MARCH_PUTS = tuple(range(8400, 9301, 100))
OPTIONS = [
    *(f"lh2703P{strike}" for strike in MARCH_PUTS),
    "lh2703C8700",
    "lh2703C9500",
    "lh2705P9600",
]


def fetch(symbols=None):
    if symbols is None:
        symbols = [f"nf_{code}" for code in FUTURES]
        symbols.extend(f"P_OP_{code}" for code in OPTIONS)
    request = Request(
        "https://hq.sinajs.cn/list=" + ",".join(symbols),
        headers={"Referer": "https://finance.sina.com.cn/"},
    )
    with urlopen(request, timeout=10) as response:
        return response.read().decode("gb18030")


def parse_quotes(raw):
    return {
        code: payload.split(",")
        for code, payload in re.findall(r'var hq_str_(\w+)="([^"]+)";', raw)
    }


def analyze(raw):
    quotes = parse_quotes(raw)
    for code in FUTURES:
        quote = quotes[f"nf_{code}"]
        time = quote[1]
        change = float(quote[8]) / float(quote[10]) - 1
        print(
            f"{code} {quote[17]} {time[:2]}:{time[2:4]}:{time[4:]} "
            f"最新 {quote[8]} 涨跌 {change:+.2%} 买/卖 {quote[6]}/{quote[7]} "
            f"卖量 {quote[12]} 成交 {quote[14]} 持仓 {quote[13]}"
        )

    for code in OPTIONS:
        quote = quotes[f"P_OP_{code}"]
        print(
            f"{code} {quote[32]} 买/卖 {quote[1]}/{quote[3]} "
            f"买量/卖量 {quote[0]}/{quote[4]} 最新 {quote[2]} 成交 {quote[41]}"
        )

    march_entry = float(quotes["nf_LH2703"][7])
    may_entry = float(quotes["nf_LH2705"][7])
    print("组合到期最大亏损（元/组） / 盈亏平衡（元/吨），未计交易费用")
    for entry, contract, strikes in [
        (march_entry, "lh2703", MARCH_PUTS),
        (may_entry, "lh2705", (9600,)),
    ]:
        for strike in strikes:
            premium = float(quotes[f"P_OP_{contract}P{strike}"][3])
            print(
                f"{contract}+P{strike} "
                f"{(entry + premium - strike) * MULTIPLIER:g} / {entry + premium:g}"
            )

    put_ask = float(quotes["P_OP_lh2703P8700"][3])
    call_ask = float(quotes["P_OP_lh2703C8700"][3])
    call_bid = float(quotes["P_OP_lh2703C9500"][1])
    collar_cost = march_entry + put_ask - call_bid
    print(
        f"lh2703+P8700-C9500 {(collar_cost - 8700) * MULTIPLIER:g} / {collar_cost:g} "
        f"最大盈利 {(9500 - collar_cost) * MULTIPLIER:g}"
    )
    print(f"lh2703C8700 {call_ask * MULTIPLIER:g} / {8700 + call_ask:g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--save", type=Path, help="将新快照保存为 UTF-8 文本")
    modes.add_argument("--replay", type=Path, help="读取已保存的快照")
    args = parser.parse_args()
    raw = fetch() if args.save else args.replay.read_text(encoding="utf-8")
    analyze(raw)
    if args.save:
        with args.save.open("x", encoding="utf-8") as output:
            output.write(raw)


if __name__ == "__main__":
    main()
