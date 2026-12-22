#!/usr/bin/env python3
"""Smoke-test the generated API docs UI in headless Chrome."""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright


SYSTEM_DIR = Path(__file__).resolve().parents[1]
DOCS_FILE = SYSTEM_DIR / "docs" / "API开发文档.html"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def main() -> None:
    assert DOCS_FILE.is_file(), f"missing generated docs: {DOCS_FILE}"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=str(CHROME),
            headless=True,
        )
        page = browser.new_page(viewport={"width": 1536, "height": 900})
        page.goto(DOCS_FILE.as_uri(), wait_until="load")

        assert page.title() == "1.1 首次调用 API | 自动询价系统 API 文档"
        assert page.locator("#article h2").count() == 0
        assert page.get_by_text("1.2 获取访问令牌", exact=True).count() == 1

        page.keyboard.press("Control+K")
        assert page.locator("#searchModal.open").count() == 1
        page.locator("#searchInput").fill("launch")
        assert page.locator(".search-result").count() > 0
        page.locator(".search-result").first.click()
        assert "campaign" in page.locator("#article").inner_text().lower()

        page.locator(".section-tab", has_text="错误码").click()
        assert "业务 API" in page.locator("#pageTop").inner_text()

        page.locator(".section-tab", has_text="API 文档").click()
        assert "完整接口目录" in page.locator("#pageTop").inner_text()
        assert page.locator(".sidebar-link").count() >= 10

        previous_theme = page.evaluate("document.documentElement.dataset.theme")
        page.locator("#themeButton").click()
        current_theme = page.evaluate("document.documentElement.dataset.theme")
        assert current_theme != previous_theme

        browser.close()
        print("API docs UI smoke test: passed")


if __name__ == "__main__":
    main()
