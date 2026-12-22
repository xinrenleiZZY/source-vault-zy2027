"""
飞书消息发送测试脚本
"""
from feishu_api_bot import send_text

# ===== 测试参数 =====
# 群聊 chat_id（固定在代码中，免去复制粘贴）
# CHAT_ID = "oc_d615b2c5c21953bafda816af386d2d81"

# 测试群聊 chat_id（固定在代码中，免去复制粘贴）
CHAT_ID = "oc_f57489fe7119d84bcb45567432bb8ae7"


# 二号虾掌柜 open_id
OPENCLAW_OPEN_ID = "ou_76619b375ed061a3cc8ff3c39387c28f"

# 📌 OpenClaw 机器人信息 open_id：应用名称: 虾掌柜 
# OPENCLAW_OPEN_ID = "ou_8dc83f7b26d67387804f1fd33dec0360"
# 触发者机器人 open_id
BOT_OPEN_ID = "ou_e74a526ec3d8eca74236a24b1b5ef396"
# 用户 open_id
USER_OPEN_ID = "ou_330483c2e9a813a8deabcd1f4794b924"


def test_normal():
    print("测试1: 普通文本（无 @）")
    ok, msg = send_text(CHAT_ID, "这是一条普通文本消息")
    print(f"  {'✅' if ok else '❌'} {msg}")


def test_at_bot():
    print("测试2: @ 二号虾掌柜")
    ok, msg = send_text(CHAT_ID, "你好，@二号虾掌柜", at_user_ids=[OPENCLAW_OPEN_ID])
    print(f"  {'✅' if ok else '❌'} {msg}")


def test_at_user():
    print("测试3: @ 飞书用户")
    ok, msg = send_text(CHAT_ID, "你好，@用户", at_user_ids=[USER_OPEN_ID])
    print(f"  {'✅' if ok else '❌'} {msg}")


def test_at_multiple():
    print("测试4: 同时 @ 多个")
    ok, msg = send_text(CHAT_ID, "大家好", at_user_ids=[OPENCLAW_OPEN_ID, BOT_OPEN_ID])
    print(f"  {'✅' if ok else '❌'} {msg}")


if __name__ == "__main__":
    print("=" * 50)
    print("飞书消息发送测试")
    print("=" * 50)

    test_normal()
    test_at_bot()
    test_at_user()
    test_at_multiple()

    print("=" * 50)
    print("测试完毕")
