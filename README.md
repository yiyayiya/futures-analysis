# 期货分析工作区

多电脑、多 AI 工具共享的云工作区，部署于云服务器 `101.96.203.86`。

## 概览
- **位置（服务器）**：`/workspace/期货分析/`
- **主题**：期货市场数据分析与研究报告
- **主线**：DCE 生猪期货 LH 合约（2609–2707）
- **接入方式**：Cursor / Antigravity 走 SSH，Codex / WorkBuddy 走 Git 同步

## 目录结构
```
期货分析/
├── AGENTS.md      # 通用规则（所有 AI 工具读取）
├── automations/   # 3 个收盘日报自动化的配置（提示词）与逐期执行记忆
├── skills/        # hog-futures-daily-report 技能（SKILL.md / references / scripts / assets）
├── data/          # 原始与清洗数据、持仓排名、期权链快照、行情快照
├── reports/       # 分析报告：生猪 / 多晶硅 / 橡胶 / 其他
├── scripts/       # 抓取、清洗、计算、期权、公众号发布脚本
├── memory/        # 旧工作目录 /Volumes/KINGSTON/touzi 的日志与自动化记录归档
├── docs/          # 项目说明、方法论、迁移记录
└── 提示词/        # 常用提问草稿
```

## 日报体系（生猪 / 多晶硅 / 橡胶）

| 日报 | 自动化 | 报告目录 | 技能 |
| --- | --- | --- | --- |
| 生猪期货每日收盘分析 | 工作日 20:00 | `reports/生猪/` | `hog-futures-daily-report` |
| 多晶硅期货每日收盘分析 | 工作日 20:00 | `reports/多晶硅/` | `hog-futures-daily-report`（方法论+脚本复用） |
| 橡胶期货每日收盘行情与见顶预警 | 工作日 21:00 | `reports/橡胶/` | `workbuddy-finance-skill` + 日报版式 |

三者共用的链路：`fetch_quotes.py` 取数 → 四象限 / 七维打分方法论 → `report-skeleton.html` 成稿 → `validate_report.py` 校验 → `wechat_draft.py` 可选发公众号。详见 `automations/README.md`、`skills/hog-futures-daily-report/SKILL.md`、`docs/迁移整理-20261222.md`。

## 快速开始

### 连接工作区
```bash
ssh cloud-dev
cd /workspace/期货分析
```

### 定位 IDE
- **Cursor**：命令面板 `Remote-SSH: Connect to Host` → `cloud-dev` → 打开 `/workspace/期货分析`
- **Antigravity**：项目菜单 `SSH Host...` → 选 `cloud-dev` → 打开同一目录

### 日常纪律
```bash
git pull                    # 开工
# ... 修改文件 ...
git add . && git commit -m "说明" && git push   # 收工
```

### 自动同步（开机启动 + 每 6 小时）

每台电脑安装一次，之后无人值守地把本地改动提交并推送到远端：

```bash
bash scripts/install_autosync.sh          # 安装
bash scripts/install_autosync.sh status   # 查看状态
bash scripts/install_autosync.sh uninstall# 卸载
```

同步顺序为「提交本地改动 → pull --rebase → push」，带并发锁、网络等待和冲突保护。
日志在 `.git/autosync-logs/`，冲突需人工处理。详细规范见 `docs/GIT_SYNC.md`。

详见 `AGENTS.md`。
