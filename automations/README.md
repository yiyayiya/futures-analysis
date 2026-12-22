# 日报自动化（3 个收盘分析任务）

> 来源：WorkBuddy 自动化面板（截图 `2026-12-22`）+ 原工作目录 `/Volumes/KINGSTON/touzi/.workbuddy/memory/automations/` 执行记录。
> 本目录只是**配置与执行记录的归档副本**，实际调度在 WorkBuddy 自动化中运行；修改提示词/路径请到自动化面板操作。

| 自动化 | ID | 调度（北京时间） | 状态 | 依赖技能 | 报告输出（本仓库） | 执行记录 |
| --- | --- | --- | --- | --- | --- | --- |
| 生猪期货每日收盘分析报告 | `2eaa840e-36b6-4643-ad1c-4e7378d8d606` | 周一至周五 20:00 | ACTIVE | `hog-futures-daily-report` | `reports/生猪/` | `生猪期货每日收盘分析报告/memory.md` |
| 多晶硅期货每日收盘分析报告 | `9876f952-37d3-4b71-bf45-f93d957c0d90` | 周一至周五 20:00 | ACTIVE | `hog-futures-daily-report`（方法论+脚本） | `reports/多晶硅/` | `多晶硅期货每日收盘分析报告/memory.md` |
| 橡胶期货每日收盘行情与见顶预警 | `a602b996-c3b0-46a8-bd81-bdcc8a36486e` | 周一至周五 21:00 | ACTIVE | `workbuddy-finance-skill` + 日报版式 | `reports/橡胶/` | `橡胶期货每日收盘行情与见顶预警/memory.md` |

每个子目录含：

- `README.md` —— 自动化元信息（ID/调度/cwd/依赖）+ 提示词原文
- `memory.md` —— 逐期执行记录（数据源核验、增量规则、结论与综合分）；提示词要求「执行前先读最近两期」

## 三者共用的方法链路

1. **取数**：`skills/hog-futures-daily-report/scripts/fetch_quotes.py`（新浪日 K + 收盘快照，支持 `--contracts`、`--cost` 适配 PS/SI 等多品种）
2. **分析**：`skills/hog-futures-daily-report/references/methodology.md` + 各自动化 `memory.md` 的增量规则（价格方向 × 持仓量四象限、七维加权打分、期限结构与基差、条件化建议、反向声音）
3. **成稿**：`skills/hog-futures-daily-report/assets/report-skeleton.html` 骨架 → 浅底研报 HTML + ECharts + 红涨绿跌
4. **校验**：`skills/hog-futures-daily-report/scripts/validate_report.py`（内联 JS `node --check`、setOption 桩测、容器一致性、免责声明逐字、标签闭合）
5. **发布**：`skills/hog-futures-daily-report/scripts/wechat_draft.py`（可选，公众号草稿）

## 迁移待办（路径仍指向旧目录）

三个自动化的提示词与 cwd 仍写死为 `/Volumes/KINGSTON/touzi`：

| 位置 | 旧引用 | 迁移后应改为 |
| --- | --- | --- |
| 自动化 cwd | `/Volumes/KINGSTON/touzi` | `/Volumes/KINGSTON/workspaces/futures-analysis` |
| 报告输出 | `/Volumes/KINGSTON/touzi/XXX日报-YYYYMMDD.html` | 对应 `reports/生猪|多晶硅|橡胶/XXX日报-YYYYMMDD.html` |
| 生猪方法论 | `/Volumes/KINGSTON/touzi/生猪期货多空意愿分析-20260916.html` | `reports/生猪/生猪期货多空意愿分析-20260916.html` |
| 执行记忆 | `/Volumes/KINGSTON/touzi/.workbuddy/memory/automations/<id>/memory.md` | `automations/<名称>/memory.md` |
| 当日日志 | `/Volumes/KINGSTON/touzi/.workbuddy/memory/YYYY-MM-DD.md` | `memory/daily/YYYY-MM-DD.md`（归档）或 `.workbuddy/memory/YYYY-MM-DD.md`（当前工作区） |
| 技能脚本 | `~/.workbuddy/skills/hog-futures-daily-report/...` | 保持不变即可（本机已安装），仓库副本为 `skills/hog-futures-daily-report/` |

## 其他自动化（非日报，仅归档执行记录）

`memory/automations-other/` 下 4 份：副业周复盘（`39c7e004…`）、技术外包需求挖掘（`4daf3502…`）、WorkBuddy 签到提醒（`5e411665…`）、零成本打新提醒（`834c80b4…`）。这些任务在 WorkBuddy 中当前为 PAUSED 或保留。
