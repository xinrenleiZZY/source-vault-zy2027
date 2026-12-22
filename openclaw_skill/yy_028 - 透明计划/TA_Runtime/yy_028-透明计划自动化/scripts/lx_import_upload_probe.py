# -*- coding: utf-8 -*-
"""领星「导入商品」弹窗上传控件探测 + 上传方式测试

目的：确认步骤7领星导入弹窗的上传控件形态，判断走哪种上传方式：
  A) 标准 <input type="file">          -> set_input_files 直接赋值（方式1，不弹窗）
  B) 自定义上传按钮 / shadow DOM       -> expect_file_chooser 拦截（方式2/3，不弹窗）
  C) 原生系统文件对话框                -> 需 PyAutoGUI（本脚本不测）

用法：
    python scripts/lx_import_upload_probe.py [文件路径] [--dry]

默认文件：data/output_2/导入透明计划商品-Easyplay-20260908.xlsx
"""
import asyncio
import os
import sys

from playwright.async_api import async_playwright

CDP_URL = "http://127.0.0.1:18800"
LX_URL = "https://huizhixin.lingxing.com/erp/transparencyManage"
DEFAULT_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "output_2", "导入透明计划商品-Easyplay-20260908.xlsx")


async def is_dialog_open(page):
    """判断导入弹窗（el-dialog / import-root）是否已打开"""
    for sel in (".el-dialog__wrapper.full-height", ".import-root"):
        try:
            if await page.locator(sel).count() > 0:
                if await page.locator(sel).first.is_visible():
                    return True
        except Exception:
            continue
    return False


async def main():
    # 修正参数解析：区分文件路径与 --dry
    dry = "--dry" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--dry"]
    file_path = args[0] if args else DEFAULT_FILE
    print(f"[探测] 目标文件: {file_path} (exists={os.path.exists(file_path)})")

    pw = await async_playwright().start()
    browser = await pw.chromium.connect_over_cdp(CDP_URL)
    try:
        ctx = browser.contexts[0]
        page = ctx.pages[0]
        print(f"[连接] 当前页面: {page.url}")

        # 导航到 transparencyManage
        if "transparencyManage" not in page.url:
            print("[导航] 跳转到 transparencyManage ...")
            await page.goto(LX_URL, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(2)
        print(f"[导航] 当前: {page.url}")

        # 步骤1：若弹窗未打开，点页面「导入商品」；已打开则复用
        dialog_open = await is_dialog_open(page)
        print(f"[弹窗] 导入弹窗已打开: {dialog_open}")
        if not dialog_open:
            import_btn = page.locator("text=导入商品")
            if await import_btn.count() > 0:
                await import_btn.first.click()
                print("[点击] 页面「导入商品」")
                await asyncio.sleep(1)

        # 检查现在弹窗是否已打开
        dialog_open = await is_dialog_open(page)
        if not dialog_open:
            print("[错误] 未能打开导入弹窗")
            return
        print("[弹窗] 导入弹窗已打开，开始探测")

        # 探测：标准 file input（须在弹窗上下文内查）
        print("\n===== 探测 file input =====")
        try:
            cnt = await page.locator('input[type="file"]').count()
            print(f"  顶层[file-input]: {cnt}")
        except Exception as e:
            print(f"  顶层[file-input]: ERR:{e}")
        # 尝试定位弹窗容器
        body = page.locator(".import-root")
        if await body.count() > 0:
            try:
                cnt = await body.first.locator('input[type="file"]').count()
                print(f"  弹窗[file-input]: {cnt}")
            except Exception as e:
                print(f"  弹窗[file-input]: ERR:{e}")

        # 探测文本关键词
        print("\n===== 探测文本关键词 =====")
        try:
            body_text = await page.evaluate("document.body ? document.body.innerText : ''")
        except Exception as e:
            body_text = f"ERR:{e}"
        for k in ["导入商品", "导入产品", "上传", "选择文件", "请选择", ".xlsx", "上传文件"]:
            print(f"  {k}: {k in body_text}")

        # 方式A：尝试 set_input_files 直接赋值（不论 dry，检测是否有可用控件）
        print("\n===== 尝试方式A: set_input_files =====")
        try:
            fi = page.locator('input[type="file"]')
            if await fi.count() > 0:
                await fi.first.set_input_files(file_path)
                await asyncio.sleep(1.5)
                print("[A] set_input_files 成功（已赋值文件，未弹窗）")
            else:
                print("[A] 无标准 input[type=file]，跳过")
        except Exception as e:
            print(f"[A] set_input_files 失败: {e}")

        if dry:
            print("\n[--dry] 已到弹窗即停，不执行方式B（file_chooser）")
        else:
            print("\n===== 尝试方式B: expect_file_chooser =====")
            try:
                with page.expect_file_chooser(timeout=8000) as fc_info:
                    btn = page.locator("#select-file button")
                    if await btn.count() > 0:
                        await btn.first.click()
                    elif await page.get_by_text("选择文件").count() > 0:
                        await page.get_by_text("选择文件").first.click()
                    else:
                        raise RuntimeError("未找到可点击的上传按钮")
                fc = await fc_info.value
                await fc.set_files(file_path)
                await asyncio.sleep(1.5)
                print("[B] file_chooser 拦截成功（已注入文件，未弹系统窗）")
            except Exception as e:
                print(f"[B] file_chooser 拦截失败: {e}")
    finally:
        await pw.stop()
        print("\n[断开] 已安全断开 CDP（未关闭用户浏览器/弹窗）")


if __name__ == "__main__":
    asyncio.run(main())
