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

service_loaded() {
  # 不能只看 launchctl 的退出码：load 失败时也可能返回 0，必须实际查询注册状态
  launchctl print "gui/$UID_NUM/$LABEL" >/dev/null 2>&1 && return 0
  launchctl print "user/$UID_NUM/$LABEL" >/dev/null 2>&1 && return 0
  return 1
}

load_service() {
  # 新版 launchctl 用 bootstrap；老版本回退到 load
  launchctl bootstrap "gui/$UID_NUM" "$PLIST" 2>/dev/null || true
  launchctl load -w "$PLIST" 2>/dev/null || true
  service_loaded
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

    echo "配置:       $PLIST"
    /usr/bin/plutil -lint "$PLIST"
    if load_service; then
      echo "已安装并启动自动同步服务"
      echo "  Label:      $LABEL"
      echo "  脚本:       $SCRIPT_PATH"
      echo "  触发:       开机登录后立即一次，之后每 6 小时一次"
      echo "  运行日志:   $HOME/Library/Logs/futures-analysis-gitsync.out.log"
      echo "  错误日志:   $HOME/Library/Logs/futures-analysis-gitsync.err.log"
    else
      echo "配置已写入且语法正确，但当前执行环境无法向 launchd 注册服务。"
      echo "plist 会在下次登录/开机时由系统自动加载；如需立即生效，请在自己的终端执行："
      echo "  launchctl bootstrap gui/\$(id -u) $PLIST"
      echo "验证命令："
      echo "  launchctl print gui/\$(id -u)/$LABEL"
    fi
    ;;

  uninstall)
    unload_service
    rm -f "$PLIST"
    echo "已卸载自动同步服务（仓库内脚本与文档保留）"
    ;;

  status)
    if service_loaded; then
      echo "服务已加载：$LABEL"
      launchctl print "gui/$UID_NUM/$LABEL" 2>/dev/null | grep -E "state|program arguments|start interval|run at load" | head -10 ||
        launchctl print "user/$UID_NUM/$LABEL" 2>/dev/null | grep -E "state|program arguments|start interval|run at load" | head -10
    else
      echo "当前会话中服务未加载：$LABEL"
      if [ -f "$PLIST" ]; then
        echo "配置文件已存在，下次登录/开机时会自动加载：$PLIST"
      else
        echo "配置文件不存在，请先执行：$0 install"
      fi
    fi
    ;;

  *)
    echo "用法：$0 [install|uninstall|status]"
    exit 1
    ;;
esac
