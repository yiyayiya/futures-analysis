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
├── data/          # 原始数据与清洗数据
├── reports/       # 分析报告（HTML / Markdown）
├── scripts/       # 抓取、清洗、计算脚本
└── docs/          # 项目说明与方法论
```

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
