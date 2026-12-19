#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成方向性 ±10% 概率 HTML 报告(数据程序注入)"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(BASE, "data", "clean", "directional_results.json"), encoding="utf-8") as f:
    d = json.load(f)
with open(os.path.join(BASE, "data", "clean", "market_snapshot.json"), encoding="utf-8") as f:
    snap = json.load(f)

up_full = d["ranking_up_full"][:10]
dn_full = d["ranking_dn_full"][:10]
top3_up = d["top3_up_full"]
top3_dn = d["top3_dn_full"]
allrows = d["all"]
win = d["meta"]["window"]

# 卡片
def cards(items, kind, prob_key):
    cls = "up-card" if kind == "up" else "dn-card"
    out = ""
    for i, r in enumerate(items, 1):
        p = r[prob_key]
        other = r["pdn_full"] if kind == "up" else r["pup_full"]
        out += f"""
        <div class="card {cls}">
          <div class="card-head"><span class="badge">NO.{i}</span><span class="card-name">{r['name']}</span><span class="card-sym">{r['symbol']} · {r['contract']}</span></div>
          <div class="card-main">{p:.1f}<span class="pct">%</span></div>
          <div class="card-sub">窗口内触及 {'+10%' if kind=='up' else '-10%'} 的概率</div>
          <div class="card-foot">近1月动量 <b>{('%+.1f%%' % r['r_1m_pct']) if r['r_1m_pct'] is not None else 'n/a'}</b> · 60日RV {r['sigma']*100:.1f}% · 反向概率 {other:.1f}%</div>
        </div>"""
    return out

# 稳健性对照表(full/half/zero)
robust_symbols = []
for r in top3_up + top3_dn:
    if r["symbol"] not in robust_symbols:
        robust_symbols.append(r["symbol"])
robust_rows = ""
for sym in robust_symbols:
    r = next(x for x in allrows if x["symbol"] == sym)
    robust_rows += (f"<tr><td>{r['name']}</td><td class='num'>{r['r_1m_pct']:+.1f}%</td>"
                    f"<td class='num'>{r['nu_full']:+.2f}</td>"
                    f"<td class='num up'>{r['pup_full']:.1f}%</td><td class='num up'>{r['pup_half']:.1f}%</td><td class='num up'>{r['pup_zero']:.1f}%</td>"
                    f"<td class='num dn'>{r['pdn_full']:.1f}%</td><td class='num dn'>{r['pdn_half']:.1f}%</td><td class='num dn'>{r['pdn_zero']:.1f}%</td></tr>")

# 完整表(按上涨概率排序)
full_table = ""
for i, r in enumerate(sorted(allrows, key=lambda x: x["pup_full"], reverse=True), 1):
    roll = r["rollover"]
    roll_tag = "⚠" if roll else ""
    full_table += (f"<tr title='{roll}'><td>{i}</td><td>{r['name']} {roll_tag}</td><td class='mono'>{r['symbol']}</td>"
                   f"<td class='num'>{r['sigma']*100:.1f}%</td>"
                   f"<td class='num'>{('%+.1f%%' % r['r_1m_pct']) if r['r_1m_pct'] is not None else '—'}</td>"
                   f"<td class='num up'>{r['pup_full']:.1f}%</td><td class='num dn'>{r['pdn_full']:.1f}%</td></tr>")

JSDATA = {
    "catUp": [r["name"] for r in up_full],
    "pUp": [r["pup_full"] for r in up_full],
    "pDnOfUp": [r["pdn_full"] for r in up_full],
    "catDn": [r["name"] for r in dn_full],
    "pDn": [r["pdn_full"] for r in dn_full],
    "pUpOfDn": [r["pup_full"] for r in dn_full],
    "scatter": [[round(r["nu_full"], 2), r["pup_full"], r["pdn_full"], r["name"]] for r in allrows if r["r_1m_pct"] is not None],
    "robustNames": [next(x for x in allrows if x["symbol"] == s)["name"] for s in robust_symbols],
    "rUpFull": [next(x for x in allrows if x["symbol"] == s)["pup_full"] for s in robust_symbols],
    "rUpHalf": [next(x for x in allrows if x["symbol"] == s)["pup_half"] for s in robust_symbols],
    "rUpZero": [next(x for x in allrows if x["symbol"] == s)["pup_zero"] for s in robust_symbols],
    "rDnFull": [next(x for x in allrows if x["symbol"] == s)["pdn_full"] for s in robust_symbols],
    "rDnHalf": [next(x for x in allrows if x["symbol"] == s)["pdn_half"] for s in robust_symbols],
    "rDnZero": [next(x for x in allrows if x["symbol"] == s)["pdn_zero"] for s in robust_symbols],
}

html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>方向性 ±10% 触及概率 TOP3 · 2026-12-19</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
:root{--bg:#f7f8fa;--card:#fff;--ink:#1a1d24;--sub:#5b6472;--line:#e3e7ee;--up:#c62828;--dn:#2e7d32;--accent:#1f4e79;}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;line-height:1.6}
.wrap{max-width:1080px;margin:0 auto;padding:28px 20px 60px}
header{border-bottom:3px solid var(--accent);padding-bottom:16px;margin-bottom:24px}
h1{font-size:25px;margin:0 0 6px}.meta{color:var(--sub);font-size:13px}.meta b{color:var(--accent)}
.section{margin:32px 0}h2{font-size:19px;margin:0 0 14px;padding-left:10px;border-left:4px solid var(--accent)}
.tldr{background:linear-gradient(135deg,#eef3f9,#f7f8fa);border:1px solid #d5e0ec;border-radius:10px;padding:18px 22px}
.tldr .lead{font-size:16px;font-weight:700;margin-bottom:8px}.tldr p{margin:6px 0;font-size:14px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:16px}
.cards{display:flex;flex-direction:column;gap:10px}
.card{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--up);border-radius:9px;padding:12px 14px}
.dn-card{border-left-color:var(--dn)}
.card-head{display:flex;align-items:baseline;gap:7px;flex-wrap:wrap}
.badge{background:var(--up);color:#fff;font-size:10px;padding:2px 6px;border-radius:4px}
.dn-card .badge{background:var(--dn)}
.card-name{font-size:16px;font-weight:700}.card-sym{font-size:10px;color:var(--sub)}
.card-main{font-size:30px;font-weight:800;line-height:1.2;margin-top:4px}.up-card .card-main{color:var(--up)}.dn-card .card-main{color:var(--dn)}
.pct{font-size:16px;margin-left:2px}.card-sub{font-size:11px;color:var(--sub)}
.card-foot{font-size:11px;color:var(--sub);margin-top:6px;border-top:1px dashed var(--line);padding-top:6px}
.warn{background:#fff8e6;border:1px solid #f0d99a;border-left:4px solid #b8860b;border-radius:8px;padding:14px 18px;margin-top:16px;font-size:14px}
.warn b{color:#8a6500}
.chart{width:100%;height:420px;background:var(--card);border:1px solid var(--line);border-radius:10px}
.chart-sm{height:360px}
table{width:100%;border-collapse:collapse;background:var(--card);font-size:13px;border:1px solid var(--line)}
th,td{padding:7px 9px;text-align:left;border-bottom:1px solid var(--line)}th{background:#eef2f7;color:var(--accent);font-weight:600;position:sticky;top:0}
tr:hover td{background:#fafbfd}td.num{text-align:right;font-variant-numeric:tabular-nums}td.mono{font-family:ui-monospace,monospace;font-size:12px;color:var(--sub)}
.up{color:var(--up);font-weight:600}.dn{color:var(--dn);font-weight:600}
.tblwrap{max-height:540px;overflow:auto;border-radius:8px}
.note{font-size:12.5px;color:var(--sub);margin-top:8px}.note b{color:var(--ink)}
.method{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 22px;font-size:13.5px}
.method code{background:#eef2f7;padding:1px 5px;border-radius:3px;font-size:12px}
ul.notes{font-size:13px;color:#444;padding-left:20px}ul.notes li{margin:6px 0}
.disclaimer{background:#f0f2f5;border:1px solid var(--line);border-radius:8px;padding:14px 18px;font-size:12px;color:#555;margin-top:28px}
.src{font-size:12px;color:var(--sub)}.src a{color:var(--accent)}
.tag{display:inline-block;background:#fff0f0;color:var(--up);font-size:11px;padding:2px 8px;border-radius:4px;margin-left:6px}
.tag-g{background:#eef8ef;color:var(--dn)}
@media(max-width:760px){.grid2{grid-template-columns:1fr}h1{font-size:20px}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>方向性：上涨 / 下跌 10% 触及概率 TOP3</h1>
  <div class="meta">窗口 <b>2026-12-19 → 2027-01-15</b>（19 交易日 / T=0.074 年）· 方向来自<b>近1月动量外推</b> · 数据截至 2026-12-18 收盘</div>
</header>

<div class="tldr">
  <div class="lead">结论（全动量档）</div>
  <p><span class="tag">上涨 +10%</span> <b>集运欧线 73.0%</b>、<b>聚丙烯 61.8%</b>、<b>纯苯 56.2%</b></p>
  <p><span class="tag tag-g">下跌 −10%</span> <b>燃油 68.0%</b>、<b>苹果 63.0%</b>、<b>沪银 61.4%</b></p>
  <p style="color:#8a6500"><b>稳健性差异</b>：下跌榜在「全动量/半动量/零动量」三档下稳居前三（燃油/苹果/沪银）；上涨榜仅<b>集运欧线</b>三档第一，第二三名随动量强度切换——见第四节。</p>
</div>

<div class="warn">
  <b>先讲清假设，否则这组数字会被误用：</b>上一版 μ=0（无方向观点）时，涨跌概率必然接近对称，两榜重合。要分出方向，必须注入方向信息——这里用<b>近1个月真实涨跌动量外推</b>（ln(1+r)/T，缩尾至年化±1.0）。这是<b>趋势延续假设，不是预测</b>；短期行情有反转风险。多个品种期间发生主力换月，动量含跳空污染，已逐项标注 ⚠。
</div>

<div class="section">
  <h2>一、上涨 +10% 概率 TOP3</h2>
  <div class="cards">__CARDS_UP__</div>
</div>
<div class="section">
  <h2>二、下跌 −10% 概率 TOP3</h2>
  <div class="cards">__CARDS_DN__</div>
</div>

<div class="section">
  <h2>三、TOP10 双向概率对比</h2>
  <div id="chartA" class="chart"></div>
  <div id="chartB" class="chart" style="margin-top:14px"></div>
  <div class="note">上图：上涨概率 TOP10（红=上涨+10%，浅绿=同品种下跌概率）；下图：下跌概率 TOP10（绿=下跌−10%，浅红=同品种上涨概率）。可直观看出每个品种的方向偏向。</div>
</div>

<div class="section">
  <h2>四、稳健性：动量强度三档对照</h2>
  <div id="chartC" class="chart chart-sm"></div>
  <div class="note">full=全动量、half=半动量、zero=零动量(即 μ=0)。<b>下跌榜</b>燃油/苹果/沪银在 three 档中始终领先；<b>上涨榜</b>集运欧线三档第一，但聚丙烯/纯苯在半动量档掉出前三，燃油因负动量在半动量档升为第二——说明上涨榜第二三名对方向假设敏感。</div>
  <table style="margin-top:14px">
    <thead><tr><th>品种</th><th class="num">近1月</th><th class="num">nu</th><th class="num">涨full</th><th class="num">涨half</th><th class="num">涨zero</th><th class="num">跌full</th><th class="num">跌half</th><th class="num">跌zero</th></tr></thead>
    <tbody>__ROBUST_ROWS__</tbody>
  </table>
</div>

<div class="section">
  <h2>五、动量与方向概率的关系</h2>
  <div id="chartD" class="chart chart-sm"></div>
  <div class="note">横轴=年化对数漂移 nu（由近1月动量推得），纵轴=概率。左移（负动量）下跌概率上升，右移（正动量）上涨概率上升；波动率越高，曲线越陡。17 个有动量数据的品种。</div>
</div>

<div class="section">
  <h2>六、完整 44 品种概率表</h2>
  <div class="tblwrap">
  <table>
    <thead><tr><th>#</th><th>品种</th><th>代码</th><th class="num">60日RV</th><th class="num">近1月</th><th class="num">触及+10%</th><th class="num">触及−10%</th></tr></thead>
    <tbody>__FULL_TABLE__</tbody>
  </table>
  </div>
  <div class="note">⚠ = 期间发生主力换月，近1月动量含跳空污染。按全动量档上涨概率排序。品种完整换月说明见 <code>data/clean/momentum.json</code>。</div>
</div>

<div class="section">
  <h2>七、方法论 / 来源 / 反向声音</h2>
  <div class="method">
    <p><b>概率</b>：GBM <code>dS/S = μdt + σdW</code>，用对数漂移 <code>nu=μ−σ²/2=ln(1+r_1m)/T_1m</code>，缩尾至年化 ±1.0。上下 barrier 首次触及概率用解析解，20 万条布朗桥 MC 验证，误差 <b>0.2pp</b>。</p>
    <p><b>为什么必须用动量</b>：用户要方向性，而 μ=0 时 P(+10%)≈P(−10%)（高波动品种尤其对称）。方向来自假设，这里唯一可追溯的客观依据是近1月真实动量。<b>这不是"市场会怎么走"的预测，而是"若最近一个月的方向延续，概率如何"的条件计算。</b></p>
  </div>
  <h3>来源与时间戳</h3>
  <div class="src"><ul class="notes">
    <li>近1月价格（11-18 / 12-18 主力连续收盘）：交易所日行情，经 agentic_search / neodata 取数；<a href="https://futures.100ppi.com/qhb/domestic/" target="_blank">生意社 12-18 主力合约表</a>交叉核对。</li>
    <li>波动率：<a href="https://zhiqishuju.com/vol/index.html" target="_blank">智期数据 60 日已实现波动率</a>，数据日期 2026-12-19。</li>
    <li>脚本 <code>scripts/directional.py</code> → <code>data/clean/directional_results.json</code>；动量 <code>data/clean/momentum.json</code>；报告 <code>scripts/build_directional_report.py</code>。全程可复现。</li>
  </ul></div>
  <h3>反向声音 / 局限</h3>
  <ul class="notes">
    <li><b>动量可能反转。</b>集运欧线近1月暴涨 44.9%、EC2701 于 1 月临近交割，若运价见顶或资金移仓，上涨逻辑会迅速失效——它是上涨榜第一，也是最大风险点。</li>
    <li><b>换月污染。</b>苹果 −18.1%  largely 来自 AP701→AP705 换月跳空（约1600元/吨），非纯价格下跌；但冷库库存 980 万吨、走货慢的基本面偏空属实，故下跌结论方向可信、幅度存疑。</li>
    <li><b>燃油双向都高。</b>上涨榜（零动量档 62.6%）与下跌榜（全动量 68.0%）都靠前，因它 σ=72% 极高——高波动品种两头概率都大，方向完全取决于动量符号，最不稳定。</li>
    <li><b>触及≠到期站上。</b>本模型算路径触及（摸到一次即算），约为到期涨跌 10% 概率的 2 倍。</li>
    <li>17 个品种有动量数据，其余 27 个 nu=0；后者 σ 均 <41%，不进任一 TOP3，不影响结论。</li>
  </ul>
</div>

<div class="disclaimer">
  <b>免责声明</b>：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。过往表现不预示未来收益。
</div>
</div>
<script>
var D = __JSDATA__;
echarts.init(document.getElementById('chartA')).setOption({
  tooltip:{trigger:'axis',axisPointer:{type:'shadow'}},
  legend:{data:['上涨+10%','同品种下跌-10%'],top:4},
  grid:{left:48,right:20,top:44,bottom:64},
  xAxis:{type:'category',data:D.catUp,axisLabel:{rotate:40,fontSize:11}},
  yAxis:{type:'value',name:'概率(%)',max:100,axisLabel:{formatter:'{value}%'}},
  series:[
    {name:'上涨+10%',type:'bar',data:D.pUp,itemStyle:{color:'#c62828'}},
    {name:'同品种下跌-10%',type:'bar',data:D.pDnOfUp,itemStyle:{color:'#a5d6a7'}}
  ]
});
echarts.init(document.getElementById('chartB')).setOption({
  tooltip:{trigger:'axis',axisPointer:{type:'shadow'}},
  legend:{data:['下跌-10%','同品种上涨+10%'],top:4},
  grid:{left:48,right:20,top:44,bottom:64},
  xAxis:{type:'category',data:D.catDn,axisLabel:{rotate:40,fontSize:11}},
  yAxis:{type:'value',name:'概率(%)',max:100,axisLabel:{formatter:'{value}%'}},
  series:[
    {name:'下跌-10%',type:'bar',data:D.pDn,itemStyle:{color:'#2e7d32'}},
    {name:'同品种上涨+10%',type:'bar',data:D.pUpOfDn,itemStyle:{color:'#ef9a9a'}}
  ]
});
echarts.init(document.getElementById('chartC')).setOption({
  tooltip:{trigger:'axis'},
  legend:{data:['上涨full','上涨half','上涨zero','下跌full','下跌half','下跌zero'],top:4},
  grid:{left:48,right:20,top:52,bottom:52},
  xAxis:{type:'category',data:D.robustNames,axisLabel:{rotate:30,fontSize:11}},
  yAxis:{type:'value',name:'概率(%)',min:30,max:80,axisLabel:{formatter:'{value}%'}},
  series:[
    {name:'上涨full',type:'bar',data:D.rUpFull,itemStyle:{color:'#c62828'}},
    {name:'上涨half',type:'bar',data:D.rUpHalf,itemStyle:{color:'#ef9a9a'}},
    {name:'上涨zero',type:'bar',data:D.rUpZero,itemStyle:{color:'#ffcdd2'}},
    {name:'下跌full',type:'bar',data:D.rDnFull,itemStyle:{color:'#2e7d32'}},
    {name:'下跌half',type:'bar',data:D.rDnHalf,itemStyle:{color:'#81c784'}},
    {name:'下跌zero',type:'bar',data:D.rDnZero,itemStyle:{color:'#c8e6c9'}}
  ]
});
echarts.init(document.getElementById('chartD')).setOption({
  tooltip:{trigger:'item',formatter:function(p){return p.data[3]+'<br/>nu='+p.data[0]+'<br/>P(+10%)='+p.data[1]+'%<br/>P(-10%)='+p.data[2]+'%';}},
  legend:{data:['P(+10%)','P(-10%)'],top:4},
  grid:{left:48,right:20,top:44,bottom:48},
  xAxis:{type:'value',name:'年化对数漂移 nu',min:-1.1,max:1.1},
  yAxis:{type:'value',name:'概率(%)',axisLabel:{formatter:'{value}%'}},
  series:[
    {name:'P(+10%)',type:'scatter',data:D.scatter.map(function(v){return [v[0],v[1],v[2],v[3]];}),symbolSize:9,itemStyle:{color:'#c62828',opacity:.75}},
    {name:'P(-10%)',type:'scatter',data:D.scatter.map(function(v){return [v[0],v[2],v[1],v[3]];}),symbolSize:9,itemStyle:{color:'#2e7d32',opacity:.75}}
  ]
});
</script>
</body>
</html>
"""

html = (html.replace("__CARDS_UP__", cards(top3_up, "up", "pup_full"))
            .replace("__CARDS_DN__", cards(top3_dn, "dn", "pdn_full"))
            .replace("__ROBUST_ROWS__", robust_rows)
            .replace("__FULL_TABLE__", full_table)
            .replace("__JSDATA__", json.dumps(JSDATA, ensure_ascii=False)))

OUT = os.path.join(BASE, "reports", "方向性-上下10%概率TOP3-20261219.html")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write(html)
print("HTML written:", OUT, "| size:", len(html))
