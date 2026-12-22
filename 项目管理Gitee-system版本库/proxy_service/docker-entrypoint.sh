#!/usr/bin/env bash
set -e

if [ "${VNC_ENABLED:-false}" = "true" ]; then
  export DISPLAY="${DISPLAY:-:99}"
  Xvfb "$DISPLAY" -screen 0 1440x1000x24 -ac +extension RANDR >/tmp/xvfb.log 2>&1 &
  sleep 1
  openbox >/tmp/openbox.log 2>&1 &

  VNC_PASSWORD="${VNC_PASSWORD:-LingXingVNC2026}"
  mkdir -p /root/.vnc
  x11vnc -storepasswd "$VNC_PASSWORD" /root/.vnc/passwd >/tmp/x11vnc-password.log 2>&1
  x11vnc -display "$DISPLAY" -forever -shared -rfbauth /root/.vnc/passwd \
    -rfbport 5900 -localhost >/tmp/x11vnc.log 2>&1 &
  websockify --web=/usr/share/novnc 0.0.0.0:"${VNC_PORT:-6080}" 127.0.0.1:5900 \
    >/tmp/websockify.log 2>&1 &
  echo "[entrypoint] noVNC started on :${VNC_PORT:-6080} display=$DISPLAY"
fi

exec python proxy_service.py
