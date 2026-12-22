# -*- coding: utf-8 -*-
"""
容器内浏览器服务 — 启动带 CDP 的 headless Chromium + TCP 转发器

Docker 部署时由 browser 容器运行本脚本：
    - 启动 Playwright Chromium，CDP 端口 18800（仅 loopback）
    - 启动 TCP 转发器 0.0.0.0:18899 -> 127.0.0.1:18800
      （Chrome 111+ 的 CDP 拒绝非 loopback 来源 Host 头，
       转发器以 loopback 身份连接，供其他容器访问）
"""
import asyncio
import os
import socket
import threading

PORT = int(os.getenv("CDP_PORT", "18800"))
BIND = os.getenv("CDP_BIND", "0.0.0.0")
FORWARD_PORT = int(os.getenv("CDP_FORWARD_PORT", "18899"))
HEADLESS = os.getenv("CDP_HEADLESS", "true").lower() == "true"


def _pipe(src: socket.socket, dst: socket.socket):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except Exception:
        pass
    finally:
        try:
            src.close()
        except Exception:
            pass
        try:
            dst.close()
        except Exception:
            pass


def start_tcp_forwarder(listen_port: int, target_host: str, target_port: int):
    """TCP 端口转发器（线程）：外部连接 → 以 loopback 身份连接目标"""
    try:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("0.0.0.0", listen_port))
        srv.listen(50)
    except Exception as e:
        print(f"[browser] 转发器监听 {listen_port} 失败: {e}", flush=True)
        return None

    def _accept():
        while True:
            try:
                conn, _ = srv.accept()
            except Exception:
                return
            try:
                target = socket.create_connection((target_host, target_port), timeout=10)
            except Exception:
                conn.close()
                continue
            threading.Thread(target=_pipe, args=(conn, target), daemon=True).start()
            threading.Thread(target=_pipe, args=(target, conn), daemon=True).start()

    threading.Thread(target=_accept, daemon=True).start()
    print(f"[browser] TCP 转发器已启动: 0.0.0.0:{listen_port} -> {target_host}:{target_port}", flush=True)
    return srv


async def main():
    from playwright.async_api import async_playwright
    pw = await async_playwright().start()
    try:
        context = await pw.chromium.launch_persistent_context(
            user_data_dir="/browser_profile",
            headless=HEADLESS,
            no_viewport=True,
            locale="zh-CN",
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                f"--remote-debugging-port={PORT}",
                f"--remote-debugging-address=127.0.0.1",
            ],
        )
        print(f"[browser] Chromium 已启动 (headless={HEADLESS}), CDP loopback:{PORT}", flush=True)
    except Exception as e:
        print(f"[browser] persistent 启动失败({str(e)[:120]})，改用普通启动...", flush=True)
        browser = await pw.chromium.launch(
            headless=HEADLESS,
            args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
                  f"--remote-debugging-port={PORT}",
                  f"--remote-debugging-address=127.0.0.1"],
        )
        await browser.new_page()
        print(f"[browser] Chromium 已启动(普通模式), CDP loopback:{PORT}", flush=True)

    # 转发器：0.0.0.0:{FORWARD_PORT} -> 127.0.0.1:{PORT}（供其他容器访问）
    start_tcp_forwarder(FORWARD_PORT, "127.0.0.1", PORT)

    try:
        while True:
            await asyncio.sleep(10)
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("[browser] 退出", flush=True)
    await pw.stop()


if __name__ == "__main__":
    asyncio.run(main())
