# 自动 Git 同步说明（多电脑 / 多 AI 工具共享）

## 目标

让工作区在无人值守下保持远端最新：本地有改动就自动提交并推送，远端有别人的提交就自动拉取合并。开机登录后立即同步一次，之后每 6 小时一次。

## 文件清单

| 文件 | 作用 |
| --- | --- |
| `scripts/git_autosync.sh` | 核心同步脚本（提交 → rebase 拉取 → 推送） |
| `scripts/install_autosync.sh` | 安装 / 卸载 / 查看 launchd 服务 |
| `docs/GIT_SYNC.md` | 本文档 |

配置（plist、日志）都在用户目录和 `.git/` 内，**不进入版本库**，因此每台电脑可以有不同的本地路径。

## 工作原理

```
加锁（防并发）
  ↓
检查分支（仅 main 自动同步）+ 检查未完成的 rebase/merge
  ↓
等待远端可达（开机网络未就绪时最多等 3 分钟）
  ↓
git add -A → git commit（自动提交，注明主机名+时间）
  ↓
git pull --rebase（把本地提交接到远端最新之后）
  ↓
git push（失败则 rebase 后再试一次）
  ↓
写日志 → 解锁
```

**为什么先提交再拉取？** 多工具共享时本地常有未提交改动，直接 `pull` 会冲突。先把本地改动固化成提交，工作区变干净，rebase 就能安全进行，数据在冲突时也不会丢。

## 安装与维护（每台电脑执行一次）

```bash
cd <仓库目录>
bash scripts/install_autosync.sh            # 安装：开机启动 + 每 6 小时
bash scripts/install_autosync.sh status     # 查看服务状态
bash scripts/install_autosync.sh uninstall  # 卸载
```

立即手动触发一次（不必等 6 小时）：

```bash
bash scripts/git_autosync.sh
# 或：launchctl kickstart -k gui/$(id -u)/com.futures-analysis.gitsync
```

## 日志位置

| 类型 | 路径 |
| --- | --- |
| 脚本详细日志（按天） | `<仓库>/.git/autosync-logs/sync-YYYYMMDD.log` |
| 标准输出 | `~/Library/Logs/futures-analysis-gitsync.out.log` |
| 错误输出 | `~/Library/Logs/futures-analysis-gitsync.err.log` |

排查同步是否成功，优先看脚本详细日志里的 `===== 同步成功 =====` 或 `错误：`。

## 多机 / 多工具协作规范（重要）

1. **开工先同步**：`git pull --rebase origin main`，让本地基于最新版本工作。
2. **避免并发编辑同一文件**：Cursor / Antigravity / Codex / WorkBuddy 同时改一个文件，自动提交会产生冲突。按文件分工，或用 Git worktree 隔离。
3. **大文件不要进 git**：原始数据放 `data/raw/`（已在 `.gitignore` 中排除 CSV/XLSX），或用 Git LFS。
4. **敏感信息不要落地**：`.env`、`*.pem` 已被忽略；不要把密钥、token 写进会被 `git add -A` 收集的文件。
5. **自动同步只处理 main 分支**：在其他分支工作时脚本会跳过，不会误提交/误推送。
6. **冲突要人工处理**：自动脚本不会强行覆盖任何一方的改动（见下节）。
7. **统一提交身份**：每台电脑配置相同的提交身份，否则历史里会出现 `MacBook-Air.local` 之类的自动推断地址：
   ```bash
   git config user.name  "你的名字"
   git config user.email "你的邮箱"
   ```

## 冲突处理

若两台机器改了同一文件的同一处，`pull --rebase` 会失败。脚本会：

- 执行 `git rebase --abort` 回到同步前状态；
- 本地提交**保留**，不丢失改动；
- 在日志写入 `pull --rebase 发生冲突...需人工处理`。

人工处理：

```bash
git pull --rebase origin main      # 会再次冲突
# 编辑冲突文件，解决 <<<<<<< / ======= / >>>>>>> 标记
git add <冲突文件>
git rebase --continue
git push origin main
```

如果不想 rebase，也可以 `git rebase --abort` 放弃本次合并，改用手动 merge。

## 其他失败情形

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 远端持续不可达 | 开机无网络 / GitHub 不可达 | 脚本最多重试 3 分钟，下次定时任务自动重试 |
| 有未完成的 rebase/merge | 其他工具中途退出 | 先人工 `git rebase --abort` 或完成合并 |
| push 被拒绝 | 竞争窗口内远端有新提交 | 脚本自动 rebase 后重试一次；仍失败看日志 |
| 服务没运行 | 未安装 / plist 失效 | 重跑 `bash scripts/install_autosync.sh` |
| install 提示“当前执行环境无法注册” | AI 工具/非交互 shell 无权向 launchd 注册 | plist 已写入，下次登录自动生效；如需立即生效，在自己的终端执行 `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.futures-analysis.gitsync.plist` |

## 安全说明

- SSH 使用 `BatchMode=yes` 非交互模式，不会卡在密码输入；密钥走本机 `~/.ssh`。
- 提交信息只含主机名和时间戳，不含业务数据。
- 同步范围仅限本仓库的 `main` 分支。
