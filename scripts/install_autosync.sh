#!/bin/bash
# 安装 / 卸载 / 查看 自动同步的 launchd 服务（macOS）
# 用法：
#   bash scripts/install_autosync.sh            # 安装（默认）
#   bash scripts/install_autosync.sh uninstall  # 卸载
#   bash scripts/install_autosync.sh status     # 查看状态
# 新电脑复用：clone 仓库后执行 install 即可，plist 会自动适配当前用户与路径

set -uo pipefail

LABEL="com.futures-analysis.gitsync"
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPT_PATH="$REPO_DIR/scripts/git_autosync.sh"
PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST="$PLIST_DIR/${LABEL}.plist"
OUT_LOG="$HOME/Library/Logs/futures-analysis-gitsync.out.log"
ERR_LOG="$HOME/Library/Logs/futures-analysis-gitsync.err.log"
UID_NUM="$(id -u)"
ACTION="${1:-install}"

load_service() {
  # 新版 launchctl 用 bootstrap；老版本回退到 load
  if launchctl bootstrap "gui/$UID_NUM" "$PLIST" 2>/dev/null; then
    return 0
  fi
  launchctl load -w "$PLIST"
}

unload_service() {
  launchctl bootout "gui/$UID_NUM" "$PLIST" 2>/dev/null || true
  launchctl unload -w "$PLIST" 2>/dev/null || true
}

case "$ACTION" in
  install)
    if [ ! -f "$SCRIPT_PATH" ]; then
      echo "错误：找不到同步脚本 $SCRIPT_PATH"
      exit 1
    fi
    chmod +x "$SCRIPT_PATH"
    mkdir -p "$PLIST_DIR"

    # 已存在则先卸载，避免重复注册
    unload_service

    cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>${SCRIPT_PATH}</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${REPO_DIR}</string>
    <key>RunAtLoad</key>
    <true/>
    <key>StartInterval</key>
    <integer>21600</integer>
    <key>StandardOutPath</key>
    <string>${OUT_LOG}</string>
    <key>StandardErrorPath</key>
    <string>${ERR_LOG}</string>
    <key>ProcessType</key>
    <string>Background</string>
    <key>LowPriorityIO</key>
    <true/>
</dict>
</plist>
EOF

    if load_service; then
      echo "已安装并启动自动同步服务"
      echo "  Label:      $LABEL"
      echo "  脚本:       $SCRIPT_PATH"
      echo "  配置:       $PLIST"
      echo "  触发:       开机登录后立即一次，之后每 6 小时一次"
      echo "  运行日志:   $HOME/Library/Logs/futures-analysis-gitsync.out.log"
      echo "  错误日志:   $HOME/Library/Logs/futures-analysis-gitsync.err.log"
    else
      echo "错误：launchd 服务加载失败，请检查 $PLIST"
      exit 1
    fi
    ;;

  uninstall)
    unload_service
    rm -f "$PLIST"
    echo "已卸载自动同步服务（仓库内脚本与文档保留）"
    ;;

  status)
    if launchctl print "gui/$UID_NUM/$LABEL" >/dev/null 2>&1; then
      echo "服务已加载：$LABEL"
      launchctl print "gui/$UID_NUM/$LABEL" 2>/dev/null | grep -E "state|program arguments|start interval|run at load" | head -10
    else
      echo "服务未加载：$LABEL"
    fi
    ;;

  *)
    echo "用法：$0 [install|uninstall|status]"
    exit 1
    ;;
esac
