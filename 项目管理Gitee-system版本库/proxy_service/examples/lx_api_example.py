# -*- coding: utf-8 -*-
"""
领星API服务站 — 局域网调用示例

在【其他局域网主机】上运行本脚本即可调用部署好的领星API代理服务。

前置：
    1. 服务端已部署（Docker: docker compose up -d），确认局域网 IP，
       如 http://192.168.1.100:5000
    2. 服务端已通过 /api/auth/login 完成领星自动登录（或在下面调用一次）

用法:
    python lx_api_example.py                      # 默认连接 http://127.0.0.1:7788
    python lx_api_example.py --server http://192.168.1.100:7788
    python lx_api_example.py --register --login   # 先注册/登录，再演示完整流程

环境变量（可选）:
    LX_SERVER=http://192.168.1.100:7788
    LX_USER=my_user / LX_PASS=my_pass
    LX_ACCOUNT=xiazhanggui / LX_ACCOUNT_PASS=xxx   # 领星账号
"""
import argparse
import json
import os
import sys

import requests


def _req(method: str, server: str, path: str, body=None, headers=None, timeout: int = 600):
    url = f"{server}{path}"
    resp = requests.request(method, url, json=body, headers=headers, timeout=timeout)
    try:
        data = resp.json()
    except ValueError:
        raise RuntimeError(f"非 JSON 响应: {resp.status_code} {resp.text[:200]}")
    return data


def print_json(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


# ═══════════════ 用户管理（增删改查） ═══════════════

def user_register(server, user_id, password):
    r = _req("POST", server, "/api/user/register", {"user_id": user_id, "password": password})
    print(f"[注册] {r}")
    return r


def user_login(server, user_id, password):
    r = _req("POST", server, "/api/user/login", {"user_id": user_id, "password": password})
    print(f"[登录] user_token={r.get('user_token', '')[:12]}...")
    return r


def user_info(server, headers):
    r = _req("GET", server, "/api/user/info", headers=headers)
    print(f"[查-用户信息] {r}")
    return r


def user_list(server, headers):
    r = _req("GET", server, "/api/user/list", headers=headers)
    print(f"[查-用户列表] count={r.get('count')}")
    return r


def user_update(server, headers, **fields):
    r = _req("POST", server, "/api/user/update", fields, headers=headers)
    print(f"[改] {r}")
    return r


def user_delete(server, headers, target):
    r = _req("POST", server, "/api/user/delete", {"user_id": target}, headers=headers)
    print(f"[删] {r}")
    return r


# ═══════════════ 领星登录态 ═══════════════

def auth_login(server, headers, username, password):
    """提供一次领星账号密码，服务端自动登录并保存登录态"""
    print(f"[领星登录] 账号 {username} ...")
    print(f"          提示：headless 自动登录需 1-3 分钟（填表→登录→处理弹窗→捕获 token），请耐心等待...")
    r = _req("POST", server, "/api/auth/login",
             {"username": username, "password": password}, headers=headers, timeout=900)
    print(f"[领星登录] {r}")
    return r


def token_check(server, headers):
    r = _req("GET", server, "/api/token/check", headers=headers)
    print(f"[登录态检查] {r}")
    return r


# ═══════════════════ 多领星账号管理 ═══════════════════

def auth_accounts(server, headers):
    """列出当前用户已绑定的领星账号"""
    r = _req("GET", server, "/api/auth/accounts", headers=headers)
    print(f"[账号列表] 当前={r.get('current_account')}")
    for a in r.get("accounts", []):
        mark = "★" if a.get("is_current") else " "
        print(f"  {mark} company_id={a['company_id']} username={a['username']} "
              f"uid={a.get('uid')} token={a.get('has_token')}")
    return r


def auth_switch(server, headers, company_id):
    """切换当前领星账号"""
    r = _req("POST", server, "/api/auth/switch", {"company_id": company_id}, headers=headers)
    print(f"[切换账号] {r}")
    return r


# ═══════════════ 代理调用 ═══════════════

def call_api(server, headers, url, body, auto_pagination=False):
    """调用领星接口（认证/刷新/翻页由服务端处理）"""
    r = _req("POST", server, "/api/proxy",
             {"url": url, "body": body, "auto_pagination": auto_pagination},
             headers=headers, timeout=600)
    return r


def show_online_demo(server, headers):
    """演示：获取在线商品列表（单页）"""
    r = call_api(server, headers,
                 "https://gw.lingxingerp.com/listing-api/api/product/showOnline",
                 {"offset": 0, "length": 3})
    data = r.get("data") or []
    print(f"[代理调用] success={r.get('success')} total={r.get('total')} 本次返回={len(data)} 条")
    if data:
        print(f"  示例商品: ASIN={data[0].get('asin')} MSKU={data[0].get('msku')} "
              f"标题={str(data[0].get('item_name'))[:30]}")
    return r


def full_pagination_demo(server, headers):
    """演示：自动翻页拉全量（建议小心，数据量大）"""
    r = call_api(server, headers,
                 "https://gw.lingxingerp.com/listing-api/api/product/showOnline",
                 {"offset": 0, "length": 200, "search_field": "msku", "exact_search": 1},
                 auto_pagination=True)
    print(f"[全量拉取] success={r.get('success')} total={r.get('total')} "
          f"pages={r.get('pages')} 条数={len(r.get('data') or [])}")
    return r


# ═══════════════ 数据查询 ═══════════════

def query_data(server, headers, account):
    r = _req("GET", server, f"/api/data/tables", headers=headers)
    print(f"[数据表] {r}")
    r2 = _req("GET", server, f"/api/data/query?account={account}&limit=3", headers=headers)
    print(f"[数据查询] {r2}")
    return r2


# ═══════════════════ UPC 透明计划（接口库条目：UPC列表 / UPC写备注）═══════════════════

UPC_LIST_URL = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList"
UPC_EDIT_URL = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/editRemarkInfo"


def upc_list(server, headers, offset=0, length=100, search_code=""):
    """读 UPC 池（分页）。search_code 传 UPC 码可精确查单条。length 最小 20。"""
    body = {
        "offset": offset, "length": length,
        "search_date_type": 1,
        "sort_field": "gmt_create", "sort_type": "desc",
        "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
    }
    if search_code:
        body["search_code"] = search_code
    r = _req("POST", server, "/api/proxy",
             {"url": UPC_LIST_URL, "method": "GET", "body": body},
             headers=headers, timeout=120)
    print(f"[UPC列表] success={r.get('success')} total={r.get('total')} 返回={len(r.get('data') or [])} 条")
    for it in (r.get("data") or [])[:3]:
        print(f"    id={it.get('id')} UPC={it.get('commodity_code')} "
              f"remark={str(it.get('remark'))[:40]} 状态={it.get('is_used_desc')}")
    return r


def upc_edit_remark(server, headers, upc_id, remark, commodity_code=""):
    """给 UPC 写备注（=ASIN，用于透明计划配对）。⚠️ 写操作，谨慎执行。

    upc_id 优先（来自 upc_list 返回的 id）；拿不到 id 时传 commodity_code(UPC码)。
    """
    body = {"id": upc_id, "remark": remark,
            "req_time_sequence": "/api/module/listingPublish/upc.manager/editRemarkInfo$$1"}
    if commodity_code:
        body = {"commodity_code": commodity_code, "remark": remark,
                "req_time_sequence": "/api/module/listingPublish/upc.manager/editRemarkInfo$$1"}
    r = _req("POST", server, "/api/proxy",
             {"url": UPC_EDIT_URL, "method": "POST", "body": body},
             headers=headers, timeout=120)
    print(f"[UPC写备注] success={r.get('success')} message={r.get('message')}")
    return r


def main():
    parser = argparse.ArgumentParser(description="领星API服务站局域网调用示例")
    parser.add_argument("--server", default=os.getenv("LX_SERVER", "http://127.0.0.1:7788"))
    parser.add_argument("--user", default=os.getenv("LX_USER", "demo_user"))
    parser.add_argument("--pass", dest="password", default=os.getenv("LX_PASS", "demo123"))
    parser.add_argument("--register", action="store_true", help="先注册账号")
    parser.add_argument("--lx-account", default=os.getenv("LX_ACCOUNT", "xiazhanggui"))
    parser.add_argument("--lx-pass", dest="lx_pass", default=os.getenv("LX_ACCOUNT_PASS", "123amazonc."))
    parser.add_argument("--no-lx-login", action="store_true", help="跳过领星登录（服务端已有登录态）")
    parser.add_argument("--switch", default=None, help="切换到指定领星账号 company_id")
    parser.add_argument("--upc-search", default="", help="UPC列表按 UPC 码精确查询（可选）")
    parser.add_argument("--upc-id", type=int, default=None, help="UPC写备注：UPC 条目 id（来自列表）")
    parser.add_argument("--upc-remark", default=None, help="UPC写备注：要写入的备注内容（=ASIN）")
    args = parser.parse_args()

    print("=" * 60)
    print(f"领星API服务站 调用示例  →  {args.server}")
    print("=" * 60)

    # 1. 注册 + 登录（获取用户自身鉴权）
    if args.register:
        user_register(args.server, args.user, args.password)
    r = user_login(args.server, args.user, args.password)
    if not r.get("success"):
        print("[错误] 登录失败，请先 --register 或检查账号密码")
        sys.exit(1)
    headers = {"X-User-Id": args.user, "X-User-Token": r["user_token"]}

    # 2. 用户信息/列表
    user_info(args.server, headers)
    user_list(args.server, headers)

    # 3. 领星自动登录（服务端已登录过可跳过）
    if not args.no_lx_login:
        auth_login(args.server, headers, args.lx_account, args.lx_pass)
    token_check(args.server, headers)

    # 3.5 多领星账号：列出已绑定账号；可 --switch 指定切换
    auth_accounts(args.server, headers)
    if args.switch:
        auth_switch(args.server, headers, args.switch)

    # 4. 代理调用示例
    show_online_demo(args.server, headers)

    # 4.5 UPC 透明计划示例（只读查询默认执行；写备注需显式 --upc-id + --upc-remark）
    upc_list(args.server, headers, search_code=args.upc_search)
    if args.upc_id is not None and args.upc_remark:
        upc_edit_remark(args.server, headers, args.upc_id, args.upc_remark)
    elif args.upc_id is not None or args.upc_remark:
        print("[提示] UPC写备注需同时提供 --upc-id 和 --upc-remark 才会执行（写操作请谨慎）")

    # 5. 数据表/数据查询（company_id 从登录返回获得）
    acct = os.getenv("LX_COMPANY_ID", "90136117059997696")
    query_data(args.server, headers, acct)

    print("\n" + "=" * 60)
    print("调用演示完成！完整 API 清单见 README-API.md")
    print("=" * 60)


if __name__ == "__main__":
    main()
