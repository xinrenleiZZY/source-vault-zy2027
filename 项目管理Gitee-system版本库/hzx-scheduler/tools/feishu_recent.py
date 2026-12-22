"""临时诊断：读取最近 2 小时运营群消息（仅用于排查重复发送）。"""
import datetime
import subprocess
import time

import requests

DB = "hzx-scheduler-db"
CHAT = "oc_d615b2c5c21953bafda816af386d2d81"


def main() -> None:
    subprocess.run(["docker", "start", DB], check=False, capture_output=True)
    time.sleep(3)
    try:
        out = subprocess.run(
            [
                "docker", "exec", DB, "psql", "-U", "hzx", "-d", "hzx_scheduler",
                "-t", "-A", "-F", "|", "-c",
                "SELECT app_id,app_secret FROM bot_accounts WHERE id='28e44b4e';",
            ],
            check=True, capture_output=True, text=True,
        )
    finally:
        subprocess.run(["docker", "stop", DB], check=False, capture_output=True)

    app_id, app_secret = out.stdout.strip().split("|", 1)
    token_resp = requests.post(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        json={"app_id": app_id, "app_secret": app_secret},
        timeout=20,
    ).json()
    token = token_resp.get("tenant_access_token")
    if not token:
        print("token error:", token_resp.get("code"), token_resp.get("msg"))
        return

    now = datetime.datetime.now(datetime.timezone.utc)
    start = int((now - datetime.timedelta(hours=2)).timestamp())
    end = int((now + datetime.timedelta(hours=1)).timestamp())
    resp = requests.get(
        "https://open.feishu.cn/open-apis/im/v1/messages",
        params={
            "container_id_type": "chat",
            "container_id": CHAT,
            "start_time": start,
            "end_time": end,
            "sort_type": "ByCreateTimeAsc",
            "page_size": 50,
        },
        headers={"Authorization": f"Bearer {token}"},
        timeout=25,
    ).json()
    if resp.get("code") != 0:
        print("messages error:", resp.get("code"), resp.get("msg"))
        return

    china = datetime.timezone(datetime.timedelta(hours=8))
    for item in resp.get("data", {}).get("items", []):
        ts = datetime.datetime.fromtimestamp(
            int(item["create_time"]) / 1000, tz=china
        ).strftime("%m-%d %H:%M:%S.%f")[:-3]
        content = " ".join(str(item.get("body", {}).get("content", "")).split())
        print(f"{ts} | {item.get('sender', {}).get('id')} | {content[:110]}")


if __name__ == "__main__":
    main()
