#!/usr/bin/env python3
"""
小汇智能体外部接入客户端（Python 3.8+，仅使用标准库）

用法：
    set XIAOHUI_BASE_URL=http://192.168.40.194:6681
    set XIAOHUI_USERNAME=external-agent
    set XIAOHUI_PASSWORD=***
    python xiaohui_client.py --question "B0FH2HJBYQ 现在要不要补货"
    python xiaohui_client.py --question "..." --json --show-trace
    python xiaohui_client.py --interactive

说明：
    - 调用 POST /api/search/agent（DeepSeek Tool Calling 智能体）
    - 自动登录、401 自动重登、超时与错误处理
    - 不依赖 requests / SDK，可直接拷贝到其他系统
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Optional


class XiaohuiError(RuntimeError):
    pass


class XiaohuiClient:
    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        timeout: float = 180.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.timeout = timeout
        self._token: Optional[str] = None

    # ------------------------------------------------------------------
    def _request(self, method: str, path: str, payload: Optional[dict] = None,
                 token: Optional[str] = None, timeout: Optional[float] = None) -> tuple[int, dict]:
        url = f"{self.base_url}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                body = resp.read().decode("utf-8")
                return resp.status, json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "ignore")
            except Exception:
                pass
            try:
                parsed = json.loads(body) if body else {}
            except Exception:
                parsed = {"detail": body}
            return e.code, parsed
        except Exception as e:
            raise XiaohuiError(f"连接小汇失败：{type(e).__name__}: {e}") from e

    def login(self) -> str:
        status, data = self._request(
            "POST", "/api/auth/login",
            {"username": self.username, "password": self.password},
            timeout=15,
        )
        token = data.get("access_token")
        if status != 200 or not token:
            raise XiaohuiError(
                f"登录失败（HTTP {status}）：{data.get('detail') or data}"
            )
        self._token = token
        return token

    def ask(self, question: str, history: Optional[list[dict]] = None) -> dict:
        """调用智能体，返回 {answer, tool_results, trace, ...}。"""
        payload = {"q": question, "history": history or []}
        for attempt in (0, 1):
            token = self._token or self.login()
            status, data = self._request(
                "POST", "/api/search/agent", payload, token=token
            )
            if status == 401 and attempt == 0:
                self._token = None
                continue
            if status != 200:
                raise XiaohuiError(
                    f"智能体请求失败（HTTP {status}）：{data.get('detail') or data}"
                )
            if data.get("error"):
                raise XiaohuiError(f"智能体执行失败：{data['error']}")
            return data
        raise XiaohuiError("登录已过期，自动重登后仍失败")


def _print_trace(result: dict) -> None:
    trace = result.get("trace") or []
    if not trace:
        return
    print("\n--- 工具调用 ---", file=sys.stderr)
    for item in trace:
        print(
            f"- {item.get('tool')} args={json.dumps(item.get('args') or {}, ensure_ascii=False)}",
            file=sys.stderr,
        )
        summary = str(item.get("summary") or "").strip()
        if summary:
            print(f"  {summary[:300]}", file=sys.stderr)


def main() -> int:
    # Windows 控制台默认可能是 GBK，强制 UTF-8 输出中文
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass

    parser = argparse.ArgumentParser(description="小汇智能体外部接入客户端")
    parser.add_argument("--base-url", default=os.getenv("XIAOHUI_BASE_URL", "http://192.168.40.194:6681"))
    parser.add_argument("--username", default=os.getenv("XIAOHUI_USERNAME", ""))
    parser.add_argument("--password", default=os.getenv("XIAOHUI_PASSWORD", ""))
    parser.add_argument("--question", default="")
    parser.add_argument("--timeout", type=float, default=float(os.getenv("XIAOHUI_TIMEOUT", "180")))
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    parser.add_argument("--show-trace", action="store_true", help="打印工具调用过程")
    parser.add_argument("--interactive", action="store_true", help="交互式多轮对话")
    args = parser.parse_args()

    if not args.username or not args.password:
        print("请通过参数或环境变量提供 XIAOHUI_USERNAME / XIAOHUI_PASSWORD", file=sys.stderr)
        return 2

    client = XiaohuiClient(args.base_url, args.username, args.password, args.timeout)
    try:
        client.login()
    except XiaohuiError as e:
        print(str(e), file=sys.stderr)
        return 1

    if args.interactive:
        history: list[dict] = []
        print("小汇智能体交互模式；输入 /reset 清空上下文，/quit 退出。")
        while True:
            try:
                question = input("\n你> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not question:
                continue
            if question in ("/quit", "/exit"):
                break
            if question == "/reset":
                history.clear()
                print("已清空上下文。")
                continue
            try:
                result = client.ask(question, history)
            except XiaohuiError as e:
                print(f"错误：{e}", file=sys.stderr)
                continue
            print(result.get("answer") or "(无回答)")
            if args.show_trace:
                _print_trace(result)
            if result.get("answer"):
                history.extend([
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": result["answer"]},
                ])
                history = history[-6:]
        return 0

    question = args.question.strip()
    if not question:
        print("请使用 --question 提供问题，或使用 --interactive", file=sys.stderr)
        return 2
    try:
        result = client.ask(question)
    except XiaohuiError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result.get("answer") or "(无回答)")
    if args.show_trace:
        _print_trace(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
