# -*- coding: utf-8 -*-
"""登录页诊断：检查 iframe（验证码）和点击登录后的反应"""
import time
from playwright.sync_api import sync_playwright

pw = sync_playwright().start()
b = pw.chromium.connect_over_cdp("http://127.0.0.1:18800")
ctx = b.new_context(locale="zh-CN")
page = ctx.new_page()
page.goto("https://huizhixin.lingxing.com/login", wait_until="domcontentloaded", timeout=30000)
time.sleep(4)

f = page.locator("iframe").first
print("iframe src:", (f.get_attribute("src") or "")[:120])
print("iframe class:", (f.get_attribute("class") or "")[:80])
print("iframe id:", (f.get_attribute("id") or "")[:80])

page.locator('input[placeholder="手机号/用户名/邮箱"]').fill("xiazhanggui")
page.locator('input[placeholder="密码"]').fill("123amazonc.")
page.locator("button:has-text('登录')").first.click()
print("clicked login")

for i in range(10):
    time.sleep(1)
    url = (page.url or "")
    err = ""
    for sel in [".el-form-item__error", ".el-message", ".el-message-box", ".captcha", "img[class*=captcha]"]:
        try:
            e = page.locator(sel).first
            if e.count() > 0 and e.is_visible():
                err = (e.inner_text() or "").strip()[:100]
                if err:
                    break
        except Exception:
            pass
    frames = len(page.frames)
    print(f"t+{i+1}s | url={url[:70]} | err={err!r} | frames={frames}")

page.screenshot(path="login_after_click.png")
ctx.close()
pw.stop()
print("done")
