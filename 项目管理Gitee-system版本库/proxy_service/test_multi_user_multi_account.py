# -*- coding: utf-8 -*-
"""
多用户多账号联调测试

场景：3 个代理用户 × 2 个领星账号（运营 / 采购）

覆盖：
  1. 多用户注册 / 登录 / 鉴权
  2. 多领星账号绑定（同一账号可被多个用户共享；含二次验证码半自动提交）
  3. 3 个用户同时并发调用（不同账号 + 共享账号）
  4. 不同 URL 的请求情况（合法接口 / 不同业务模块 / 非法 URL / GET 透传）
  5. 多账号切换（u_dual 在 运营↔采购 之间切换）
  6. 结果能否成功返回给每个用户（含配额 / 日志 / 独立浏览器状态）

用法：
  python test_multi_user_multi_account.py                     # 首次运行（含领星绑定）
  python test_multi_user_multi_account.py --skip-lx-login     # 复用已有绑定，只测代理与并发
  python test_multi_user_multi_account.py --server http://192.168.1.100:5000
  二次验证码可用环境变量 LX_2FA_CODE=xxxxxx 直接提供，否则交互输入。
"""
import argparse
import json
import os
import sys
import threading
import time

import requests

SERVER = os.getenv("LX_SERVER", "http://127.0.0.1:7788")

# ── 两个领星账号（可用环境变量覆盖）──
LX_ACCOUNTS = {
    "ops": {
        "label": "运营",
        "username": os.getenv("LX_ACCOUNT_OPS_USER", "xiazhanggui"),
        "password": os.getenv("LX_ACCOUNT_OPS_PASS", "123amazonc."),
    },
    "purchase": {
        "label": "采购",
        "username": os.getenv("LX_ACCOUNT_PUR_USER", "amazon-cg-LX"),
        "password": os.getenv("LX_ACCOUNT_PUR_PASS", "Dxo8Nn30d0123"),
    },
}

# ── 3 个代理用户 ──
USERS = ["u_ops", "u_purchase", "u_dual"]
USER_PASS = "test123456"

# ── 待测接口（不同 URL / 不同业务模块）──
API_SHOW_ONLINE = "https://gw.lingxingerp.com/listing-api/api/product/showOnline"
API_ADJUST_PRICING = "https://gw.lingxingerp.com/listing-api/api/product/getAdjustPricing"
API_TAG_LIST = "https://gw.lingxingerp.com/global-tag/global/tag/relation/getRelationTagList"


def _req(method, path, body=None, headers=None, timeout=900):
    resp = requests.request(method, f"{SERVER}{path}", json=body, headers=headers, timeout=timeout)
    try:
        return resp.status_code, resp.json()
    except ValueError:
        return resp.status_code, {"raw": resp.text[:500]}


def register_user(uid):
    code, r = _req("POST", "/api/user/register", {"user_id": uid, "password": USER_PASS})
    print(f"  [注册] {uid} -> {'OK' if r.get('success') else r.get('message')}")
    return r.get("success")


def login_user(uid):
    code, r = _req("POST", "/api/user/login", {"user_id": uid, "password": USER_PASS})
    if not r.get("success"):
        raise RuntimeError(f"用户 {uid} 登录失败: {r.get('message')}")
    return {"X-User-Id": uid, "X-User-Token": r["user_token"]}


def bind_lx(headers, acct_key):
    acct = LX_ACCOUNTS[acct_key]
    print(f"  [绑定领星] {acct['label']} ({acct['username']}) 自动登录中，约 1-3 分钟 ...")
    code, r = _req("POST", "/api/auth/login",
                   {"username": acct["username"], "password": acct["password"]},
                   headers=headers, timeout=1200)
    # 二次验证：需要人工提交手机/邮箱验证码
    if r.get("two_factor_required") or r.get("error") == "two_factor_required":
        masked = r.get("masked_contact", "绑定手机/邮箱")
        print(f"  [二次验证] 验证码已发送至 {masked}")
        verify_session = r.get("verify_session")
        sms = os.getenv("LX_2FA_CODE", "").strip()
        if not sms:
            try:
                sms = input("  请输入收到的验证码: ").strip()
            except EOFError:
                sms = ""
        if not sms:
            raise RuntimeError("未提供二次验证码，无法完成绑定")
        code2, r2 = _req("POST", "/api/auth/verify",
                         {"verify_session": verify_session, "code": sms},
                         headers=headers, timeout=300)
        if not r2.get("success"):
            raise RuntimeError(f"二次验证失败: {r2.get('message')}")
        print(f"  [绑定领星] OK company_id={r2.get('company_id')} uid={r2.get('uid')}")
        return r2.get("company_id")
    if not r.get("success"):
        raise RuntimeError(f"绑定失败: {r.get('message')}")
    print(f"  [绑定领星] OK company_id={r.get('company_id')} uid={r.get('uid')} "
          f"token={str(r.get('token'))[:14]}...")
    return r.get("company_id")


def list_accounts(headers):
    code, r = _req("GET", "/api/auth/accounts", headers=headers)
    return r


def switch_account(headers, company_id):
    code, r = _req("POST", "/api/auth/switch", {"company_id": company_id}, headers=headers)
    return r


def proxy_call(headers, url, body=None, method="POST", auto_pagination=False, timeout=600):
    payload = {"url": url, "body": body or {}, "auto_pagination": auto_pagination}
    if method and method != "POST":
        payload["method"] = method
    code, r = _req("POST", "/api/proxy", payload, headers=headers, timeout=timeout)
    return r


def run_concurrent(calls):
    """calls: [(headers, url, body, method), ...] 并发执行"""
    barrier = threading.Barrier(len(calls))
    results = [None] * len(calls)

    def worker(i, headers, url, body, method):
        try:
            barrier.wait(timeout=60)
        except threading.BrokenBarrierError:
            pass
        t0 = time.time()
        try:
            r = proxy_call(headers, url, body, method=method)
            results[i] = {"ok": True, "elapsed": round(time.time() - t0, 2), "resp": r}
        except Exception as e:
            results[i] = {"ok": False, "elapsed": round(time.time() - t0, 2), "error": str(e)}

    threads = [threading.Thread(target=worker, args=(i,) + c) for i, c in enumerate(calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def main():
    global SERVER
    parser = argparse.ArgumentParser(description="多用户多账号联调测试")
    parser.add_argument("--server", default=SERVER, help="代理服务地址")
    parser.add_argument("--skip-lx-login", action="store_true", help="跳过领星账号绑定（复用已有登录态）")
    args = parser.parse_args()

    SERVER = args.server.rstrip("/")

    checks = []

    def check(name, ok, detail=""):
        checks.append((name, ok, detail))
        print(f"   [{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))

    print("=" * 70)
    print(f"多用户多账号联调测试   服务: {SERVER}")
    print("=" * 70)

    # ── 0. 健康检查 ──
    code, r = _req("GET", "/health", timeout=30)
    check("服务健康", code == 200 and r.get("success") is not None,
          f"status={r.get('status')} redis={r.get('redis')} browser={r.get('browser')}")

    # ── 1. 注册 + 登录 3 个用户 ──
    print("\n[步骤1] 注册并登录 3 个代理用户")
    headers = {}
    for uid in USERS:
        register_user(uid)
        headers[uid] = login_user(uid)
    check("3 用户均登录成功", all(headers.values()))

    # ── 2. 绑定领星账号 ──
    company_ids = {}
    company_unames = {}
    if not args.skip_lx_login:
        print("\n[步骤2] 绑定领星账号（首次登录 1-3 分钟/账号，请耐心等待）")
        for uid, acct_key in [
            ("u_ops", "ops"),            # 用户1 → 运营
            ("u_purchase", "purchase"),  # 用户2 → 采购
            ("u_dual", "ops"),           # 用户3 → 运营（与用户1 共享同一账号）
            ("u_dual", "purchase"),      # 用户3 → 采购（第二个账号，测试多账号）
        ]:
            try:
                cid = bind_lx(headers[uid], acct_key)
                company_ids.setdefault(uid, {})[acct_key] = cid
                company_unames.setdefault(uid, {})[acct_key] = LX_ACCOUNTS[acct_key]["username"]
            except Exception as e:
                print(f"  [绑定失败] {uid} + {LX_ACCOUNTS[acct_key]['label']}: {e}")
                company_ids.setdefault(uid, {})[acct_key] = ""
        check("u_ops 绑定运营", bool(company_ids.get("u_ops", {}).get("ops")))
        check("u_purchase 绑定采购", bool(company_ids.get("u_purchase", {}).get("purchase")))
        check("u_dual 绑定双账号", bool(company_ids.get("u_dual", {}).get("ops"))
              and bool(company_ids.get("u_dual", {}).get("purchase")))
    else:
        print("\n[步骤2] 跳过领星绑定，读取已绑定账号")
        for uid in USERS:
            r = list_accounts(headers[uid])
            for acct in r.get("accounts", []):
                for k, v in LX_ACCOUNTS.items():
                    if acct.get("username") == v["username"]:
                        company_ids.setdefault(uid, {})[k] = acct["company_id"]
                        company_unames.setdefault(uid, {})[k] = acct["username"]
        check("已绑定账号读取", any(company_ids.values()))

    # ── 3. 账号列表核对 ──
    print("\n[步骤3] 核对各用户绑定的账号")
    for uid in USERS:
        r = list_accounts(headers[uid])
        accts = r.get("accounts", [])
        detail = "；".join(f"{a['username']}({'当前' if a.get('is_current') else '备用'})" for a in accts) or "无"
        check(f"{uid} 账号列表", r.get("success") and len(accts) >= 1, detail)

    # ── 4. 3 用户并发调用 ──
    print("\n[步骤4] 3 用户并发调用（不同账号 + 共享账号，同时发出）")
    ops_uname = company_unames.get("u_dual", {}).get("ops", "")
    if ops_uname:
        switch_account(headers["u_dual"], ops_uname)
    labels = ["u_ops→运营", "u_purchase→采购", "u_dual→运营(共享)"]
    calls = [
        (headers["u_ops"], API_SHOW_ONLINE, {"offset": 0, "length": 3}, "POST"),
        # 采购账号无 Listing 权限，用其有权限的标签接口验证
        (headers["u_purchase"], API_TAG_LIST, {"bindDetail": []}, "POST"),
        (headers["u_dual"], API_SHOW_ONLINE, {"offset": 0, "length": 3}, "POST"),
    ]
    results = run_concurrent(calls)
    for i, name in enumerate(labels):
        r = results[i]
        if r.get("ok") and r["resp"].get("success"):
            data = r["resp"].get("data") or []
            first = data[0].get("asin") if data else "-"
            check(f"并发 {name}", True,
                  f"total={r['resp'].get('total')} 返回{len(data)}条 首条ASIN={first} 耗时{r['elapsed']}s")
        elif r.get("ok"):
            check(f"并发 {name}", True,
                  f"已返回结果(业务失败): {str(r['resp'].get('message'))[:80]} 耗时{r['elapsed']}s")
        else:
            check(f"并发 {name}", False, str(r.get("error"))[:120])
    op_resp = results[0]["resp"] if results[0].get("ok") else {}
    pr_resp = results[1]["resp"] if results[1].get("ok") else {}
    different = (op_resp.get("data") or []) != (pr_resp.get("data") or [])
    check("运营/采购数据隔离", different, "两账号返回的商品数据不同" if different else "数据相同或为空，需人工确认")

    # ── 5. 多账号切换 ──
    print("\n[步骤5] 多账号切换（u_dual 运营<->采购，按领星用户名切换）")
    pur_uname = company_unames.get("u_dual", {}).get("purchase", "")
    if ops_uname and pur_uname:
        switch_account(headers["u_dual"], pur_uname)
        r = proxy_call(headers["u_dual"], API_TAG_LIST, {"bindDetail": []})
        check("切换→采购后调用(标签接口)", r.get("success"), f"total={r.get('total')} msg={str(r.get('message'))[:60]}")
        switch_account(headers["u_dual"], ops_uname)
        r = proxy_call(headers["u_dual"], API_SHOW_ONLINE, {"offset": 0, "length": 3})
        check("切换→运营后调用(商品接口)", r.get("success"), f"total={r.get('total')} msg={str(r.get('message'))[:60]}")
    else:
        check("u_dual 双账号切换", False, "缺少账号用户名，请先完成双账号绑定")

    # ── 6. 不同 URL 的请求情况 ──
    print("\n[步骤6] 不同 URL 请求情况（u_ops 运营账号）")
    H = headers["u_ops"]
    for name, url, body in [
        ("在线商品 showOnline", API_SHOW_ONLINE, {"offset": 0, "length": 3}),
        ("调整定价 getAdjustPricing", API_ADJUST_PRICING, {}),
        ("标签 getRelationTagList", API_TAG_LIST, {}),
        ("非法协议 ftp://", "ftp://invalid.host/x", {}),
        ("空 URL", "", {}),
    ]:
        r = proxy_call(H, url, body)
        returned = isinstance(r, dict) and "success" in r
        check(f"URL[{name}] 结果返回", returned,
              f"success={r.get('success')} total={r.get('total')} msg={str(r.get('message'))[:70]}")
    # GET 方法 + 非领星 URL（透传测试，转发到本服务 /health，避免向第三方泄露 token）
    r = proxy_call(H, f"{SERVER}/health", {}, method="GET")
    check("GET+非领星URL(/health)", isinstance(r, dict) and "success" in r,
          f"resp={json.dumps(r, ensure_ascii=False)[:100]}")

    # ── 7. 配额 / 日志 / 独立浏览器 ──
    print("\n[步骤7] 配额、日志与账号独立浏览器")
    code, r = _req("GET", "/api/quota", headers=H)
    check("配额查询", r.get("success"), json.dumps(r.get("quota", {}), ensure_ascii=False))
    code, r = _req("GET", "/api/logs?limit=5", headers=H)
    check("调用日志", r.get("success") and r.get("count", 0) >= 1, f"最近{r.get('count')}条")
    code, r = _req("GET", "/api/browser/status", headers=H)
    if r.get("success"):
        accts = r.get("accounts", {})
        check("账号独立浏览器", r.get("count", 0) >= 1,
              f"{r.get('count')}个浏览器 端口={[v['port'] for v in accts.values()]}")
    else:
        check("账号独立浏览器", False, str(r.get("message", ""))[:80])

    # ── 汇总 ──
    passed = sum(1 for _, ok, _ in checks if ok)
    print("\n" + "=" * 70)
    print(f"测试完成: {passed}/{len(checks)} 项通过")
    for name, ok, detail in checks:
        print(f"  {'✓ PASS' if ok else '✗ FAIL'}  {name}")
    print("=" * 70)
    sys.exit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()
