"""有头浏览器 UPC 配对（检查点模式，全自动填备注）

交互方式（已确认）：
    点击表格行内 td.col_9（备注列）→ 弹出层出现 textarea → 填入 ASIN → 保存

每个步骤打印检查点，方便定位问题。保存后通过 getList 回读验证。

用法：
    $env:AK_FULL_COOKIE='...'
    python scripts/upc_ui_pair.py [UPC ASIN [UPC ASIN ...]]
"""

import os
import sys
import time

import requests
from playwright.sync_api import sync_playwright


def step(tag: str, msg: str):
    print(f"[检查点] {tag}: {msg}", flush=True)


def parse_cookies(cookie_header: str) -> list:
    result = []
    for pair in cookie_header.split(";"):
        if "=" not in pair:
            continue
        name, value = pair.strip().split("=", 1)
        if name:
            result.append({"name": name, "value": value, "domain": ".huizhixin.lingxing.com", "path": "/"})
    return result


def page_snapshot(page) -> dict:
    try:
        url = page.url
        title = page.title()
    except Exception:
        url, title = "?", "?"
    body = ""
    try:
        body = page.evaluate("document.body ? document.body.innerText : ''")
    except Exception:
        pass
    return {"url": url, "body_len": len(body),
            "has_未使用": "未使用" in body, "has_首页": "首页" in body,
            "has_请输入账号": "请输入账号" in body, "has_验证": "验证" in body}


def verify_remark(cookie_header: str, upc: str) -> None:
    """通过 getList 回读 UPC 备注，验证是否写入成功"""
    if not cookie_header:
        return
    try:
        tok = cookie_header.split("authToken=")[1].split(";")[0].replace("%2F", "/").replace("%2B", "+")
        h = {
            "accept": "application/json, text/plain, */*",
            "ak-client-type": "web",
            "ak-origin": "https://huizhixin.lingxing.com",
            "auth-token": tok,
            "x-ak-company-id": "90136117059997696",
            "x-ak-env-key": "huizhixin",
            "x-ak-language": "zh",
            "x-ak-platform": "1",
            "x-ak-request-source": "erp",
            "x-ak-uid": "11054904",
            "x-ak-version": "3.8.9.3.0.005",
            "x-ak-zid": "1",
            "referer": "https://huizhixin.lingxing.com/erp/upcManage",
            "user-agent": "Mozilla/5.0",
            "Cookie": cookie_header,
        }
        r = requests.get(
            "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList",
            params={"offset": 0, "length": 20, "search_code": upc, "search_date_type": 1,
                    "sort_field": "gmt_create", "sort_type": "desc",
                    "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7"},
            headers=h, timeout=20,
        )
        items = (r.json().get("data") or {}).get("list") or []
        target = next((i for i in items if i.get("commodity_code") == upc), None)
        if target:
            step("验证", f"UPC {upc} 备注={target.get('remark')!r} 状态={target.get('is_used_desc')}")
        else:
            step("验证", "接口未查到该 UPC")
    except Exception as e:
        step("验证", f"失败: {e}")


def main() -> int:
    args = sys.argv[1:]
    pairs = []
    for i in range(0, len(args) - 1, 2):
        pairs.append((args[i], args[i + 1]))
    if not pairs:
        pairs = [("730198720076", "B0FR99SCSP"), ("730198720069", "B0GXVTYSKJ")]

    cookie_header = os.environ.get("AK_FULL_COOKIE", "")
    proxy_url = os.environ.get("PROXY_URL", "http://127.0.0.1:7897")
    api_calls = []
    home = "https://huizhixin.lingxing.com/erp/upcManage"

    step("启动", f"目标配对: {pairs}")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
        )
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
            proxy={"server": proxy_url},
        )
        step("代理", f"浏览器走本地代理 {proxy_url}（CDN 资源需要）")
        if cookie_header:
            cookies = parse_cookies(cookie_header)
            context.add_cookies(cookies)
            step("Cookie", f"注入 {len(cookies)} 个")

        def on_request(request):
            if "/api/" in request.url and "upc" in request.url.lower():
                entry = {"method": request.method, "url": request.url}
                try:
                    if request.method in ("POST", "PUT"):
                        entry["post_data"] = (request.post_data or "")[:500]
                except Exception:
                    pass
                api_calls.append(entry)

        context.on("request", on_request)
        page = context.new_page()
        page.goto(home, timeout=60000, wait_until="domcontentloaded")

        # ── 登录（检查点式） ──
        logged_in = False
        for i in range(180):
            snap = page_snapshot(page)
            logged_in = "erp" in snap["url"] and (snap["has_未使用"] or snap["has_首页"])
            if logged_in:
                step("登录", f"成功 url={snap['url']}")
                break
            if i % 10 == 0:
                step("页面状态", f"url={snap['url']} body_len={snap['body_len']} 未使用={snap['has_未使用']} 请输入账号={snap['has_请输入账号']}")
                if snap["has_请输入账号"]:
                    step("登录页", "请在弹出的浏览器窗口手动登录领星")
            time.sleep(1)
        if not logged_in:
            step("登录", "失败：180 秒内未进入领星")
            context.close()
            return 1

        try:
            page.wait_for_selector(".vxe-body--row, tr", timeout=60000)
        except Exception as e:
            step("表格", f"等待超时: {e}")
        time.sleep(3)

        def click_reset():
            try:
                reset = page.locator("text=重置").first
                for _ in range(15):
                    try:
                        if reset.count() > 0 and reset.is_visible():
                            break
                    except Exception:
                        pass
                    time.sleep(0.5)
                if reset.count() > 0:
                    reset.click()
                    time.sleep(2)
                    step("重置", "已点击")
                    return True
            except Exception as e:
                step("重置", f"异常: {e}")
            step("重置", "未找到按钮")
            return False

        for upc, asin in pairs:
            step("配对", f"=== {upc} -> {asin} ===")
            click_reset()

            # 搜索
            try:
                boxes = page.locator("input.el-input__inner:not([readonly])")
                n = boxes.count()
                step("搜索", f"可编辑输入框数量={n}")
                for i in range(n):
                    b = boxes.nth(i)
                    try:
                        b.fill(upc)
                        b.press("Enter")
                        step("搜索", f"输入框{i} 填入 {upc} 并回车")
                        break
                    except Exception as e:
                        step("搜索", f"输入框{i} 失败: {e}")
            except Exception as e:
                step("搜索", f"异常: {e}")
            time.sleep(5)

            found = False
            try:
                found = page.evaluate("(u) => document.body.innerText.includes(u)", upc)
            except Exception:
                pass
            step("定位", f"页面找到 UPC={found}")
            if not found:
                step("配对", f"未找到 {upc}，跳过")
                continue

            # 定位行 + 点击备注单元格 col_9
            row = page.locator(".vxe-body--row").filter(has_text=upc).first
            cell = row.locator('td[colid="col_9"], td.col_9').first
            step("备注单元格", f"存在={cell.count() > 0}")
            if cell.count() > 0:
                cell.click()
                time.sleep(2)
                step("备注单元格", "已点击，等待 textarea 弹出")

            # 找 textarea（弹出层中的可见 textarea）
            textarea = None
            for _ in range(10):
                try:
                    candidates = page.locator("textarea:visible")
                    if candidates.count() > 0:
                        textarea = candidates.last
                        break
                except Exception:
                    pass
                time.sleep(1)
            if textarea is None:
                step("textarea", "未找到可见 textarea，请人工在浏览器中完成本次备注填写")
                try:
                    input("按回车继续处理下一个...")
                except EOFError:
                    time.sleep(5)
                continue

            step("textarea", f"已找到（数量>0），填入 {asin}")
            textarea.fill(asin)
            time.sleep(0.5)

            # 保存：优先回车；若无写请求则点确定/保存按钮
            before = len([c for c in api_calls if c["method"] in ("POST", "PUT")])
            textarea.press("Enter")
            time.sleep(3)
            wrote = len([c for c in api_calls if c["method"] in ("POST", "PUT")]) > before
            if not wrote:
                step("保存", "回车未触发写请求，尝试点'确定'")
                try:
                    ok = page.get_by_text("确定", exact=True).last
                    if ok.count() > 0:
                        ok.click()
                        time.sleep(3)
                except Exception:
                    pass
                wrote = len([c for c in api_calls if c["method"] in ("POST", "PUT")]) > before
            step("保存", "已触发写请求" if wrote else "未捕获到写请求（可能需人工保存）")

            # 打印本次新增写请求
            writes = [c for c in api_calls if c["method"] in ("POST", "PUT")]
            for c in writes:
                if c["url"].find("upc") >= 0:
                    step("写请求", f"{c['url'][:150]} payload={c.get('post_data','')}")

            verify_remark(cookie_header, upc)

        step("完成", "全部配对处理结束，浏览器保持打开供人工核对")
        try:
            input("按回车关闭浏览器...")
        except EOFError:
            time.sleep(20)
        context.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
