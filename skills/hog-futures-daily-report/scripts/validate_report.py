#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_report.py — 生猪期货日报 HTML 交付前校验（零第三方依赖）

用法: python3 validate_report.py <report.html>

检查项:
  1) 抽取内联 <script>（忽略带 src 的 CDN）→ node --check
  2) ECharts/document 桩执行所有 setOption，查 NaN / undefined / Infinity
  3) 图表容器 id 与 echarts.init 调用集合一致
  4) 必备章节关键词、免责声明逐字比对
  5) 10 类标签开闭平衡
输出每项 PASS/FAIL/SKIP，任一 FAIL 则退出码 1。
"""
import sys, os, re, json, subprocess, tempfile

DISCLAIMER = ("免责声明：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。"
              "市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和"
              "投资目标独立判断，必要时咨询持牌专业机构。过往表现不预示未来收益。")
REQUIRED = {
    "多空意愿判断": ["多空", "四象限"],
    "多空打分表": ["打分", "权重", "综合"],
    "关键价位": ["压力", "支撑"],
    "条件化交易建议": ["若", "风险提示"],
    "数据来源与时点": ["一手", "二手", "来源"],
    "免责声明": ["免责声明"],
    "反向声音": ["反向声音"],
}
STUB = r"""
var calls = 0, issues = [];
function deepScan(v, path, seen, depth){
  seen = seen || new WeakSet(); depth = depth || 0;
  if (depth > 40) return;
  if (v && typeof v === 'object') { if (seen.has(v)) return; seen.add(v); }
  if (typeof v === 'number' && (!isFinite(v) || isNaN(v))) issues.push('NaN/Inf at ' + path);
  if (typeof v === 'undefined') issues.push('undefined at ' + path);
  if (v && typeof v === 'object') Object.keys(v).forEach(function(k){ deepScan(v[k], path + '.' + k, seen, depth+1); });
  if (Array.isArray(v)) v.forEach(function(x,i){ deepScan(x, path + '[' + i + ']', seen, depth+1); });
}
global.echarts = { init: function(){ return { setOption: function(o){ calls++; deepScan(o, 'opt'+calls); } }; } };
global.document = { getElementById: function(id){ return {id:id}; } };
try { eval(require('fs').readFileSync(process.argv[process.argv.length-1], 'utf-8')); }
catch(e) { console.log(JSON.stringify({ok:false, error:e.message})); process.exit(2); }
console.log(JSON.stringify({ok:true, calls:calls, issues:issues}));
"""


def node_available():
    try:
        subprocess.run(["node", "--version"], capture_output=True, timeout=10)
        return True
    except Exception:
        return False


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "用法: validate_report.py <report.html>"}, ensure_ascii=False))
        sys.exit(1)
    path = sys.argv[1]
    if not os.path.exists(path):
        print(json.dumps({"ok": False, "error": "文件不存在: " + path}, ensure_ascii=False))
        sys.exit(1)
    html = open(path, "r", encoding="utf-8").read()
    results, failures = [], []

    def rec(name, ok, detail, status=None):
        st = status or ("PASS" if ok else "FAIL")
        results.append({"item": name, "status": st, "detail": detail})
        if st == "FAIL":
            failures.append(name + ": " + detail)

    # 1/2 内联 JS
    scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S)
    js = "\n".join(scripts)
    rec("内联script块数量", len(scripts) >= 1, "找到 %d 块" % len(scripts))
    if not node_available():
        rec("node --check", False, "未找到 node，需人工逐个 setOption 核对括号", status="SKIP")
        rec("setOption 桩测试", False, "无 node，跳过", status="SKIP")
    else:
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write(js); js_path = f.name
        p = subprocess.run(["node", "--check", js_path], capture_output=True, text=True, timeout=30)
        rec("node --check", p.returncode == 0, (p.stderr or "语法 OK").strip()[:400])
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write(STUB); stub_path = f.name
        p2 = subprocess.run(["node", stub_path, js_path], capture_output=True, text=True, timeout=30)
        try:
            stub = json.loads(p2.stdout.strip().splitlines()[-1])
        except Exception:
            stub = {"ok": False, "error": (p2.stdout + p2.stderr)[:400]}
        rec("setOption 桩测试", bool(stub.get("ok")) and not stub.get("issues"),
            "%s 次调用；问题: %s" % (stub.get("calls", "?"), stub.get("issues") or stub.get("error", "无")),
            status="PASS" if stub.get("ok") and not stub.get("issues") else "FAIL")
        for f in (js_path, stub_path):
            try: os.unlink(f)
            except OSError: pass

    # 3 容器 id 与 init 集合
    ids = set(re.findall(r'id="(c\d+)"', html))
    inits = set(re.findall(r"getElementById\(['\"](c\d+)['\"]\)", js))
    rec("图表容器 id 与 init 一致", ids == inits and len(ids) > 0,
        "容器 %s / init %s" % (sorted(ids), sorted(inits)))

    # 4 必备章节与免责声明
    missing = [k for k, kws in REQUIRED.items() if not all(w in html for w in kws)]
    rec("必备章节关键词", not missing, "缺失: %s" % (missing or "无"))
    rec("免责声明逐字比对", DISCLAIMER in html,
        "逐字一致" if DISCLAIMER in html else "文案被改写或缺失，必须恢复固定文案")

    # 5 标签平衡
    imbalances = []
    for tag in ("div", "table", "tr", "td", "th", "ul", "li", "script", "style", "p"):
        o = len(re.findall(r"<%s[\s>]" % tag, html))
        c = len(re.findall(r"</%s>" % tag, html))
        if o != c:
            imbalances.append("<%s> %d/%d" % (tag, o, c))
    rec("标签开闭平衡", not imbalances, "; ".join(imbalances) or "10 类标签全部平衡")

    # 6 明显数据占位符残留
    placeholders = [w for w in ("TODO", "YOUR_APPID", "wx你的AppID", "undefined%", "NaN%") if w in html]
    rec("占位符/密钥残留", not placeholders, ", ".join(placeholders) or "无")

    out = {"ok": not failures, "file": path, "results": results, "failures": failures}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    sys.exit(0 if out["ok"] else 1)


if __name__ == "__main__":
    main()
