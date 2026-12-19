#!/bin/bash
# 自动同步工作区到远端 Git（供 launchd 定时/开机调用）
# 目标：多电脑、多 AI 工具共享时无人值守地把本地改动同步到远端
# 顺序：提交本地改动 -> pull --rebase -> push，避免“本地有改动直接 pull”导致冲突
# 兼容 macOS 自带 bash 3.2，不使用关联数组等新特性

set -uo pipefail

# ===== 可配置项 =====
GIT_BIN="/usr/bin/git"
SSH_BIN="/usr/bin/ssh"
REMOTE="origin"
BRANCH="main"

# 脚本所在仓库根目录（不硬编码绝对路径，便于多机复用）
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"

# 锁与日志放在 .git 内，不进入版本库、不污染工作区
LOCK_DIR="$REPO_DIR/.git/git-autosync.lock"
LOG_DIR="$REPO_DIR/.git/autosync-logs"

# 开机时网络可能未就绪：最多等待 NET_RETRIES 次，每次 NET_INTERVAL 秒
NET_RETRIES=18
NET_INTERVAL=10

# SSH 非交互 + 超时，避免 launchd 下卡住等待输入密码
export GIT_SSH_COMMAND="$SSH_BIN -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30 -o StrictHostKeyChecking=accept-new"

# ===== 日志 =====
mkdir -p "$LOG_DIR" 2>/dev/null
LOG_FILE="$LOG_DIR/sync-$(date +%Y%m%d).log"
log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE" 2>/dev/null
}

# ===== 并发锁：mkdir 是原子操作，防止多个实例同时 sync =====
if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  log "已有同步实例在运行，本次跳过"
  exit 0
fi
trap 'rmdir "$LOCK_DIR" 2>/dev/null' EXIT

cd "$REPO_DIR" || { log "错误：无法进入仓库目录 $REPO_DIR"; exit 1; }

log "===== 开始同步 | 主机: $(hostname -s) | 分支: $BRANCH ====="

# ===== 前置检查 =====
if ! "$GIT_BIN" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  log "错误：$REPO_DIR 不是 git 仓库"
  exit 1
fi

# 若其他工具留下了未完成的 rebase/merge，不要插手，直接退出
if [ -d "$REPO_DIR/.git/rebase-merge" ] || [ -d "$REPO_DIR/.git/rebase-apply" ] || [ -f "$REPO_DIR/.git/MERGE_HEAD" ]; then
  log "检测到未完成的 rebase/merge，跳过同步，请人工处理后重试"
  exit 1
fi

CURRENT_BRANCH="$("$GIT_BIN" rev-parse --abbrev-ref HEAD)"
if [ "$CURRENT_BRANCH" != "$BRANCH" ]; then
  log "当前分支为 $CURRENT_BRANCH（非 $BRANCH），跳过自动同步"
  exit 0
fi

# ===== 等待网络 / 远端可达 =====
net_ok=0
i=1
while [ "$i" -le "$NET_RETRIES" ]; do
  if "$GIT_BIN" ls-remote --exit-code "$REMOTE" "$BRANCH" >/dev/null 2>&1; then
    net_ok=1
    break
  fi
  log "远端不可达，第 $i/$NET_RETRIES 次重试（${NET_INTERVAL}s 后）"
  i=$((i + 1))
  sleep "$NET_INTERVAL"
done
if [ "$net_ok" -ne 1 ]; then
  log "错误：远端持续不可达，本次放弃（下次定时任务会重试）"
  exit 1
fi
log "远端可达"

# ===== 提交本地改动 =====
"$GIT_BIN" add -A
if "$GIT_BIN" diff --cached --quiet; then
  log "本地无改动，跳过 commit"
else
  MSG="auto-sync: $(hostname -s) $(date '+%Y-%m-%d %H:%M:%S')"
  if "$GIT_BIN" commit -m "$MSG"; then
    log "已提交本地改动：$MSG"
  else
    log "错误：commit 失败"
    exit 1
  fi
fi

# ===== 拉取远端并 rebase（工作区已干净，避免 stash 冲突） =====
if ! "$GIT_BIN" pull --rebase "$REMOTE" "$BRANCH"; then
  "$GIT_BIN" rebase --abort >/dev/null 2>&1
  log "错误：pull --rebase 发生冲突，已 abort，本地改动保留，需人工处理"
  exit 1
fi

# ===== 推送 =====
if "$GIT_BIN" push "$REMOTE" "$BRANCH"; then
  log "===== 同步成功 ====="
  exit 0
fi

# push 失败：多机竞争下远端可能刚有新提交，重新 rebase 后再推一次
log "push 失败，尝试 rebase 后重试一次"
if "$GIT_BIN" pull --rebase "$REMOTE" "$BRANCH" && "$GIT_BIN" push "$REMOTE" "$BRANCH"; then
  log "===== 重试后同步成功 ====="
  exit 0
fi
"$GIT_BIN" rebase --abort >/dev/null 2>&1
log "错误：推送最终失败，请检查网络/权限/冲突"
exit 1
