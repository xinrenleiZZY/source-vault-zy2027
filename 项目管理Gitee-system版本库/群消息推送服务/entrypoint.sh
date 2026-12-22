#!/bin/sh
# 群消息推送服务 · 容器启动脚本
set -e

APP_PORT="${APP_PORT:-7609}"
APP_HOST="${APP_HOST:-0.0.0.0}"

echo "[entrypoint] 群消息推送服务启动中…"
echo "[entrypoint] 时间：$(date '+%Y-%m-%d %H:%M:%S %Z')"
echo "[entrypoint] 监听：${APP_HOST}:${APP_PORT}"

mkdir -p /app/data /app/logs

# 数据目录权限自检
if [ ! -w /app/data ]; then
  echo "[entrypoint] 警告：/app/data 不可写，SQLite 记录将无法保存"
  echo "[entrypoint] 提示：容器以非 root 用户运行，宿主 data/ 目录需对该 UID 可写"
fi

# 优雅退出：uvicorn 收到 TERM 后会等待连接处理完毕
# 注意：/bin/sh 为 dash，信号名必须用 POSIX 写法（TERM/INT），不能写 SIGTERM
cleanup() {
  echo "[entrypoint] 收到停止信号，正在优雅退出…"
  if [ -n "${PID:-}" ] && kill -0 "$PID" 2>/dev/null; then
    kill -TERM "$PID" 2>/dev/null || true
    wait "$PID" 2>/dev/null || true
  fi
  echo "[entrypoint] 已退出"
  exit 0
}
trap cleanup TERM INT

# --workers 1：应用使用进程内锁（threading.RLock）与内存 token 缓存，
# 多 worker 会让锁失效并重复获取 token；如需多副本请改用跨进程锁（见 docs/runbook.md）
uvicorn main:app \
  --host "${APP_HOST}" \
  --port "${APP_PORT}" \
  --workers 1 \
  --no-access-log \
  --proxy-headers &

PID=$!
wait "$PID"
