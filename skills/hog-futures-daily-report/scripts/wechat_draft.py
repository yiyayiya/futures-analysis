#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
wechat_draft.py — 将生猪期货日报 HTML 转为微信公众号草稿
用法: python3 wechat_draft.py <report.html>
依赖: 仅 Python 3 标准库 + 本机 Google Chrome（无头截图）
凭据: 环境变量 WECHAT_MP_APPID / WECHAT_MP_SECRET（本机 shell 配置或系统环境变量）
跨平台: Chrome/Chromium 路径自动探测，临时目录使用系统 temp

流程:
  1) 解析报告 HTML：提取标题/摘要/正文结构
  2) 为每个 ECharts 容器生成单页变体，Chrome headless 截图
  3) access_token（缓存 7000s）
  4) 正文图片: media/uploadimg（不占素材库额度）
  5) 封面图: material/add_material（需认证公众号）
  6) 组装内联样式正文 → draft/add 新建草稿
输出: JSON {"ok":true,"media_id":...} 或 {"ok":false,"error":...}
"""
import sys, os, re, json, time, subprocess, tempfile, shutil, html as htmllib
import urllib.request, urllib.parse, urllib.error
from html.parser import HTMLParser

def find_chrome():
    """跨平台探测 Chrome/Chromium 可执行文件"""
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    return None


CHROME = find_chrome()
API = "https://api.weixin.qq.com"
_TMP = tempfile.gettempdir()
TOKEN_CACHE = os.path.join(_TMP, "wx_mp_token.json")
TMPDIR = os.path.join(_TMP, "wx_figs")

# ---------- 公众号 API ----------
def get_token(appid, secret):
    if os.path.exists(TOKEN_CACHE):
        try:
            c = json.load(open(TOKEN_CACHE))
            if c.get("appid") == appid and time.time() < c.get("exp", 0):
                return c["token"]
        except Exception:
            pass
    url = f"{API}/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}"
    with urllib.request.urlopen(url, timeout=15) as r:
        d = json.loads(r.read().decode())
    if "access_token" not in d:
        raise RuntimeError(f"获取 access_token 失败: {json.dumps(d, ensure_ascii=False)}")
    json.dump({"appid": appid, "token": d["access_token"], "exp": time.time() + 7000},
              open(TOKEN_CACHE, "w"))
    return d["access_token"]

def multipart_body(field, filename, content, content_type):
    boundary = "----WorkBuddyFormBoundary7MA4YWxkTrZu0gW"
    b = boundary.encode()
    body = (f"--{b_dec}".encode()) if False else None
    parts = []
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\nContent-Type: {content_type}\r\n\r\n".encode())
    parts.append(content if isinstance(content, bytes) else content.encode())
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    return b"".join(parts), boundary

def upload_img_article(token, png_path):
    """正文图片（图文消息内图片，不占素材库额度），返回 URL"""
    content = open(png_path, "rb").read()
    body, bnd = multipart_body("media", os.path.basename(png_path), content, "image/png")
    req = urllib.request.Request(
        f"{API}/cgi-bin/media/uploadimg?access_token={token}", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={bnd}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode())
    if "url" not in d:
        raise RuntimeError(f"uploadimg 失败: {json.dumps(d, ensure_ascii=False)}")
    return d["url"]

def upload_material(token, png_path):
    """永久素材（封面），返回 media_id"""
    content = open(png_path, "rb").read()
    body, bnd = multipart_body("media", os.path.basename(png_path), content, "image/png")
    req = urllib.request.Request(
        f"{API}/cgi-bin/material/add_material?access_token={token}&type=image", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={bnd}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode())
    if "media_id" not in d:
        raise RuntimeError(f"add_material 失败: {json.dumps(d, ensure_ascii=False)}")
    return d["media_id"]

def create_draft(token, article):
    data = json.dumps({"articles": [article]}, ensure_ascii=False).encode()
    req = urllib.request.Request(
        f"{API}/cgi-bin/draft/add?access_token={token}", data=data,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode())
    if "media_id" not in d:
        raise RuntimeError(f"draft/add 失败: {json.dumps(d, ensure_ascii=False)}")
    return d["media_id"]

# ---------- 报告解析与截图 ----------
def parse_report(path):
    s = open(path, encoding="utf-8").read()
    m_title = re.search(r"<title>(.*?)</title>", s, re.S)
    title = m_title.group(1).split("|")[0].strip() if m_title else "生猪期货日报"
    m_style = re.search(r"<style>(.*?)</style>", s, re.S)
    style = m_style.group(1) if m_style else ""
    scripts = re.findall(r"<script>(.*?)</script>", s, re.S)
    chart_js = scripts[-1] if scripts else ""
    # 图表容器 id 与高度: <div id="c1" class="chart" style="height:..."></div>
    figs = []
    for m in re.finditer(r'<div id="(c\d+)" class="chart"([^>]*)></div>', s):
        fid, attrs = m.group(1), m.group(2)
        hm = re.search(r"height:\s*(\d+)px", attrs)
        figs.append({"id": fid, "h": int(hm.group(1)) if hm else 340})
    m_dg = re.search(r"免责声明：以上内容基于公开数据和量化分析[^<]+", s)
    disclaimer = m_dg.group(0) if m_dg else ""
    # 摘要: verdict 块纯文本
    m_v = re.search(r'<div class="verdict">(.*?)</div>', s, re.S)
    digest = ""
    if m_v:
        digest = re.sub(r"<[^>]+>", "", m_v.group(1))
        digest = re.sub(r"\s+", " ", digest).strip()
    return {"title": title, "style": style, "chart_js": chart_js,
            "figs": figs, "digest": digest, "disclaimer": disclaimer, "raw": s}

def make_cover(html_title, verdict_line, out_path):
    v = htmllib.escape(verdict_line[:60])
    t = htmllib.escape(html_title)
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    body{{margin:0;width:900px;height:383px;background:linear-gradient(135deg,#7a1f1f,#b45309);
    color:#fff;font-family:'PingFang SC',sans-serif;display:flex;flex-direction:column;
    justify-content:center;padding:0 60px;box-sizing:border-box}}
    .t{{font-size:44px;font-weight:700;letter-spacing:2px}}
    .s{{font-size:20px;margin-top:14px;opacity:.92}}
    .d{{font-size:16px;margin-top:26px;opacity:.7}}</style></head>
    <body><div class="t">{t}</div><div class="s">{v}</div>
    <div class="d">数据驱动 · 多空打分 · 条件化建议</div></body></html>"""
    if not CHROME:
        return False
    os.makedirs(TMPDIR, exist_ok=True)
    p = os.path.join(TMPDIR, "cover.html")
    open(p, "w", encoding="utf-8").write(page)
    subprocess.run([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-software-rasterizer",
                    f"--screenshot={out_path}", "--window-size=900,383",
                    f"file://{p}", "--virtual-time-budget=3000"],
                   capture_output=True, timeout=60)
    return os.path.exists(out_path)

def shoot_figs(rep):
    """逐图表生成单页并 Chrome 截图，返回 {id: png_path}"""
    if not CHROME:
        print("[warn] 未找到 Chrome/Chromium，跳过图表截图（正文将以纯表格呈现）", file=sys.stderr)
        return {}
    os.makedirs(TMPDIR, exist_ok=True)
    out = {}
    for f in rep["figs"]:
        fid, h = f["id"], f["h"]
        w = 820
        page = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
        <style>{rep['style']}
        body{{margin:0;padding:10px;background:#fff}}</style>
        <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
        </head><body><div id="{fid}" class="chart" style="height:{h}px"></div>
        <script>
        /* 单页只渲染一张图：全量 chart_js 里其它容器的 init(null) 会抛错中断整段脚本，
           这里把缺失容器接到一个 1px 的真实 ECharts 实例上，保证目标图正常渲染。 */
        (function(){{
          if (typeof echarts === 'undefined') return;
          var _init = echarts.init;
          echarts.init = function(dom){{
            if (dom) return _init.apply(echarts, arguments);
            var d = document.createElement('div');
            d.style.cssText = 'width:1px;height:1px;position:absolute;left:-9999px;';
            document.body.appendChild(d);
            return _init.call(echarts, d);
          }};
        }})();
        </script>
        <script>{rep['chart_js']}</script></body></html>"""
        p = os.path.join(TMPDIR, f"{fid}.html")
        png = os.path.join(TMPDIR, f"{fid}.png")
        open(p, "w", encoding="utf-8").write(page)
        subprocess.run([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-software-rasterizer",
                        f"--screenshot={png}", f"--window-size={w},{h+20}",
                        f"file://{p}", "--virtual-time-budget=9000"],
                       capture_output=True, timeout=90)
        if os.path.exists(png) and os.path.getsize(png) > 5000:
            out[fid] = png
    return out

# ---------- 正文转换（内联样式） ----------
STYLE_MAP = {
    "header": "background:#fdf6ec;border:1px solid #e3e8ee;border-radius:8px;padding:14px;margin-bottom:12px;",
    "verdict": "background:#fff7ed;border-left:4px solid #b45309;padding:10px 12px;font-size:14px;border-radius:6px;margin-top:10px;line-height:1.7;",
    "section": "border:1px solid #e3e8ee;border-radius:8px;padding:12px;margin-bottom:12px;background:#fff;",
    "note": "background:#f2f6fa;border-radius:6px;padding:8px 10px;font-size:12px;color:#5b6b7a;margin:8px 0;line-height:1.6;",
    "warn": "background:#fdf3f3;border-left:4px solid #d92b2b;border-radius:4px;padding:8px 10px;font-size:12px;margin:8px 0;line-height:1.6;",
    "disc": "background:#1f2933;color:#c8d2dc;border-radius:8px;padding:12px;font-size:12px;line-height:1.7;",
    "meta": "color:#5b6b7a;font-size:12px;margin-top:6px;",
    "badge": "display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;margin-right:6px;",
    "b-bull": "background:#fdeaea;color:#d92b2b;",
    "b-info": "background:#eaf2fb;color:#1d6fb8;",
    "u": "color:#d92b2b;font-weight:600;",
    "d": "color:#1e8f4e;font-weight:600;",
    "n": "color:#5b6b7a;",
    "src": "font-size:11px;color:#5b6b7a;",
    "l": "text-align:left;",
    "kpi": "margin:10px 0;",
    "k": "display:inline-block;min-width:41%;background:#fff;border:1px solid #e3e8ee;border-radius:6px;padding:8px;margin:2px;text-align:center;vertical-align:top;",
    "v": "font-size:17px;font-weight:700;",
    "t": "font-size:11px;color:#5b6b7a;",
    "lvl-p": "color:#d92b2b;font-weight:600;",
    "lvl-s": "color:#1d6fb8;font-weight:600;",
    "cond": "font-size:12px;",
    "chart": "",
}
SKIP_CLASSES = {"toggle", "hide"}

class ToWeChat(HTMLParser):
    """重建 HTML：内联样式、去 script/toggle、图表容器替换为 img"""
    def __init__(self, fig_urls, base_path):
        super().__init__()
        self.out = []
        self.fig_urls = fig_urls
        self.depth = 0          # skip 嵌套深度
        self.skip_all = 0
        self.fig_order = iter(sorted(fig_urls.keys(), key=lambda x: int(x[1:])))
        self.last_chart_id = None

    def inline(self, attrs):
        cls, style = "", ""
        for k, v in attrs:
            if k == "class":
                cls = v or ""
            elif k == "style":
                style = v or ""
        css = ""
        for c in cls.split():
            if c in SKIP_CLASSES:
                return None  # 整块跳过
            css += STYLE_MAP.get(c, "")
        return css + style

    def handle_starttag(self, tag, attrs):
        if self.skip_all:
            self.depth += 1
            return
        if tag in ("script", "style", "button"):
            self.skip_all = 1
            return
        d = dict(attrs)
        if tag == "div" and "chart" in (d.get("class") or ""):
            fid = d.get("id")
            url = self.fig_urls.get(fid)
            if url:
                self.out.append(f'<p style="text-align:center;margin:6px 0;"><img src="{url}" style="max-width:100%;border-radius:6px;"></p>')
            return
        css = self.inline(attrs)
        a = f' style="{css}"' if css else ""
        self.out.append(f"<{tag}{a}>")

    def handle_endtag(self, tag):
        if self.skip_all:
            if tag in ("script", "style", "button") and self.depth == 0:
                self.skip_all = 0
            else:
                self.depth = max(0, self.depth - 1)
            return
        if tag in ("script", "style", "button", "br", "img", "meta", "link", "input"):
            return
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip_all and data.strip():
            self.out.append(htmllib.escape(data).replace("\n", " "))

def build_content(rep, fig_urls):
    body = rep["raw"]
    body = re.sub(r"<script src=[^>]*></script>", "", body)
    # 展开 hide 的表格（图/表切换中默认藏起来的表格视图，正文里一并呈现）
    body = body.replace('class="hide"', 'class=""')
    m = re.search(r"<body>(.*)</body>", body, re.S)
    inner = m.group(1) if m else body
    p = ToWeChat(fig_urls, None)
    p.feed(inner)
    content = "".join(p.out)
    # 免责声明兜底（若被转换丢失则重新追加）
    if "免责声明" not in content and rep["disclaimer"]:
        content += f'<p style="background:#1f2933;color:#c8d2dc;border-radius:8px;padding:12px;font-size:12px;">{rep["disclaimer"]}</p>'
    return content

# ---------- 主流程 ----------
def main():
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "用法: wechat_draft.py <report.html>"}, ensure_ascii=False))
        sys.exit(1)
    report_path = sys.argv[1]
    appid = os.environ.get("WECHAT_MP_APPID", "")
    secret = os.environ.get("WECHAT_MP_SECRET", "")
    dry = "--dry-run" in sys.argv
    rep = parse_report(report_path)
    print(f"[1/6] 解析报告: {rep['title']}，图表 {len(rep['figs'])} 张", file=sys.stderr)

    figs = shoot_figs(rep)
    print(f"[2/6] Chrome 截图完成: {len(figs)}/{len(rep['figs'])}", file=sys.stderr)
    if len(figs) < len(rep["figs"]):
        missing = [f["id"] for f in rep["figs"] if f["id"] not in figs]
        print(f"      缺失图表: {missing}（将以纯表格呈现）", file=sys.stderr)

    cover_png = os.path.join(TMPDIR, "cover.png")
    ok_cover = make_cover(rep["title"], rep["digest"] or "生猪期货收盘分析", cover_png)
    if not ok_cover:
        print("      封面生成失败，改用第一张图表作封面", file=sys.stderr)
        first = sorted(figs.values())
        if first:
            cover_png = first[0]

    if dry or not appid or not secret:
        fig_urls = {k: f"file://{v}" for k, v in figs.items()}
        content = build_content(rep, fig_urls)
        out_html = report_path.replace(".html", "-公众号版.html")
        open(out_html, "w", encoding="utf-8").write(
            f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{rep["title"]}</title></head><body style="max-width:677px;margin:0 auto;padding:12px;">{content}</body></html>')
        print(json.dumps({"ok": True, "dry_run": True, "content_preview_html": out_html,
                          "figs_shot": len(figs), "title": rep["title"],
                          "digest": rep["digest"][:80]}, ensure_ascii=False))
        return

    print("[3/6] 获取 access_token ...", file=sys.stderr)
    token = get_token(appid, secret)

    print("[4/6] 上传正文图片 ...", file=sys.stderr)
    fig_urls = {}
    for fid, png in figs.items():
        fig_urls[fid] = upload_img_article(token, png)
        print(f"      {fid} -> {fig_urls[fid][:60]}...", file=sys.stderr)

    print("[5/6] 上传封面素材 ...", file=sys.stderr)
    thumb_id = upload_material(token, cover_png)

    content = build_content(rep, fig_urls)
    print("[6/6] 新建草稿 ...", file=sys.stderr)
    article = {
        "title": rep["title"][:64],
        "author": "",
        "digest": rep["digest"][:120],
        "content": content,
        "thumb_media_id": thumb_id,
        "need_open_comment": 0,
        "only_fans_can_comment": 0,
    }
    media_id = create_draft(token, article)
    print(json.dumps({"ok": True, "media_id": media_id,
                      "title": article["title"], "figs": len(fig_urls)}, ensure_ascii=False))

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)
