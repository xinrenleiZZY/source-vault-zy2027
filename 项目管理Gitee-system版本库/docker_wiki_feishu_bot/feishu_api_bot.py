"""
飞书应用机器人消息推送模块
支持通过 API 发送消息 + @指定用户 + 发送消息卡片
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


def add_reaction(message_id: str, emoji_type: str = "OK", app_id: str = None, app_secret: str = None) -> tuple:
    """给消息添加表情回应（Reaction）

    Args:
        message_id: 目标消息 ID（om_ 开头）
        emoji_type: 飞书表情枚举值，如 OK / THUMBSUP / JIAYI 等
    Returns:
        (success: bool, reaction_id 或错误信息)
    """
    success, token = get_tenant_access_token(app_id, app_secret)
    if not success:
        return False, f"获取token失败: {token}"

    url = f"https://open.feishu.cn/open-apis/im/v1/messages/{message_id}/reactions"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}
    payload = {"reaction_type": {"emoji_type": emoji_type}}

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=15)
        data = resp.json()
        if data.get("code") == 0:
            return True, data.get("data", {}).get("reaction_id", "")
        return False, f"添加表情失败: {data.get('msg', '未知错误')} (code: {data.get('code')})"
    except Exception as e:
        return False, f"添加表情异常: {e}"


def send_text(chat_id: str, text: str, at_user_ids: list = None, app_id: str = None, app_secret: str = None) -> tuple:
    """发送富文本消息（post 类型），支持 @指定机器人"""
    success, token = get_tenant_access_token(app_id, app_secret)
    if not success:
        return False, f"获取token失败: {token}"

    elements = []
    if at_user_ids:
        for uid in at_user_ids:
            uid = uid.strip()
            if uid:
                elements.append({"tag": "at", "user_id": uid})
    elements.append({"tag": "text", "text": f" {text}" if elements else text})

    post_content = {"zh_cn": {"title": "", "content": [elements]}}
    return _send_post(chat_id, post_content, token)


def send_markdown(chat_id: str, md_text: str, app_id: str = None, app_secret: str = None) -> tuple:
    """发送 Markdown 消息（post 类型，使用 md 标签）

    支持 CommonMark 0.31 + GFM 语法，包括：
      - 标题: # ## ###
      - 加粗: **text**  斜体: *text*
      - 列表: - 1.
      - 代码: `code` ```code```
      - 表格: | col1 | col2 |
      - 链接: [text](url)
      - 引用: > text

    Args:
        chat_id: 群聊 chat_id
        md_text: Markdown 内容
        app_id: 应用 ID，不传用默认
        app_secret: 应用密钥

    Returns:
        (success: bool, message: str)
    """
    success, token = get_tenant_access_token(app_id, app_secret)
    if not success:
        return False, f"获取token失败: {token}"

    post_content = {
        "zh_cn": {
            "title": "",
            "content": [[{"tag": "md", "text": md_text}]],
        }
    }
    return _send_post(chat_id, post_content, token)


def _send_post(chat_id: str, post_content: dict, token: str) -> tuple:
    """发送 post 类型消息，返回 (success, message_id 或错误信息)"""
    url = "https://open.feishu.cn/open-apis/im/v1/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}
    payload = {"receive_id": chat_id, "msg_type": "post", "content": json.dumps(post_content, ensure_ascii=False)}
    receive_id_type = "chat_id" if chat_id.startswith("oc_") else "open_id"

    try:
        resp = requests.post(f"{url}?receive_id_type={receive_id_type}", json=payload, headers=headers, timeout=15)
        data = resp.json()
        if data.get("code") == 0:
            msg_id = data.get("data", {}).get("message_id", "")
            return True, msg_id
        return False, f"飞书返回错误: {data.get('msg', '未知错误')} (code: {data.get('code')})"
    except Exception as e:
        return False, f"发送异常: {e}"


def send_markdown_stream(
    chat_id: str,
    md_text: str,
    app_id: str = None,
    app_secret: str = None,
) -> tuple:
    """发送 Markdown 消息并返回 message_id，用于后续更新

    Returns:
        (success: bool, message_id_or_error: str)
    """
    success, token = get_tenant_access_token(app_id, app_secret)
    if not success:
        return False, f"获取token失败: {token}"

    post_content = {
        "zh_cn": {
            "title": "",
            "content": [[{"tag": "md", "text": md_text}]],
        }
    }
    return _send_post(chat_id, post_content, token)


def update_markdown_message(
    message_id: str,
    md_text: str,
    app_id: str = None,
    app_secret: str = None,
) -> tuple:
    """更新已发送的 Markdown 消息内容

    Args:
        message_id: 要更新的消息 ID
        md_text: 新的 Markdown 内容

    Returns:
        (success: bool, message: str)
    """
    success, token = get_tenant_access_token(app_id, app_secret)
    if not success:
        return False, f"获取token失败: {token}"

    post_content = {
        "zh_cn": {
            "title": "",
            "content": [[{"tag": "md", "text": md_text}]],
        }
    }
    url = f"https://open.feishu.cn/open-apis/im/v1/messages/{message_id}"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}
    payload = {"msg_type": "post", "content": json.dumps(post_content, ensure_ascii=False)}

    try:
        resp = requests.put(url, json=payload, headers=headers, timeout=15)
        data = resp.json()
        if data.get("code") == 0:
            return True, "更新成功"
        return False, f"更新失败: {data.get('msg', '未知错误')} (code: {data.get('code')})"
    except Exception as e:
        return False, f"更新异常: {e}"


def send_text_to_user(open_id: str, text: str, at_user_ids: list = None, app_id: str = None, app_secret: str = None) -> tuple:
    """发送私聊消息给用户"""
    return send_text(open_id, text, at_user_ids, app_id, app_secret)


def send_card(chat_id: str, header_title: str, elements: list, footer_text: str = None,
              header_color: str = "indigo", app_id: str = None, app_secret: str = None) -> tuple:
    """发送消息卡片（interactive 类型）

    Args:
        chat_id: 群聊 chat_id 或用户 open_id
        header_title: 卡片标题（大号，带背景色）
        elements: 卡片主体元素列表（div / column_set / table 等）
        footer_text: 底部脚注 Markdown，如 "来源：[设计跟进表](url)"
        header_color: 标题背景色，可选 blue/wathet/turquoise/green/yellow/orange/red/carmine/violet/purple/indigo/grey

    Returns:
        (success: bool, message_id_or_error: str)
    """
    success, token = get_tenant_access_token(app_id, app_secret)
    if not success:
        return False, f"获取token失败: {token}"

    body = list(elements)

    if footer_text:
        body.append({"tag": "hr"})
        body.append({
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": footer_text,
            },
        })

    card = {
        "config": {"wide_screen_mode": False},
        "header": {
            "template": header_color,
            "title": {
                "tag": "plain_text",
                "content": header_title,
            },
        },
        "elements": body,
    }

    url = "https://open.feishu.cn/open-apis/im/v1/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}
    payload = {"receive_id": chat_id, "msg_type": "interactive", "content": json.dumps(card, ensure_ascii=False)}
    receive_id_type = "chat_id" if chat_id.startswith("oc_") else "open_id"

    try:
        resp = requests.post(f"{url}?receive_id_type={receive_id_type}", json=payload, headers=headers, timeout=15)
        data = resp.json()
        if data.get("code") == 0:
            msg_id = data.get("data", {}).get("message_id", "")
            return True, msg_id
        return False, f"卡片发送失败: {data.get('msg', '未知错误')} (code: {data.get('code')})"
    except Exception as e:
        return False, f"卡片发送异常: {e}"


def file_type_for_name(filename: str) -> str:
    """根据文件名后缀返回飞书 file_type 枚举值"""
    ext = os.path.splitext(filename)[1].lower()
    return {
        ".mp4": "mp4",
        ".pdf": "pdf",
        ".doc": "doc",
        ".docx": "doc",
        ".xls": "xls",
    }.get(ext, "stream")  # .xlsx 等用 stream 类型


def upload_file(file_path: str, file_type: str = None, app_id: str = None, app_secret: str = None) -> tuple:
    """上传文件到飞书，返回 (success, file_key 或错误信息)

    Args:
        file_path: 本地文件路径
        file_type: 飞书文件类型枚举。不传则根据后缀自动推断。
          常用值: stream(通用), mp4, pdf, doc, xls, opus
    Returns:
        (success: bool, file_key_or_error: str)
    """
    success, token = get_tenant_access_token(app_id, app_secret)
    if not success:
        return False, f"获取token失败: {token}"

    url = "https://open.feishu.cn/open-apis/im/v1/files"
    file_name = os.path.basename(file_path)
    if not file_type:
        file_type = file_type_for_name(file_name)

    # 使用 MultipartEncoder 构造符合飞书要求的 multipart/form-data
    from requests_toolbelt import MultipartEncoder

    with open(file_path, "rb") as f:
        form = MultipartEncoder({
            "file_type": file_type,
            "file_name": file_name,
            "file": (file_name, f, "application/octet-stream"),
        })
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": form.content_type,
        }
        resp = requests.post(url, headers=headers, data=form, timeout=30)

    data = resp.json()
    if data.get("code") == 0:
        file_key = data.get("data", {}).get("file_key", "")
        return True, file_key
    return False, f"上传失败: {data.get('msg', '')} (code: {data.get('code')})"


def send_file(chat_id: str, file_key: str, app_id: str = None, app_secret: str = None) -> tuple:
    """发送文件消息

    Args:
        chat_id: 群聊 chat_id 或用户 open_id
        file_key: 上传后获取的文件 key
    Returns:
        (success: bool, message: str)
    """
    success, token = get_tenant_access_token(app_id, app_secret)
    if not success:
        return False, f"获取token失败: {token}"

    url = "https://open.feishu.cn/open-apis/im/v1/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"}
    content = json.dumps({"file_key": file_key}, ensure_ascii=False)
    payload = {"receive_id": chat_id, "msg_type": "file", "content": content}
    receive_id_type = "open_id" if chat_id.startswith("ou_") else "chat_id"

    try:
        resp = requests.post(f"{url}?receive_id_type={receive_id_type}", json=payload, headers=headers, timeout=15)
        data = resp.json()
        if data.get("code") == 0:
            return True, "发送成功"
        return False, f"发送失败: {data.get('msg', '')} (code: {data.get('code')})"
    except Exception as e:
        return False, f"发送异常: {e}"
