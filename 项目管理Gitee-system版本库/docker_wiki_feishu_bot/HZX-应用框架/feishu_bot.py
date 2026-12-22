"""
飞书机器人消息推送模块
支持 Webhook 消息发送 + 签名校验 + @指定用户
"""
import json
import time
import hmac
import hashlib
import base64
import requests
import logging

logger = logging.getLogger("feishu_bot")

# ===== 默认配置（可在 settings.json 中覆盖） =====
DEFAULT_WEBHOOK_URL = "https://open.feishu.cn/open-apis/bot/v2/hook/a33e0c5b-93b5-48f8-9846-32287b65e9f4"
DEFAULT_SECRET = "FGum57mBkK3ZMKxUxiTRuc"


def _gen_sign(timestamp: int, secret: str) -> str:
    """生成飞书机器人签名校验"""
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(
        string_to_sign.encode("utf-8"),
        digestmod=hashlib.sha256,
    )
    sign = base64.b64encode(hmac_code.digest()).decode("utf-8")
    return sign


def send_text(webhook_url: str, secret: str, text: str, at_user_ids: list = None) -> tuple:
    """发送文本消息，支持 @指定用户（自动识别 ID 类型）

    Args:
        webhook_url: 飞书机器人 Webhook 地址
        secret: 签名校验密钥
        text: 消息内容
        at_user_ids: 需要 @ 的用户 ID 列表
                     以 ou_ 开头 → 使用 open_id 格式
                     其他 → 使用 user_id 格式

    Returns:
        (success: bool, message: str)
    """
    timestamp = int(time.time())
    sign = _gen_sign(timestamp, secret)

    # 构造 @ 标记（自动识别 ID 类型）
    at_text = ""
    if at_user_ids:
        for uid in at_user_ids:
            uid = uid.strip()
            if not uid:
                continue
            if uid.startswith("ou_"):
                at_text += f"<at open_id='{uid}'>@{uid}</at>"
            else:
                at_text += f"<at user_id='{uid}'>@{uid}</at>"
        at_text += " "

    payload = {
        "timestamp": str(timestamp),
        "sign": sign,
        "msg_type": "text",
        "content": {
            "text": f"{at_text}{text}"
        },
    }

    try:
        resp = requests.post(webhook_url, json=payload, timeout=15)
        data = resp.json()
        if data.get("code") == 0:
            return True, "发送成功"
        else:
            return False, f"飞书返回错误: {data.get('msg', '未知错误')}"
    except requests.exceptions.Timeout:
        return False, "请求超时（15秒）"
    except requests.exceptions.ConnectionError:
        return False, "网络连接失败"
    except Exception as e:
        return False, f"发送异常: {e}"


def send_text_with_at_all(webhook_url: str, secret: str, text: str) -> tuple:
    """发送 @所有人 消息"""
    timestamp = int(time.time())
    sign = _gen_sign(timestamp, secret)

    payload = {
        "timestamp": str(timestamp),
        "sign": sign,
        "msg_type": "text",
        "content": {
            "text": f"<at user_id='all'></at> {text}"
        },
    }

    try:
        resp = requests.post(webhook_url, json=payload, timeout=15)
        data = resp.json()
        if data.get("code") == 0:
            return True, "发送成功"
        else:
            return False, f"飞书返回错误: {data.get('msg', '未知错误')}"
    except Exception as e:
        return False, f"发送异常: {e}"


def send_interactive(webhook_url: str, secret: str, title: str, content: str) -> tuple:
    """发送富文本卡片消息"""
    timestamp = int(time.time())
    sign = _gen_sign(timestamp, secret)

    payload = {
        "timestamp": str(timestamp),
        "sign": sign,
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue",
            },
            "elements": [
                {"tag": "markdown", "content": content},
            ],
        },
    }

    try:
        resp = requests.post(webhook_url, json=payload, timeout=15)
        data = resp.json()
        if data.get("code") == 0:
            return True, "发送成功"
        else:
            return False, f"飞书返回错误: {data.get('msg', '未知错误')}"
    except Exception as e:
        return False, f"发送异常: {e}"


if __name__ == "__main__":
    # 测试
    ok, msg = send_text(DEFAULT_WEBHOOK_URL, DEFAULT_SECRET, "HZX 定时任务测试消息", at_user_ids=[])
    print(f"测试结果: {ok}, {msg}")
