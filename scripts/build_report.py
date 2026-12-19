#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读取 cross_results.json 生成 HTML 研报(数据由程序注入, 避免手敲误差)"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(BASE, "data", "clean", "cross_results.json")
OUT = os.path.join(BASE, "reports", "全市场期货-1个月10%触及概率-20261219.html")

with open(RES, encoding="utf-8") as f:
    d = json.load(f)

rows = d["ranking_by_either"]
top3 = d["top3"]
sens = d["sensitivity"]
meta = d["meta"]
win = meta["window"]

# 图表数据: TOP20
top20 = rows[:20]
cat = [r["name"] for r in top20]
up = [r["mc_up_pct"] for r in top20]
dn = [r["mc_dn_pct"] for r in top20]
either = [r["mc_either_pct"] for r in top20]
sigma = [round(r["sigma"] * 100, 1) for r in top20]

# 散点: 全部44品种 (sigma, either)
scatter = [[round(r["sigma"] * 100, 1), r["mc_either_pct"], r["name"]] for r in rows]

# 敏感性
sens_symbols = ["FU", "EC", "BU"]
sens_labels = ["×0.7", "×0.85", "×1.0(基准)", "×1.15"]
sens_series = []
for sym in sens_symbols:
    s = sens[sym]
    sens_series.append({
        "name": s["name"],
        "data": [s["sigma_scenarios"][k] for k in ["×0.7", "×0.85", "×1.0", "×1.15"]],
    })

# 完整表格
table_rows = "".join(
    f"<tr><td>{i}</td><td>{r['name']}</td><td class='mono'>{r['symbol']}</td>"
    f"<td class='mono'>{r['contract']}</td><td class='num'>{r['S0']:,}</td>"
    f"<td class='num'>{r['sigma']*100:.1f}%</td>"
    f"<td class='num up'>{r['mc_up_pct']:.1f}%</td>"
    f"<td class='num dn'>{r['mc_dn_pct']:.1f}%</td>"
    f"<td class='num strong'>{r['mc_either_pct']:.1f}%</td></tr>"
    for i, r in enumerate(rows, 1)
)

top3_cards = "".join(
    f"""
    <div class="card rank-{i}">
      <div class="card-head"><span class="badge">NO.{i}</span><span class="card-name">{r['name']}</span><span class="card-sym">{r['symbol']} · {r['contract']}</span></div>
      <div class="card-main">{r['mc_either_pct']:.1f}<span class="pct">%</span></div>
      <div class="card-sub">窗口内触及 +10% 或 −10% 的概率</div>
      <div class="card-split">
        <div class="split-up"><span class="lbl">触及 +10%</span><b>{r['mc_up_pct']:.1f}%</b><small>目标 ¥{r['up_10_yuan']:,.0f}</small></div>
        <div class="split-dn"><span class="lbl">触及 −10%</span><b>{r['mc_dn_pct']:.1f}%</b><small>目标 ¥{r['dn_10_yuan']:,.0f}</small></div>
      </div>
      <div class="card-foot">60日已实现波动率 <b>{r['sigma']*100:.1f}%</b> · 12-18收盘 ¥{r['S0']:,.0f}</div>
    </div>"""
    for i, r in enumerate(top3, 1)
)

JSDATA = {
    "cat": cat, "up": up, "dn": dn, "either": either, "sigma": sigma,
    "scatter": scatter, "sensLabels": sens_labels, "sensSeries": sens_series,
}

html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>全市场商品期货 ±10% 触及概率 · 2026-12-19</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
:root{--bg:#f7f8fa;--card:#ffffff;--ink:#1a1d24;--sub:#5b6472;--line:#e3e7ee;--up:#c62828;--dn:#2e7d32;--accent:#1f4e79;--gold:#b8860b;}
*{box-sizing:border-box;}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;line-height:1.6;}
.wrap{max-width:1080px;margin:0 auto;padding:28px 20px 60px;}
header{border-bottom:3px solid var(--accent);padding-bottom:16px;margin-bottom:24px;}
h1{font-size:26px;margin:0 0 6px;letter-spacing:.5px;}
.meta{color:var(--sub);font-size:13px;}
.meta b{color:var(--accent);}
.section{margin:32px 0;}
h2{font-size:19px;margin:0 0 14px;padding-left:10px;border-left:4px solid var(--accent);}
h3{font-size:15px;margin:18px 0 10px;color:var(--accent);}
.tldr{background:linear-gradient(135deg,#eef3f9,#f7f8fa);border:1px solid #d5e0ec;border-radius:10px;padding:18px 22px;margin-bottom:8px;}
.tldr .lead{font-size:16px;font-weight:600;margin-bottom:8px;}
.tldr p{margin:6px 0;color:#333;font-size:14px;}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:16px;}
.card{background:var(--card);border:1px solid var(--line);border-top:4px solid var(--accent);border-radius:10px;padding:16px;box-shadow:0 2px 8px rgba(20,40,70,.05);}
.card.rank-1{border-top-color:var(--gold);}
.card-head{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;}
.badge{background:var(--accent);color:#fff;font-size:11px;padding:2px 7px;border-radius:4px;}
.rank-1 .badge{background:var(--gold);}
.card-name{font-size:18px;font-weight:700;}
.card-sym{font-size:11px;color:var(--sub);}
.card-main{font-size:42px;font-weight:800;color:var(--accent);line-height:1.15;margin:8px 0 0;}
.rank-1 .card-main{color:var(--gold);}
.pct{font-size:20px;margin-left:2px;}
.card-sub{font-size:12px;color:var(--sub);margin-bottom:12px;}
.card-split{display:flex;gap:8px;border-top:1px dashed var(--line);padding-top:10px;}
.card-split>div{flex:1;}
.split-up b{color:var(--up);} .split-dn b{color:var(--dn);}
.card-split .lbl{display:block;font-size:11px;color:var(--sub);}
.card-split b{display:block;font-size:18px;}
.card-split small{display:block;font-size:10px;color:#999;}
.card-foot{font-size:11px;color:var(--sub);margin-top:10px;border-top:1px solid var(--line);padding-top:8px;}
.warn{background:#fff8e6;border:1px solid #f0d99a;border-left:4px solid var(--gold);border-radius:8px;padding:14px 18px;margin-top:16px;font-size:14px;}
.warn b{color:#8a6500;}
.chart{width:100%;height:440px;background:var(--card);border:1px solid var(--line);border-radius:10px;}
.chart-sm{height:340px;}
table{width:100%;border-collapse:collapse;background:var(--card);font-size:13px;border:1px solid var(--line);border-radius:8px;overflow:hidden;}
th,td{padding:8px 10px;text-align:left;border-bottom:1px solid var(--line);}
th{background:#eef2f7;color:var(--accent);font-weight:600;position:sticky;top:0;}
tr:hover td{background:#fafbfd;}
td.num{text-align:right;font-variant-numeric:tabular-nums;}
td.mono{font-family:ui-monospace,Menlo,monospace;font-size:12px;color:var(--sub);}
.up{color:var(--up);font-weight:600;} .dn{color:var(--dn);font-weight:600;}
td.strong{font-weight:700;color:var(--accent);}
.tblwrap{max-height:560px;overflow:auto;border-radius:8px;}
.note{font-size:12.5px;color:var(--sub);margin-top:8px;}
.note b{color:var(--ink);}
ul.notes{font-size:13px;color:#444;padding-left:20px;}
ul.notes li{margin:6px 0;}
.method{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 22px;font-size:13.5px;}
.method code{background:#eef2f7;padding:1px 5px;border-radius:3px;font-size:12px;}
.disclaimer{background:#f0f2f5;border:1px solid var(--line);border-radius:8px;padding:14px 18px;font-size:12px;color:#555;margin-top:28px;}
.disclaimer b{color:#333;}
.src{font-size:12px;color:var(--sub);}
.src a{color:var(--accent);}
@media(max-width:760px){.cards{grid-template-columns:1fr;}h1{font-size:21px;}.chart{height:380px;}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>全市场商品期货 · 一个月内 ±10% 触及概率排名</h1>
  <div class="meta">数据截至 <b>2026-12-18 收盘</b> · 分析日 2026-12-19 · 窗口 <b>2026-12-19 → 2027-01-15</b>（27 自然日 / 19 交易日 / T=0.074 年）</div>
</header>

<div class="tldr">
  <div class="lead">结论：波动率最高的三个品种，是「一个月内出现 ±10% 行情」概率最高的三个</div>
  <p>在 <b>漂移 μ=0（无方向观点）</b> 假设下，用 GBM 首次触及概率模型计算，触及 +10% <i>或</i> −10% 概率最高的三个期货为：<b>燃油 FU（98.8%）、集运欧线 EC（98.4%）、沥青 BU（91.1%）</b>。</p>
  <p>三者 60 日已实现波动率分别为 72.0% / 69.5% / 54.2%，显著高于全市场。概率几乎由波动率单一决定——<b>这不等同于方向判断</b>：三者的上涨与下跌概率接近五五开（见下方提醒）。</p>
</div>

<div class="cards">__TOP3_CARDS__</div>

<div class="warn">
  <b>关键提醒 · 别把「高概率」误读成「看涨或看跌」：</b>「触及 +10% 或 −10%」是<b>并集概率</b>——只要价格在某天碰到任一边界就算。它高，只说明这个品种<b>波动大、容易走出 10% 级别行情</b>；至于往哪边走，燃油 +10%/−10% 为 59.7%/62.1%，集运欧线 58.5%/60.8%，沥青 49.3%/50.0%，<b>基本对称</b>。若要赌方向，请结合基本面另做判断，本模型不提供方向优势。
</div>

<div class="section">
  <h2>一、TOP20 触及概率对比</h2>
  <div id="chart1" class="chart"></div>
  <div class="note">红=触及 +10%，绿=触及 −10%（中国习惯）；浅灰=任一方向 ±10%。数据：波动率来自智期数据（2026-12-19，60 日已实现波动率），概率由本模型计算。柱按「任一方向」概率降序。</div>
</div>

<div class="section">
  <h2>二、核心逻辑：概率几乎由波动率单一驱动</h2>
  <div id="chart2" class="chart chart-sm"></div>
  <div class="note">横轴=60 日已实现波动率，纵轴=任一方向 ±10% 触及概率，共 44 个品种。两者高度单调正相关——在 1 个月窗口内，<b>波动率就是答案</b>；漂移 μ 的影响相对次要（μ=0 时涨跌概率近乎对称）。</div>
</div>

<div class="section">
  <h2>三、稳健性：波动率缩放敏感性</h2>
  <div id="chart3" class="chart chart-sm"></div>
  <div class="note">若未来实际波动率低于/高于当前 60 日 RV，TOP3 的「任一方向」概率如何变化。即使波动率下调 30%（×0.7），燃油 87.3%、集运欧线 84.9%、沥青 65.6%——<b>TOP3 排序不变</b>。</div>
</div>

<div class="section">
  <h2>四、完整排名（44 个品种）</h2>
  <div class="tblwrap">
  <table>
    <thead><tr><th>#</th><th>品种</th><th>代码</th><th>主力合约</th><th class="num">12-18收盘</th><th class="num">60日RV</th><th class="num">触及+10%</th><th class="num">触及−10%</th><th class="num">任一±10%</th></tr></thead>
    <tbody>__TABLE_ROWS__</tbody>
  </table>
  </div>
  <div class="note">收盘价：交易所日历史行情（2026-12-18），经生意社主力合约表交叉核对；波动率：智期数据 60 日已实现波动率（2026-12-19）。螺纹钢 RV 仅 9.1%，1 个月内触及 ±10% 概率≈0。</div>
</div>

<div class="section">
  <h2>五、方法论与数据说明</h2>
  <div class="method">
    <p><b>概率模型</b>：几何布朗运动 <code>dS = μS dt + σS dW</code>，取 μ=0（无方向观点）。对上边界 <code>B+=1.1·S0</code>、下边界 <code>B−=0.9·S0</code>，用<b>首次触及概率解析解</b>分别计算 P(up)、P(dn)；「任一方向」用 <b>20 万条蒙特卡洛路径</b>（含布朗桥步内穿越修正）求 up∪down。解析解与 MC 交叉验证最大误差 <b>0.28 个百分点</b>（见 results.json）。</p>
    <p><b>关键性质</b>：±10% 触及概率在数学上只依赖 σ、T、μ，<b>与 S0 绝对值无关</b>——所以 S0 仅用于展示目标价，不影响排序。窗口 T=0.074 年很短，概率对 σ 高度敏感、对 μ 相对不敏感。</p>
    <p><b>波动率口径</b>：采用 60 日已实现波动率（历史波动率），非期权隐含波动率。多个商品期权 IV 数据未覆盖全部品种，故统一用同一口径 RV 保证可比性。波动率有聚集性，部分品种近 20 日 RV 高于 60 日（如焦炭 20 日 40% vs 60 日 26.7%），可能低估短期波动。</p>
    <p><b>已纳入 44 个品种</b>：覆盖有色、贵金属、黑色、能化、农产品、新能源。未纳入：中证 500/1000 股指期货、国债期货、铂（缺同源价格或口径不一致）。</p>
  </div>
  <h3>来源与时间戳</h3>
  <div class="src">
    <ul class="notes">
      <li>价格：<b>交易所日历史行情</b>（经 agentic_search / neodata 取数），交易日 2026-12-18；<a href="https://futures.100ppi.com/qhb/domestic/" target="_blank">生意社 12-18 主力合约价格表</a>交叉核对。</li>
      <li>波动率：<a href="https://zhiqishuju.com/vol/index.html" target="_blank">智期数据 · 全部期货品种波动率统计</a>，数据日期 2026-12-19，60 日已实现波动率，基于交易所日线计算。</li>
      <li>波动分位参考：<a href="https://stock.finance.sina.com.cn/stock/go.php/vReport_Show/kind/11/rptid/850967035384/index.phtml" target="_blank">信达期货《商品期货波动跟踪》</a>，2026-12-18（第三方研报，需核实原文）。</li>
      <li>焦炭波动率补充：<a href="https://zhiqishuju.com/symbols/j0001.html" target="_blank">直球数据 · 焦炭</a>，2026-12-18。</li>
      <li>计算脚本：<code>scripts/cross_sectional.py</code>；输入 <code>data/clean/market_snapshot.json</code>；输出 <code>data/clean/cross_results.json</code>。全程可复现。</li>
    </ul>
  </div>
  <h3>反向声音 / 已知局限</h3>
  <ul class="notes">
    <li><b>集运欧线 EC</b> 是航运指数期货，受地缘与运价事件驱动，波动/流动性特征与商品不同；EC2701 于 2027 年 1 月临近交割，若持有至 1 月中旬需注意流动性——它的高概率含「事件驱动」成分，稳定性弱于商品。</li>
    <li><b>燃油 FU</b> 72% 的 RV 部分来自 12 月原油系剧烈波动（12-17 原油单日涨超 8%）。若地缘溢价消退，波动率可能快速回落；敏感性分析已覆盖此情形（×0.7 时仍 87.3%）。</li>
    <li><b>历史 ≠ 未来</b>：60 日 RV 是回看指标，无法预知突发事件。触及概率是「在给定波动率假设下的条件概率」，不是对未来行情的无条件预测。</li>
    <li><b>触及 ≠ 到期站上</b>：本模型算「摸到一次即算」（路径依赖），天然高于「到期时涨跌 10%」的概率。若你关心的是 1 月 15 日当天收在 ±10% 之外，那是另一套（到期分布）算法。</li>
    <li>聚乙烯、聚丙烯、沪铜等品种，neodata 主力连续与生意社主力表的合约月份不同，本报告统一取 neodata 结构化日行情；S0 差异不影响概率排序。</li>
  </ul>
</div>

<div class="disclaimer">
  <b>免责声明</b>：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。过往表现不预示未来收益。
</div>

</div>
<script>
var D = __JSDATA__;
echarts.init(document.getElementById('chart1')).setOption({
  tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
  legend: { data: ['触及+10%', '触及-10%', '任一方向±10%'], top: 4 },
  grid: { left: 50, right: 20, top: 44, bottom: 70 },
  xAxis: { type: 'category', data: D.cat, axisLabel: { rotate: 45, fontSize: 11 } },
  yAxis: { type: 'value', name: '概率(%)', max: 100, axisLabel: { formatter: '{value}%' } },
  series: [
    { name: '触及+10%', type: 'bar', data: D.up, itemStyle: { color: '#c62828' } },
    { name: '触及-10%', type: 'bar', data: D.dn, itemStyle: { color: '#2e7d32' } },
    { name: '任一方向±10%', type: 'line', data: D.either, smooth: true, symbol: 'circle', symbolSize: 5, lineStyle: { color: '#1f4e79', width: 2 }, itemStyle: { color: '#1f4e79' } }
  ]
});
echarts.init(document.getElementById('chart2')).setOption({
  tooltip: { trigger: 'item', formatter: function(p){ return p.data[2] + '<br/>60日RV: ' + p.data[0] + '%<br/>任一±10%: ' + p.data[1] + '%'; } },
  grid: { left: 55, right: 25, top: 20, bottom: 50 },
  xAxis: { type: 'value', name: '60日已实现波动率(%)', axisLabel: { formatter: '{value}%' } },
  yAxis: { type: 'value', name: '任一±10%概率(%)', axisLabel: { formatter: '{value}%' } },
  series: [{ type: 'scatter', data: D.scatter, symbolSize: 9, itemStyle: { color: '#1f4e79', opacity: 0.75 } }]
});
echarts.init(document.getElementById('chart3')).setOption({
  tooltip: { trigger: 'axis' },
  legend: { data: D.sensSeries.map(function(s){ return s.name; }), top: 4 },
  grid: { left: 50, right: 20, top: 44, bottom: 40 },
  xAxis: { type: 'category', data: D.sensLabels },
  yAxis: { type: 'value', name: '任一±10%概率(%)', min: 50, max: 100, axisLabel: { formatter: '{value}%' } },
  series: D.sensSeries.map(function(s, i){ return { name: s.name, type: 'line', data: s.data, smooth: true, symbol: 'circle', symbolSize: 7, lineStyle: { width: 2 } }; })
});
</script>
</body>
</html>
"""

html = html.replace("__TOP3_CARDS__", top3_cards)
html = html.replace("__TABLE_ROWS__", table_rows)
html = html.replace("__JSDATA__", json.dumps(JSDATA, ensure_ascii=False))

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write(html)
print("HTML written:", OUT)
print("size:", len(html), "chars")
