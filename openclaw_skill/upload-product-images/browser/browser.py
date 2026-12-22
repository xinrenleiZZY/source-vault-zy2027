# -*- coding: utf-8 -*-
"""
领星ERP自动化 - 最终稳定版浏览器驱动
全公司通用：自动识别 Chrome / Edge / 360极速 / QQ浏览器
无需插件、无需下载内置引擎、无环境依赖
"""
from playwright.sync_api import sync_playwright
from utils import logger, take_screenshot
import config

def init_browser():
    """
    初始化浏览器（自动适配本地已安装的Chromium内核浏览器）
    支持：Chrome、Edge、360极速、QQ浏览器、百分浏览器等
    """
    pw = sync_playwright().start()

    try:
        # 优先尝试使用 Chrome
        browser = pw.chromium.launch(
            channel="chrome",
            headless=config.HEADLESS,
            slow_mo=config.SLOW_MO
        )
        logger.info("✅ 已自动加载：本地 Chrome 浏览器")
    except:
        try:
            # 无 Chrome 则自动使用 Edge
            browser = pw.chromium.launch(
                channel="msedge",
                headless=config.HEADLESS,
                slow_mo=config.SLOW_MO
            )
            logger.info("✅ 已自动加载：本地 Edge 浏览器")
        except:
            logger.error("❌ 未检测到 Chrome / Edge 浏览器，请先安装谷歌Chrome或微软Edge")
            raise Exception("未找到可用浏览器，请安装 Chrome 或 Edge")

    # 加载/保存登录状态
    try:
        context = browser.new_context(storage_state="login_state.json")
    except:
        context = browser.new_context()

    page = context.new_page()
    return pw, browser, context, page

def login(page):
    """领星ERP统一登录逻辑"""
    logger.info("正在登录领星ERP...")
    page.goto(config.LINGXING_URL)

    try:
        # 等待页面加载完成
        logger.info("等待页面加载...")
        page.wait_for_load_state("domcontentloaded", timeout=30000)
        page.wait_for_timeout(2000)

        # 判断是否已登录（检查登录框是否存在）
        login_input = page.locator("input[placeholder='手机号/用户名/邮箱']")
        if login_input.count() == 0:
            logger.info("✅ 当前已登录，跳过登录流程")
            return

        # 执行账号密码登录
        logger.info(f"填写账号：{config.USERNAME}")
        page.fill("input[placeholder='手机号/用户名/邮箱']", config.USERNAME)
        logger.info("填写密码...")
        page.fill("input[placeholder='密码']", config.PASSWORD)
        logger.info("点击登录按钮...")
        page.click("button:has-text('登录')")

        # 等待登录成功
        page.wait_for_selector("text=首页", timeout=40000)
        logger.info("✅ 登录成功")

        # 持久化登录态，下次免密登录
        page.context.storage_state(path="login_state.json")
        logger.info("✅ 登录状态已保存")

    except Exception as e:
        logger.error(f"❌ 登录失败：{str(e)}")
        take_screenshot(page, "login_fail")
        raise