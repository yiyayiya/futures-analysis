#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""由 data/clean/sell_timing.json 注入数据生成 HTML 报告，避免手敲误差"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(BASE, "data", "clean", "sell_timing.json"), encoding="utf-8") as f:
    D = json.load(f)

meta = D["meta"]
S0 = meta["S0"]


def scen_row(code, drift, vol):
    for r in D["matrix"][code]["scenarios"]:
        if r["drift"] == drift and r["vol"] == vol:
            return r
    raise KeyError((code, drift, vol))


# 基准情景汇总（用于首屏结论卡）
base = {
    c: scen_row(c, "基准_温和修复", "基准波") for c in ("LH2705", "LH2707")
}
neutral = {c: scen_row(c, "中性_无方向", "基准波") for c in ("LH2705", "LH2707")}
bear = {c: scen_row(c, "偏空_磨底", "基准波") for c in ("LH2705", "LH2707")}

# 情景矩阵表数据
matrix_rows = []
for c in ("LH2705", "LH2707"):
    for dk in ("偏空_磨底", "中性_无方向", "基准_温和修复"):
        for vk in ("低波", "基准波", "高波"):
            r = scen_row(c, dk, vk)
            matrix_rows.append(
                "<tr>" + "".join([
                    f"<td>{c}</td>", f"<td>{dk}</td>",
                    f"<td>{r['mu']:+.3f}</td>", f"<td>{r['sigma']:.2f}</td>",
                    f"<td class='num red'>{r['touch_up_analytic_pct']:.1f}%</td>",
                    f"<td class='num green'>{r['touch_down_analytic_pct']:.1f}%</td>",
                    f"<td class='num red'>{r['first_up_pct']:.1f}%</td>",
                    f"<td class='num green'>{r['first_down_pct']:.1f}%</td>",
                ]) + "</tr>"
            )
matrix_html = "\n".join(matrix_rows)

# 时间演化图数据（基准情景）
horizon = D["horizon"]
months = [f"{r['months']}月" for r in horizon["LH2705"]["rows"]]


def series_vals(code, key):
    return [r[key] for r in horizon[code]["rows"]]


def jsarr(x):
    return json.dumps(x, ensure_ascii=False)


# 价位表
def lvl(code, pct):
    return round(S0[code] * (1 + pct))


price_rows = []
for c in ("LH2705", "LH2707"):
    price_rows.append(
        "<tr>" + "".join([
            f"<td><b>{c}</b></td>",
            f"<td class='num'>{S0[c]:.0f}</td>",
            f"<td class='num red'>{lvl(c,0.05)} (+5%)</td>",
            f"<td class='num red'>{lvl(c,0.03)} (+3%)</td>",
            f"<td class='num red'>{lvl(c,0.02)} (+2%)</td>",
            f"<td class='num green'>{lvl(c,-0.03)} (-3% 止损)</td>",
        ]) + "</tr>"
    )
price_html = "\n".join(price_rows)

html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>生猪 2705 / 2707 卖出时机与 +5% / -3% 概率分析</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
:root{{--red:#c0392b;--green:#1e8449;--ink:#1f2733;--muted:#5b6675;--line:#e3e8ee;--bg:#f6f8fa;--card:#fff;--accent:#2c5aa0;}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;font-size:14px;line-height:1.65}}
.wrap{{max-width:1040px;margin:0 auto;padding:24px 18px 60px}}
h1{{font-size:22px;margin:0 0 6px;font-weight:600}}
h2{{font-size:17px;margin:30px 0 12px;padding-left:10px;border-left:4px solid var(--accent);font-weight:600}}
h3{{font-size:14px;margin:18px 0 8px;color:var(--accent);font-weight:600}}
.sub{{color:var(--muted);font-size:12px;margin-bottom:18px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:12px 0}}
.tldr{{border-left:4px solid var(--accent);background:#fbfcfe}}
.tldr b{{color:var(--accent)}}
.warn{{border-left:4px solid var(--red);background:#fff8f7}}
.warn b{{color:var(--red)}}
.kpi{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:14px 0}}
.kpi div{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}}
.kpi .lab{{font-size:12px;color:var(--muted)}}
.kpi .val{{font-size:26px;font-weight:600;margin:4px 0}}
.kpi .fn{{font-size:11px;color:var(--muted)}}
.red{{color:var(--red)}} .green{{color:var(--green)}}
table{{width:100%;border-collapse:collapse;font-size:13px;margin:10px 0}}
th,td{{border-bottom:1px solid var(--line);padding:8px 10px;text-align:left}}
th{{background:#eef2f7;color:#33465e;font-weight:600;white-space:nowrap}}
td.num{{text-align:right;font-variant-numeric:tabular-nums}}
tr:hover td{{background:#fafbfd}}
.chart{{width:100%;height:340px}}
.note{{font-size:12px;color:var(--muted);margin-top:6px}}
ul{{margin:8px 0;padding-left:20px}} li{{margin:6px 0}}
.disc{{background:#f0f2f5;border:1px solid var(--line);border-radius:8px;padding:14px 16px;font-size:12px;color:var(--muted);margin-top:26px}}
.tag{{display:inline-block;background:#eef2f7;border-radius:4px;padding:1px 6px;font-size:11px;color:#33465e;margin-right:4px}}
</style>
</head>
<body>
<div class="wrap">
<h1>生猪 LH2705 / LH2707：5 个月内卖出时机与 +5% / −3% 概率</h1>
<div class="sub">分析基准日 2026-12-26 ｜ 基准价取上周五（2026-12-25）大商所结算价 ｜ 窗口 2026-12-26 至 2027-05-26（5 个月，T={meta['T_years']} 年）｜ 涨=红、跌=绿</div>

<div class="card tldr">
<b>核心结论（先看）</b><br>
1. 只看「5 个月内摸到 +5%」：基准情景下 <b class="red">LH2705 = {base['LH2705']['touch_up_analytic_pct']:.1f}%</b>、<b class="red">LH2707 = {base['LH2707']['touch_up_analytic_pct']:.1f}%</b>（中性无方向约 {neutral['LH2705']['touch_up_analytic_pct']:.1f}% / {neutral['LH2707']['touch_up_analytic_pct']:.1f}%）。<br>
2. <b>但你只能承受 −3% 下跌，这与「等 +5% 再卖」存在结构性冲突</b>：5 个月内摸到 −3% 的概率同样高达 {base['LH2705']['touch_down_analytic_pct']:.1f}% / {base['LH2707']['touch_down_analytic_pct']:.1f}%；若同时挂 +5% 止盈与 −3% 止损，<b class="green">先被 −3% 打掉的概率约 {base['LH2705']['first_down_pct']:.1f}% / {base['LH2707']['first_down_pct']:.1f}%，先到 +5% 仅 {base['LH2705']['first_up_pct']:.1f}% / {base['LH2707']['first_up_pct']:.1f}%</b>。<br>
3. <b>建议：不要死等 +5%，改为「−3% 硬止损 + 反弹分批止盈」</b>——1 月春节前反弹窗口先减 50%，+2%~+3% 继续减；2705 优先出，2707 可相对多留至 Q2，均须在 5 个月内清空以收回资金。
</div>

<div class="kpi">
<div><div class="lab">LH2705 上周五结算价</div><div class="val">{S0['LH2705']:.0f}</div><div class="fn">+5%={lvl('LH2705',0.05)} ｜ −3%={lvl('LH2705',-0.03)}</div></div>
<div><div class="lab">LH2707 上周五结算价</div><div class="val">{S0['LH2707']:.0f}</div><div class="fn">+5%={lvl('LH2707',0.05)} ｜ −3%={lvl('LH2707',-0.03)}</div></div>
<div><div class="lab">基准：先到 +5% 概率</div><div class="val red">{base['LH2705']['first_up_pct']:.1f}% / {base['LH2707']['first_up_pct']:.1f}%</div><div class="fn">LH2705 / LH2707</div></div>
<div><div class="lab">基准：先到 −3% 概率</div><div class="val green">{base['LH2705']['first_down_pct']:.1f}% / {base['LH2707']['first_down_pct']:.1f}%</div><div class="fn">LH2705 / LH2707</div></div>
</div>

<h2>一、基础信息与口径</h2>
<div class="card">
<table>
<tr><th>项目</th><th>取值</th><th>来源 / 说明</th></tr>
<tr><td>基准价 S0</td><td>LH2705 = {S0['LH2705']:.0f}；LH2707 = {S0['LH2707']:.0f} 元/吨</td><td>大商所 2026-12-25 结算价；生意社 / 新浪财经 / 东方财富 / neodata 多源一致</td></tr>
<tr><td>上 barrier（止盈目标）</td><td>S0 × 1.05 = {lvl('LH2705',0.05)} / {lvl('LH2707',0.05)}</td><td>用户诉求：比上周五结算价上涨 5%</td></tr>
<tr><td>下 barrier（止损底线）</td><td>S0 × 0.97 = {lvl('LH2705',-0.03)} / {lvl('LH2707',-0.03)}</td><td>用户约束：最多承受期货价格下跌 3%</td></tr>
<tr><td>窗口</td><td>2026-12-26 → 2027-05-26，T = {meta['T_years']} 年（约 105 交易日）</td><td>5 个月；LH2705 最后交易日为 2027 年 5 月倒数第 4 个交易日</td></tr>
<tr><td>波动率 σ（年化）</td><td>LH2705 = 0.27；LH2707 = 0.25（基准）；敏感性 0.22 / 0.35</td><td>近 20 个交易日结算价收益率标准差 × √252（2026-12-08~12-25）；工作区基准波 28%、期权隐波 37.5% 作参照</td></tr>
<tr><td>漂移 μ（年化）</td><td>偏空 −0.10 / 中性 0 / 基准 +{meta['drift_base']['LH2705']:.3f}（2705）、+{meta['drift_base']['LH2707']:.3f}（2707）</td><td>基准沿用工作区 inputs.json 现货中枢映射（2705 锚 10.2、2707 锚 11.3 元/公斤，Q2 弱修复）</td></tr>
<tr><td>方法</td><td>单 barrier 解析解（GBM 反射原理）＋ 双 barrier 蒙特卡洛 20 万条（Brownian bridge 步内穿越修正 + 每日 4 子步）</td><td>脚本 <code>scripts/sell_timing.py</code>，数据 <code>data/clean/sell_timing.json</code></td></tr>
</table>
<div class="note">前提：按「首次触及（摸到一次即算）」口径；默认以「上周五结算价」为 +5% / −3% 的共同基准（若你的实际持仓成本不同，需按成本价平移两条 barrier）。下节另附杠杆口径提醒。</div>
</div>

<div class="card warn">
<b>⚠ 必须先确认的一个风险口径</b>：你说「最多承受期货价格下跌 3% 的亏损」。若指的是<b>期货价格</b>下跌 3%，大商所 LH2705 保证金已提至 10%，则对应<b>账户权益约 −30%</b>（3% ÷ 10% 保证金）。若你本意是「账户资金最多亏 3%」，则对应价格仅约 −0.3%，在年化 25%~27% 波动率下 5 个月内几乎必被扫损、策略不可行。<b>本报告按「价格 −3%」建模</b>，请确认这与你的真实承受口径一致。
</div>

<h2>二、为什么「摸到 +5%」的概率高，却不等于「能赚到 +5%」</h2>
<div class="card">
<p>5 个月 + 25%~27% 年化波动率，意味着价格在这段时间内的典型振幅远大于 5%，所以「某一天摸到 +5%」的概率很高（约 81%~85%）。<b>但 −3% 更近、同样容易被摸到（约 80%~81%）</b>。真正决定你能否落袋 +5% 的，是<b>两条线谁先到</b>——这才是与「−3% 最大亏损」约束直接相关的胜率。</p>
<div id="chart_h" class="chart"></div>
<div class="note">图 1：基准情景下随持有时长变化的概率（LH2705）。红=向上（+5%），绿=向下（−3%）。实线为「首次触及」，虚线为「竞速中先到该侧」；两条「先到」曲线之和约 100%，说明 5 个月内几乎必然先破其中一条。</div>
</div>

<h2>三、全情景概率矩阵</h2>
<div class="card">
<table>
<tr><th>合约</th><th>漂移情景</th><th>μ</th><th>σ</th><th>触及+5%</th><th>触及−3%</th><th>先到+5%</th><th>先到−3%</th></tr>
{matrix_html}
</table>
<div class="note">来源：本报告模型测算（scripts/sell_timing.py），基准价取大商所 2026-12-25 结算价。「触及」为单侧首次触及解析解；「先到」为双 barrier 竞速蒙特卡洛（20 万条）。全情景下「均未触及」接近 0%。</div>
</div>

<div class="card">
<div id="chart_s" class="chart"></div>
<div class="note">图 2：三档漂移（基准波）下先到 +5% 与先到 −3% 的竞速概率对比。即便在最乐观的「基准温和修复」情景，先到 −3% 仍略占优（约 58%~59%）。</div>
</div>

<h2>四、期望值与反向声音</h2>
<div class="card">
<p>若机械地「+5% 止盈 / −3% 止损」全程挂单，按先到概率估算期望收益（未计手续费与滑点）：</p>
<ul>
<li>基准情景 LH2705：{base['LH2705']['first_up_pct']:.1f}%×(+5%) + {base['LH2705']['first_down_pct']:.1f}%×(−3%) ≈ <b>+{(base['LH2705']['first_up_pct']*0.05 - base['LH2705']['first_down_pct']*0.03):.2f}%</b>；LH2707 ≈ <b>+{(base['LH2707']['first_up_pct']*0.05 - base['LH2707']['first_down_pct']*0.03):.2f}%</b></li>
<li>中性无方向：≈ <b>0.0%</b>（对称性打平）；偏空磨底：≈ <b>−0.2%</b>（略负）</li>
</ul>
<p><b>反向声音</b>：这是一个期望近乎打平、但路径风险极大的博弈——不是「大概率赚 5%」，而是「约四成先赚 5%、约六成先亏 3%」。基本面也不支持死等：上一份分析已确认 <b>2027 年 1 月是本轮最后供应高峰</b>（集团 1 月出栏计划环比 &gt;10%、12 月猪源递延、大猪/二育/冻品高库存），节后 2–3 月需求真空，Q1 磨底、Q2 才验证去化。近月 2705 面对的是节后淡季与二次探底压力，越往后扛、穿越 −3% 的累计概率越高。</p>
</div>

<h2>五、卖出建议（可执行）</h2>
<div class="card">
<h3>关键价位（按上周五结算价，元/吨）</h3>
<table>
<tr><th>合约</th><th>基准 S0</th><th>+5% 目标</th><th>+3% 减仓</th><th>+2% 减仓</th><th>−3% 硬止损</th></tr>
{price_html}
</table>
<div class="note">若你的持仓成本 ≠ 上周五结算价，请把止损/止盈线按「成本价 × (1±对应幅度)」重算，并核对当前浮盈亏。</div>

<h3>操作节奏</h3>
<ul>
<li><b>① 先设 −3% 硬止损（{lvl('LH2705',-0.03)} / {lvl('LH2707',-0.03)}）</b>：这是不可突破的底线，触发即无条件离场，不扛单、不加仓摊平。这是满足「最多亏 3%」的唯一确定性手段——概率模型无法替你控制尾部风险，止损单可以。</li>
<li><b>② 放弃「全仓死等 +5%」，改分批止盈</b>：在 −3% 约束下全仓博 +5% 的胜率仅 {base['LH2705']['first_up_pct']:.0f}%~{base['LH2707']['first_up_pct']:.0f}%。建议反弹到 <b>+2%~+3%</b>（2705：{lvl('LH2705',0.02)}~{lvl('LH2705',0.03)}；2707：{lvl('LH2707',0.02)}~{lvl('LH2707',0.03)}）先减 50%，把「必须涨到 +5% 才能全身而退」的依赖降下来。</li>
<li><b>③ 时间上抓 1 月节前反弹窗口，不把卖出压到 Q2</b>：1 月虽是供应高峰，但春节前备货与腌腊常带来阶段性脉冲反弹（12 月下旬–1 月中下旬）；节后 2–3 月需求真空、二次探底风险更高。若 1 月出现反弹，优先兑现 50% 以上；剩余仓位随反弹分批了结，<b>最迟 4 月底前清空 2705、5 月底前清空 2707</b>，确保 5 个月内收回资金并规避交割月流动性下降。</li>
<li><b>④ 合约差异化</b>：2705 对应 2027 年 4–5 月（弱修复、离供应高峰与节后淡季近）→ <b>先出、少留</b>；2707 对应 6–7 月（去化兑现逻辑更强、波动率略低、机构看 Q2 后修复）→ 可相对多留，但仍须带 −3% 止损并分批止盈。</li>
<li><b>⑤ 若一定要博 +5%</b>：只用不超过 1/3 的仓位挂 +5% 止盈单去博，其余 2/3 按上述节奏在 +2%~+3% 或 1 月反弹中走掉，全程带 −3% 止损。这样即使被扫损，整体亏损也被控制在可承受范围。</li>
</ul>
</div>

<h2>六、来源与时效</h2>
<div class="card note">
行情：大商所 2026-12-25 日结算价，经生意社（100ppi）、新浪财经、东方财富、neodata 多源交叉核对一致；波动率由 2026-12-08~12-25 结算价序列自算（非隐含波动率）；基本面供应节奏引用中信证券（2026-12-14）、开源证券（2026-12-22）、卓创资讯、涌益咨询、上海钢联、国家统计局（2026-10-20）等公开数据，均截至 2026 年 12 月下旬。<br>
模型：GBM 首次触及解析解 + 20 万条蒙特卡洛（Brownian bridge 修正），脚本 <code>scripts/sell_timing.py</code>，参数与结果 <code>data/clean/inputs.json</code>、<code>data/clean/sell_timing.json</code>。所有概率为基于历史波动率与假设漂移的情景测算，非确定值。
</div>

<div class="disc">
<b>免责声明</b>：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。过往表现不预示未来收益。期货为杠杆交易，价格波动可能导致超过本金的损失，请务必核实保证金与止损设置。
</div>
</div>

<script>
var months = {jsarr(months)};
echarts.init(document.getElementById('chart_h')).setOption({{
  tooltip: {{ trigger: 'axis' }},
  legend: {{ data: ['触及+5%', '先到+5%', '触及-3%', '先到-3%'] }},
  xAxis: {{ type: 'category', data: months }},
  yAxis: {{ type: 'value', name: '概率(%)', max: 100, min: 0 }},
  series: [
    {{ name: '触及+5%', type: 'line', data: {jsarr(series_vals('LH2705','touch_up_analytic_pct'))}, lineStyle: {{ color: '#c0392b', width: 2.5 }}, itemStyle: {{ color: '#c0392b' }} }},
    {{ name: '先到+5%', type: 'line', data: {jsarr(series_vals('LH2705','first_up_pct'))}, lineStyle: {{ color: '#e8836b', type: 'dashed', width: 2 }}, itemStyle: {{ color: '#e8836b' }} }},
    {{ name: '触及-3%', type: 'line', data: {jsarr(series_vals('LH2705','touch_down_analytic_pct'))}, lineStyle: {{ color: '#1e8449', width: 2.5 }}, itemStyle: {{ color: '#1e8449' }} }},
    {{ name: '先到-3%', type: 'line', data: {jsarr(series_vals('LH2705','first_down_pct'))}, lineStyle: {{ color: '#5bb981', type: 'dashed', width: 2 }}, itemStyle: {{ color: '#5bb981' }} }}
  ]
}});
echarts.init(document.getElementById('chart_s')).setOption({{
  tooltip: {{ trigger: 'axis' }},
  legend: {{ data: ['先到+5%(2705)', '先到-3%(2705)', '先到+5%(2707)', '先到-3%(2707)'] }},
  xAxis: {{ type: 'category', data: ['偏空磨底', '中性无方向', '基准温和修复'] }},
  yAxis: {{ type: 'value', name: '概率(%)', max: 100, min: 0 }},
  series: [
    {{ name: '先到+5%(2705)', type: 'bar', data: [{bear['LH2705']['first_up_pct']}, {neutral['LH2705']['first_up_pct']}, {base['LH2705']['first_up_pct']}], itemStyle: {{ color: '#c0392b' }} }},
    {{ name: '先到-3%(2705)', type: 'bar', data: [{bear['LH2705']['first_down_pct']}, {neutral['LH2705']['first_down_pct']}, {base['LH2705']['first_down_pct']}], itemStyle: {{ color: '#1e8449' }} }},
    {{ name: '先到+5%(2707)', type: 'bar', data: [{bear['LH2707']['first_up_pct']}, {neutral['LH2707']['first_up_pct']}, {base['LH2707']['first_up_pct']}], itemStyle: {{ color: '#e8836b' }} }},
    {{ name: '先到-3%(2707)', type: 'bar', data: [{bear['LH2707']['first_down_pct']}, {neutral['LH2707']['first_down_pct']}, {base['LH2707']['first_down_pct']}], itemStyle: {{ color: '#5bb981' }} }}
  ]
}});
</script>
</body>
</html>
"""

out = os.path.join(BASE, "reports", "LH2705-2707-卖出时机与5%-3%概率-20261226.html")
with open(out, "w", encoding="utf-8") as f:
    f.write(html)

# 抽出内联 JS 供 node --check
import re
m = re.search(r"<script>(.*?)</script>", html, re.S)
with open("/tmp/_sell_timing_check.js", "w", encoding="utf-8") as f:
    f.write(m.group(1))
print("报告已写入:", out)
print("JS 校验片段:", "/tmp/_sell_timing_check.js")
