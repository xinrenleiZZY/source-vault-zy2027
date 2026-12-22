"""
飞书应用机器人消息推送模块
支持通过 API 发送消息 + @指定用户
"""
import json
import logging
import os

import requests

logger = logging.getLogger("feishu_bot")

# ===== 默认配置（飞书自建应用凭证，必须通过环境变量注入） =====
APP_ID = os.getenv("FEISHU_APP_ID", "")
APP_SECRET = os.getenv("FEISHU_APP_SECRET", "")


def get_tenant_access_token(app_id: str = None, app_secret: str = None) -> tuple:
    """获取 tenant_access_token，用作 API 调用凭证"""
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    payload = {"app_id": app_id or APP_ID, "app_secret": app_secret or APP_SECRET}
    try:
        resp = requests.post(url, json=payload, timeout=10)
        data = resp.json()
        if data.get("code") == 0:
            return True, data.get("tenant_access_token")
        return False, data.get("msg")
    except Exception as e:
        return False, str(e)


def send_text(chat_id: str, text: str, at_user_ids: list = None, app_id: str = None, app_secret: str = None) -> tuple:
    """发送富文本消息（post 类型），支持 @指定机器人

    Args:
        chat_id: 群聊 chat_id
        text: 消息内容
        at_user_ids: 需要 @ 的机器人 open_id 列表（与 text 并列展示）
        app_id: 应用 ID，不传用默认
        app_secret: 应用密钥

    Returns:
        (success: bool, message: str)
    """
    success, token = get_tenant_access_token(app_id, app_secret)
    if not success:
        return False, f"获取token失败: {token}"

    # 构造富文本元素：@ 标签 + 文本
    elements = []
    if at_user_ids:
        for uid in at_user_ids:
            uid = uid.strip()
            if uid:
                elements.append({"tag": "at", "user_id": uid})
    elements.append({"tag": "text", "text": f" {text}" if elements else text})

    post_content = {"zh_cn": {"title": "", "content": [elements]}}
    url = "https://open.feishu.cn/open-apis/im/v1/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}
    payload = {"receive_id": chat_id, "msg_type": "post", "content": json.dumps(post_content, ensure_ascii=False)}

    receive_id_type = "chat_id" if chat_id.startswith("oc_") else "open_id"

    try:
        resp = requests.post(f"{url}?receive_id_type={receive_id_type}", json=payload, headers=headers, timeout=15)
        data = resp.json()
        if data.get("code") == 0:
            return True, "发送成功"
        return False, f"飞书返回错误: {data.get('msg', '未知错误')} (code: {data.get('code')})"
    except Exception as e:
        return False, f"发送异常: {e}"


def send_text_to_user(open_id: str, text: str, at_user_ids: list = None, app_id: str = None, app_secret: str = None) -> tuple:
    """发送私聊消息给用户"""
    return send_text(open_id, text, at_user_ids, app_id, app_secret)


