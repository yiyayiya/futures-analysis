# 换机安装、凭据配置与 18:00 自动化

## 1. 在另一台电脑安装技能

技能包是一个 `.skill` 文件（本质是 zip，内含 `hog-futures-daily-report/` 目录）。

1. 把 `.skill` 文件拷到新电脑（U 盘、网盘、外置盘均可）。
2. 解压到用户级技能目录：
   - macOS / Linux：`~/.workbuddy/skills/`
   - Windows：`%USERPROFILE%\.workbuddy\skills\`
   
   解压后应为 `~/.workbuddy/skills/hog-futures-daily-report/SKILL.md`。也可直接复制整个 `hog-futures-daily-report` 文件夹。
3. 重启 WorkBuddy（或重新加载技能列表），在技能管理里确认 `hog-futures-daily-report` 已启用。
4. 冒烟测试（应输出 JSON 且数据日期为今天）：
   ```bash
   python3 ~/.workbuddy/skills/hog-futures-daily-report/scripts/fetch_quotes.py --pretty
   ```
   换机后不要沿用任何绝对路径；报告默认落在当前工作目录，或设置 `HOG_REPORT_DIR`。

**依赖检查**

| 依赖 | 用途 | 缺失时 |
|---|---|---|
| Python 3（标准库） | 取数、校验、发布 | 必须 |
| Node.js | 内联 JS `node --check` | 缺失则人工逐图核对括号，报告中注明 |
| Chrome / Chromium | 公众号图表截图 | 仅影响公众号发布，主报告不受影响；脚本自动探测路径 |
| 网络 | 行情接口、ECharts CDN、公众号 API | 必须 |

平台差异：脚本自动探测 Chrome（macOS `/Applications/Google Chrome.app/...`、Linux `google-chrome`/`chromium`、Windows 常见安装路径与 `PATH`）；临时目录用系统 temp，不写死 `/tmp`；报告 ECharts 走 CDN（若离线，可把 `echarts.min.js` 放到 `assets/` 并改为相对引用）。

## 2. 微信公众号凭据（可选）

前置：**已认证**公众号（服务号或企业主体订阅号）。未认证个人订阅号没有 `draft/add`、`material/add_material` 权限，只能用 `--dry-run` 产出「-公众号版.html」手动粘贴。

1. 公众号后台 → 设置与开发 → 基本配置：复制 AppID，点「重置」生成 AppSecret（需管理员扫码，只显示一次）。
2. 同页「IP 白名单」加入本机出口 IP。查询命令：`curl ifconfig.me`（家宽 IP 会变，报 40164 时更新）。
3. 写入 shell 配置（macOS/Linux 追加到 `~/.zshrc` 末尾标记块；Windows 用「系统属性 → 环境变量」）：
   ```bash
   # ===== WeChat MP · 生猪期货日报草稿发布 =====
   export WECHAT_MP_APPID="wx你的AppID"
   export WECHAT_MP_SECRET="你的AppSecret"
   ```
   `source ~/.zshrc` 或开新终端生效。真实值只留在本机，不写进报告、脚本或仓库；怀疑泄露立即在后台重置。

4. 验证顺序：
   ```bash
   # ① token 能取到即凭据与白名单 OK（输出请勿贴到报告里）
   python3 -c "import os,urllib.request,json;a=os.environ['WECHAT_MP_APPID'];s=os.environ['WECHAT_MP_SECRET'];print(json.loads(urllib.request.urlopen(f'https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={a}&secret={s}').read()))"
   # ② 本地预览（不调接口）
   python3 <SKILL_DIR>/scripts/wechat_draft.py <报告.html> --dry-run
   # ③ 正式建草稿
   python3 <SKILL_DIR>/scripts/wechat_draft.py <报告.html>
   ```
   正式执行成功输出 `{"ok":true,"media_id":...}`；之后到公众号后台「草稿箱」预览并**手动群发**，脚本不自动群发。重跑前先确认无同日草稿。

| 返回码 | 含义 | 处理 |
|---|---|---|
| 40164 | IP 不在白名单 | 更新出口 IP |
| 40013 / 40125 | AppID / Secret 无效 | 核对或重置 Secret |
| 48001 | 接口未授权 | 账号未认证，改用 dry-run |
| 45009 | 接口调用超限 | 等配额重置 |

**注意**：Python 脚本必须用 `python3` 执行。旧自动化里曾写成 `bash xxx.py`，`bash -n` 会直接语法报错，遇到发布失败先检查这一条。

## 3. 重建 18:00 自动化

在新电脑上让 WorkBuddy 创建一次性/周期任务，或直接告诉它：

> 创建每个交易日 18:00 的周期任务：使用 hog-futures-daily-report 技能生成当日生猪期货收盘日报，并输出 250 字以内手机摘要。

参数：
- `scheduleType=recurring`
- `rrule=FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=18;BYMINUTE=0`
- `cwds` 指向新机工作区（报告输出目录）
- prompt 建议短句引用技能，不要再复制一整段冗长规则；规则都在 SKILL.md 与 references 里

推荐 prompt 模板：

```
使用 hog-futures-daily-report 技能生成当日生猪期货收盘分析报告。
输出目录取当前工作区（或 HOG_REPORT_DIR）；交易日校验、动态取数、四象限与七维打分、
HTML 研报 + JS 校验、250 字手机摘要、公众号草稿（若凭据已配置）均按技能执行。
非交易日或当日无新增行情数据时不生成报告，只输出一句话说明。
```

> 自动化本身不会被技能包复制（任务存在 WorkBuddy 云端/本机任务列表里）。换机后需按上面重新创建一次。

## 4. 首跑自检清单

- [ ] `fetch_quotes.py` 输出今日日期、五合约收盘/持仓/成交，且总持仓用合计反推复核一致
- [ ] 主力合约已用第二行情源逐项核对
- [ ] 当日龙虎榜未发布时，报告、图表、摘要三处都标注了实际数据日期
- [ ] 基差给的是河南区间，不是全国单点
- [ ] 七维打分有加权计算过程，综合分带时间维度
- [ ] `validate_report.py` 全项 PASS（含免责声明逐字比对）
- [ ] 摘要 ≤250 字，含判断/价位/条件化建议/风险/发布状态
- [ ] 执行记录已追加到工作区 `.workbuddy/memory/`
