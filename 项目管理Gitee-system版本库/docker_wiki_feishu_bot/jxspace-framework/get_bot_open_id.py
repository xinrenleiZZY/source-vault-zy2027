"""
获取飞书机器人（自建应用）的 open_id
用于在发送消息时 @ 该机器人
"""
import requests

# ===== 配置 =====
# 替换为目标机器人的 App ID 和 App Secret
APP_ID = "cli_a9241b2e53b89cc5"
APP_SECRET = "***REDACTED***"


def get_tenant_access_token(app_id: str, app_secret: str) -> tuple:
    """获取 tenant_access_token"""
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    resp = requests.post(url, json={"app_id": app_id, "app_secret": app_secret}, timeout=10)
    data = resp.json()
    if data.get("code") == 0:
        return True, data.get("tenant_access_token")
    return False, f"错误: {data.get('msg', '未知错误')} (code: {data.get('code')})"


def get_bot_open_id(app_id: str, app_secret: str) -> tuple:
    """获取机器人的 open_id"""
    success, result = get_tenant_access_token(app_id, app_secret)
    if not success:
        return False, result

    url = "https://open.feishu.cn/open-apis/bot/v3/info"
    headers = {"Authorization": f"Bearer {result}"}
    resp = requests.get(url, headers=headers, timeout=10)
    data = resp.json()

    if data.get("code") != 0:
        return False, f"API错误: {data.get('msg')} (code: {data.get('code')})"

    bot = data.get("bot", {})
    open_id = bot.get("open_id")
    if not open_id:
        return False, "响应中未包含 open_id"

    return True, {
        "open_id": open_id,
        "app_name": bot.get("app_name"),
        "activate_status": bot.get("activate_status"),
    }


if __name__ == "__main__":
    success, result = get_bot_open_id(APP_ID, APP_SECRET)
    if not success:
        print(f"❌ 获取失败: {result}")
    else:
        print(f"✅ 机器人名称: {result['app_name']}")
        print(f"✅ open_id: {result['open_id']}")
