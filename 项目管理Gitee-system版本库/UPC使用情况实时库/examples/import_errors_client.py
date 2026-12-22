#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UPC 使用情况实时库 · 阶段二导入失败异常 ASIN 接口示例

两个接口：
    POST /api/v1/import-errors   接收失败回执 JSON，直接入库（幂等）
    GET  /api/v1/import-errors   拉取异常 ASIN（按 ASIN / 批次 / 时间筛选）

特点：只用 Python 标准库（urllib），无需 pip 安装任何依赖，Python 3.8+ 可跑。

用法：
    # 1) 推送失败回执（用内置示例数据，自动生成 demo 批次号）
    python import_errors_client.py push --demo

    # 2) 推送本地 JSON 文件（上游回执原样提交）
    python import_errors_client.py push --file 导入失败回执.json

    # 3) 拉取异常 ASIN
    python import_errors_client.py pull --asin B07MKNJGVF
    python import_errors_client.py pull --request_id b8159120-849e-49ba-a3af-6bed209b5a11
    python import_errors_client.py pull --date-from 2026-09-08T00:00:00+08:00 --page-size 100

环境变量（可选）：
    UPC_API_BASE   服务地址，默认 http://localhost:7640
    UPC_API_TOKEN  若服务端配置了 API_TOKEN，这里填对应令牌（请求头 X-API-Token）
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

BASE_URL = os.environ.get("UPC_API_BASE", "http://localhost:7640").rstrip("/")
API_TOKEN = os.environ.get("UPC_API_TOKEN", "").strip()

# 内置示例：你提供的阶段二上传失败回执结构
SAMPLE_REPORT = {
    "code": 1,
    "error_list": [
        {
            "asin": "B07MKNJGVF",
            "fnsku": "",
            "gtin": "00700961345508",
            "msg": "未查到该ASIN数据，请检查ASIN是否正确",
            "msku": "",
            "row": 11,
        },
        {
            "asin": "B07TWW3824",
            "fnsku": "",
            "gtin": "00741416703962",
            "msg": "未查到该ASIN数据，请检查ASIN是否正确",
            "msku": "",
            "row": 82,
        },
    ],
    "fail_num": 2,
    "fileUrl": "https://image.distributetop.com/shipment-service/90136117059997696/20260908/ff95d10b2e7d4671bf0c113e250b36db.xlsx",
    "msg": "操作成功",
    "request_id": "b8159120-849e-49ba-a3af-6bed209b5a11",
    "succ_num": 107,
}


def _headers() -> dict:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if API_TOKEN:
        headers["X-API-Token"] = API_TOKEN
    return headers


def request_json(method: str, path: str, payload: dict | None = None,
                 params: dict | None = None, timeout: int = 60) -> dict:
    """通用请求：返回解析后的 JSON（失败时退出并打印原因）"""
    url = BASE_URL + path
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=_headers(), method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise SystemExit(f"请求失败 HTTP {exc.code}: {body}")
    except urllib.error.URLError as exc:
        raise SystemExit(f"无法连接服务 {url}: {exc.reason}")


def push_report(payload: dict) -> dict:
    """POST /api/v1/import-errors：回执入库"""
    return request_json("POST", "/api/v1/import-errors", payload=payload)


def pull_errors(asin: str = "", request_id: str = "", date_from: str = "",
                date_to: str = "", page: int = 1, page_size: int = 50) -> dict:
    """GET /api/v1/import-errors：拉取异常 ASIN"""
    params = {"page": page, "page_size": page_size}
    if asin:
        params["asin"] = asin
    if request_id:
        params["request_id"] = request_id
    if date_from:
        params["date_from"] = date_from
    if date_to:
        params["date_to"] = date_to
    return request_json("GET", "/api/v1/import-errors", params=params)


def cmd_push(args: argparse.Namespace) -> int:
    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            payload = json.load(fh)
    else:
        payload = json.loads(json.dumps(SAMPLE_REPORT, ensure_ascii=False))
        payload["request_id"] = f"demo-{uuid.uuid4().hex[:12]}"

    result = push_report(payload)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\n[完成] 批次 request_id = {payload.get('request_id')}")
    return 0


def cmd_pull(args: argparse.Namespace) -> int:
    result = pull_errors(
        asin=args.asin, request_id=args.request_id,
        date_from=args.date_from, date_to=args.date_to,
        page=args.page, page_size=args.page_size,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    data = result.get("data") or {}
    print(f"\n[完成] 共 {data.get('total', 0)} 条异常 ASIN，本页 {len(data.get('items', []))} 条")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="阶段二导入失败异常 ASIN 接口示例")
    sub = parser.add_subparsers(dest="command", required=True)

    p_push = sub.add_parser("push", help="推送失败回执并入库")
    p_push.add_argument("--file", default="", help="回执 JSON 文件路径；不传则用 --demo")
    p_push.add_argument("--demo", action="store_true", help="使用内置示例数据")
    p_push.set_defaults(func=cmd_push)

    p_pull = sub.add_parser("pull", help="拉取异常 ASIN")
    p_pull.add_argument("--asin", default="", help="按 ASIN 精确筛选")
    p_pull.add_argument("--request_id", default="", help="按导入批次筛选")
    p_pull.add_argument("--date-from", default="", help="起始时间，如 2026-09-08T00:00:00+08:00")
    p_pull.add_argument("--date-to", default="", help="结束时间")
    p_pull.add_argument("--page", type=int, default=1)
    p_pull.add_argument("--page-size", type=int, default=50)
    p_pull.set_defaults(func=cmd_pull)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
