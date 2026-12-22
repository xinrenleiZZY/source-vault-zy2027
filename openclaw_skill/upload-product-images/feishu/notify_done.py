# -*- coding: utf-8 -*-
"""
完成通知接口 - 上报已上传完成的 ASIN

按负责人分组调用通知接口（接口会写入飞书消息的「负责人XXX」）。
单个负责人一次最多传 200 个 ASIN，超出自动分批。

接口地址在 .env 中配置: DONE_NOTIFY_API_URL（留空则跳过本步骤）

用法:
    python feishu/notify_done.py B0H1BYW6XB:张三 B0GT66GXY1:李四
"""
import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests

from config import DONE_NOTIFY_API_URL, DONE_NOTIFY_SOURCE, DONE_NOTIFY_TIMEOUT
from utils.logger import log_info, log_warn, log_error

MAX_ASINS_PER_REQUEST = 200


def notify_done(items: list[dict], timestamp: str = None) -> int:
    """
    上报已完成的 ASIN + 负责人

    参数:
        items: [{"asin": "B0XXXX", "owner": "张三"}, ...]，仅传成功的
        timestamp: 上传完成时间（默认取当前时间）

    返回: 成功上报的 ASIN 数量；未配置接口时返回 0
    """
    if not DONE_NOTIFY_API_URL:
        log_warn("未配置 DONE_NOTIFY_API_URL，跳过完成通知")
        return 0

    ts = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 按负责人分组（接口 owner 为单值）
    groups: dict[str, list[str]] = {}
    for item in items:
        asin = (item.get("asin") or "").strip().upper()
        if not asin:
            continue
        owner = (item.get("owner") or "").strip()
        groups.setdefault(owner, []).append(asin)

    notified = 0
    for owner, asins in groups.items():
        for i in range(0, len(asins), MAX_ASINS_PER_REQUEST):
            batch = asins[i:i + MAX_ASINS_PER_REQUEST]
            payload = {
                "asin": batch,
                "timestamp": ts,
                "source": DONE_NOTIFY_SOURCE,
            }
            if owner:
                payload["owner"] = owner

            try:
                resp = requests.post(
                    DONE_NOTIFY_API_URL, json=payload, timeout=DONE_NOTIFY_TIMEOUT
                )
            except Exception as e:
                log_error(f"  完成通知请求异常: {e}")
                continue

            if resp.status_code != 200:
                detail = resp.text[:200]
                try:
                    detail = resp.json().get("detail", detail)
                except Exception:
                    pass
                log_error(f"  完成通知失败: HTTP {resp.status_code} {detail}")
                continue

            # 解析业务结果: {"code":0,"message":"...","data":{"items":[{"asin":..,"ok":true},..]}}
            body = {}
            try:
                body = resp.json()
            except Exception:
                pass

            if body.get("code") not in (0, None):
                log_error(f"  完成通知失败: code={body.get('code')} {body.get('message', '')}")
                continue

            back_items = (body.get("data") or {}).get("items") or []
            failed = [i.get("asin") for i in back_items if i.get("ok") is False]
            for asin in failed:
                log_error(f"    [FAIL] {asin} 跟进任务建立失败")
            ok_count = len(back_items) - len(failed) if back_items else len(batch)

            log_info(f"  完成通知已发送: 负责人={owner or '-'}, {ok_count}/{len(batch)} 个 ASIN")
            log_info(f"    响应: {body.get('message') or resp.text[:200]}")
            notified += ok_count

    return notified


def main():
    if len(sys.argv) < 2:
        print("用法: python feishu/notify_done.py B0XXXX:负责人 [B0YYYY:负责人 ...]")
        sys.exit(1)

    from utils.logger import setup_logger
    from config import LOG_DIR
    setup_logger(LOG_DIR, "INFO")

    items = []
    for arg in sys.argv[1:]:
        asin, _, owner = arg.partition(":")
        items.append({"asin": asin, "owner": owner})

    count = notify_done(items)
    print(f"\n完成: 已上报 {count} 个 ASIN")


if __name__ == "__main__":
    main()
