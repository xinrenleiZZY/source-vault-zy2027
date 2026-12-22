#!/usr/bin/env python3
"""Build the offline API documentation site from docs/API开发文档.md.

The generated HTML follows the information architecture used by the DeepSeek API
docs: category tabs, a grouped sidebar, an on-page outline, and Ctrl+K search.
It has no external JS/CSS dependency and can be shared as a single file.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import mistune


SYSTEM_DIR = Path(__file__).resolve().parents[1]
SOURCE = SYSTEM_DIR / "docs" / "API开发文档.md"
OUTPUTS = [
    SYSTEM_DIR / "docs" / "API开发文档.html",
    SYSTEM_DIR / "frontend" / "public" / "api-docs.html",
]


@dataclass
class Page:
    id: str
    title: str
    group: str
    category: str
    body_markdown: str
    body_html: str = ""
    text: str = ""
    toc: list[dict[str, str]] | None = None


def slugify(value: str) -> str:
    value = html.unescape(re.sub(r"<[^>]+>", "", value))
    value = re.sub(r"`([^`]+)`", r"\1", value)
    value = value.strip().lower()
    value = re.sub(r"[^\w\u4e00-\u9fff\s-]+", "", value, flags=re.UNICODE)
    value = re.sub(r"\s+", "-", value)
    return re.sub(r"-+", "-", value).strip("-") or "section"


def strip_heading(line: str) -> str:
    value = re.sub(r"^#{1,6}\s+", "", line).strip()
    value = re.sub(r"`([^`]+)`", r"\1", value)
    return value.replace("**", "").strip()


def group_heading(title: str) -> str:
    return re.sub(r"^[一二三四五六七八九十]+、", "", title).strip()


def plain_text(markdown: str) -> str:
    value = re.sub(r"```[\s\S]*?```", " ", markdown)
    value = re.sub(r"`([^`]+)`", r"\1", value)
    value = re.sub(r"!\[[^\]]*]\([^)]*\)", " ", value)
    value = re.sub(r"\[([^\]]+)]\([^)]*\)", r"\1", value)
    value = re.sub(r"[|#>*_~\-]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def category_for(title: str) -> str:
    if "更新日志" in title:
        return "updates"
    if "错误码" in title:
        return "errors"
    if any(key in title for key in ("模型与配置", "Token 用量", "限速与隔离")):
        return "quickstart"
    if any(key in title for key in ("完整接口目录", "核心请求体", "查询参数速查", "宿主代理")):
        return "reference"
    if "快速开始" in title or "如何阅读" in title:
        return "quickstart"
    return "guide"


def split_markdown(markdown: str) -> list[Page]:
    lines = markdown.splitlines()
    # The H1 and the metadata block form the product landing header, not a page.
    start = 0
    for index, line in enumerate(lines):
        if line.startswith("## "):
            start = index
            break

    chunks: list[tuple[str, str]] = []
    current_title = ""
    current_lines: list[str] = []
    in_fence = False
    for line in lines[start:]:
        if line.startswith("```"):
            in_fence = not in_fence
        if not in_fence and line.startswith("## ") and not line.startswith("### "):
            if current_title:
                chunks.append((current_title, "\n".join(current_lines).strip()))
            current_title = strip_heading(line)
            current_lines = []
        else:
            current_lines.append(line)
    if current_title:
        chunks.append((current_title, "\n".join(current_lines).strip()))

    pages: list[Page] = []
    counters: dict[str, int] = {}
    for h2_index, (h2_title, h2_body) in enumerate(chunks, start=1):
        category = category_for(h2_title)
        h2_lines: list[str] = []
        h3_blocks: list[tuple[str, list[str]]] = []
        current_h3 = ""
        current_h3_lines: list[str] = []
        in_fence = False
        for line in h2_body.splitlines():
            if line.startswith("```"):
                in_fence = not in_fence
            if not in_fence and line.startswith("### ") and not line.startswith("#### "):
                if current_h3:
                    h3_blocks.append((current_h3, current_h3_lines))
                current_h3 = strip_heading(line)
                current_h3_lines = []
            elif current_h3:
                current_h3_lines.append(line)
            else:
                h2_lines.append(line)
        if current_h3:
            h3_blocks.append((current_h3, current_h3_lines))

        overview = "\n".join(h2_lines).strip()
        # Build a page when the section has an actual overview body or no H3s.
        if overview or not h3_blocks:
            page_id = f"section-{h2_index:02d}"
            pages.append(Page(
                id=page_id,
                title=h2_title,
                group=group_heading(h2_title),
                category=category,
                body_markdown=overview,
            ))

        for h3_title, body_lines in h3_blocks:
            key = h2_title
            counters[key] = counters.get(key, 0) + 1
            page_id = f"section-{h2_index:02d}-{counters[key]:02d}"
            pages.append(Page(
                id=page_id,
                title=h3_title,
                group=group_heading(h2_title),
                category=category,
                body_markdown="\n".join(body_lines).strip(),
            ))
    return pages


def enhance_html(rendered: str, page_id: str) -> tuple[str, list[dict[str, str]]]:
    toc: list[dict[str, str]] = []
    used: dict[str, int] = {}

    def repl(match: re.Match[str]) -> str:
        level = int(match.group(1))
        inner = match.group(2)
        label = html.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
        base = slugify(label)
        used[base] = used.get(base, 0) + 1
        anchor = f"{page_id}-{base}" if used[base] == 1 else f"{page_id}-{base}-{used[base]}"
        if level <= 4:
            toc.append({"id": anchor, "title": label, "level": str(level)})
        return f'<h{level} id="{anchor}">{inner}<a class="anchor" href="#{page_id}" aria-hidden="true">#</a></h{level}>'

    rendered = re.sub(r"<h([3-6])>(.*?)</h\1>", repl, rendered, flags=re.DOTALL)
    return rendered, toc


def build_pages(markdown: str) -> list[Page]:
    renderer = mistune.create_markdown(plugins=[
        "mistune.plugins.table.table",
        "mistune.plugins.formatting.strikethrough",
    ])
    pages = split_markdown(markdown)
    for page in pages:
        page.body_html, page.toc = enhance_html(renderer(page.body_markdown), page.id)
        page.text = plain_text(page.body_markdown)
    return pages


def build_html(pages: list[Page]) -> str:
    payload = [
        {
            "id": page.id,
            "title": page.title,
            "group": page.group,
            "category": page.category,
            "html": page.body_html,
            "text": page.text,
            "toc": page.toc or [],
        }
        for page in pages
    ]
    heading_routes: dict[str, str] = {}
    for page in pages:
        heading_routes.setdefault(slugify(page.group), page.id)
        heading_routes[slugify(page.title)] = page.id
    heading_routes_json = json.dumps(heading_routes, ensure_ascii=False).replace("</", "<\\/")
    update_page_id = next((page.id for page in pages if page.category == "updates"), pages[0].id)
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    source_link = "http://127.0.0.1:6900/docs"

    return f"""<!doctype html>
<html lang="zh-CN" data-theme="light">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="description" content="自动询价系统 API 开发文档：鉴权、任务、作业、数据、AI 与宿主代理接口">
  <title>自动询价系统 API 文档</title>
  <style>
    :root {{
      --blue: #3b82f6;
      --blue-strong: #2563eb;
      --blue-soft: #eef5ff;
      --text: #1f2937;
      --muted: #64748b;
      --line: #e5e7eb;
      --surface: #fff;
      --surface-soft: #f8fafc;
      --code-bg: #f6f8fa;
      --code-text: #24292f;
      --notice: #3b82f6;
      --shadow: 0 12px 32px rgba(15,23,42,.12);
      color-scheme: light;
    }}
    :root[data-theme="dark"] {{
      --blue: #60a5fa;
      --blue-strong: #93c5fd;
      --blue-soft: #172554;
      --text: #e5e7eb;
      --muted: #94a3b8;
      --line: #263244;
      --surface: #0f172a;
      --surface-soft: #111c2e;
      --code-bg: #111827;
      --code-text: #e5e7eb;
      color-scheme: dark;
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0; background: var(--surface); color: var(--text);
      font: 15px/1.72 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",
            "Hiragino Sans GB","Microsoft YaHei",sans-serif;
    }}
    a {{ color: #2563eb; text-decoration: none; }}
    :root[data-theme="dark"] a {{ color: var(--blue); }}
    button,input {{ font: inherit; }}
    .announcement {{
      height: 38px; display: flex; align-items: center; justify-content: center;
      position: relative; padding: 0 46px; color: #fff; background: var(--notice);
      font-size: 14px; z-index: 50;
    }}
    .announcement a {{ color: #fff; text-decoration: underline; text-underline-offset: 3px; }}
    .announcement-close {{
      position: absolute; right: 18px; top: 7px; border: 0; background: none;
      color: #fff; font-size: 22px; cursor: pointer; line-height: 1;
    }}
    .navbar {{
      height: 60px; position: sticky; top: 0; z-index: 40;
      background: color-mix(in srgb, var(--surface) 96%, transparent);
      backdrop-filter: blur(12px); border-bottom: 1px solid var(--line);
    }}
    .navbar-inner {{
      height: 100%; max-width: 1500px; margin: auto; padding: 0 26px;
      display: flex; align-items: center; gap: 25px;
    }}
    .brand {{ display: flex; align-items: center; gap: 10px; color: var(--text); font-weight: 650; white-space: nowrap; }}
    .brand-mark {{
      width: 31px; height: 31px; border-radius: 9px; display: grid; place-items: center;
      color: #fff; background: linear-gradient(135deg,#1d4ed8,#60a5fa);
      font-weight: 800; font-size: 13px; box-shadow: 0 4px 12px rgba(37,99,235,.25);
    }}
    .search-trigger {{
      width: min(330px, 34vw); height: 42px; margin-left: 2px;
      display: flex; align-items: center; gap: 10px; padding: 0 10px 0 14px;
      border: 1px solid var(--line); border-radius: 9px; background: var(--surface-soft);
      color: var(--muted); cursor: text;
    }}
    .search-trigger svg {{ width: 18px; height: 18px; }}
    .search-trigger span {{ flex: 1; text-align: left; }}
    kbd {{
      border: 1px solid var(--line); border-bottom-width: 2px; border-radius: 5px;
      padding: 1px 7px; font-size: 11px; color: var(--muted); background: var(--surface);
    }}
    .nav-right {{ margin-left: auto; display: flex; align-items: center; gap: 19px; font-size: 14px; }}
    .nav-link {{ color: var(--text); cursor: pointer; display: inline-flex; align-items: center; gap: 5px; }}
    .nav-dropdown {{ position: relative; }}
    .dropdown-trigger {{ border: 0; background: transparent; padding: 8px 0; font-size: 14px; }}
    .dropdown-menu {{
      display: none; position: absolute; top: 40px; right: -14px; width: 164px; padding: 7px;
      border: 1px solid var(--line); border-radius: 9px; background: var(--surface); box-shadow: var(--shadow);
    }}
    .dropdown-menu.open {{ display: block; }}
    .dropdown-menu a {{ display: block; color: var(--text); padding: 7px 10px; border-radius: 5px; white-space: nowrap; }}
    .dropdown-menu a:hover {{ background: var(--blue-soft); color: var(--blue-strong); }}
    .icon-button {{
      width: 36px; height: 36px; border: 0; border-radius: 50%; background: transparent;
      color: var(--text); display: grid; place-items: center; cursor: pointer;
    }}
    .icon-button:hover {{ background: var(--surface-soft); }}
    .section-nav {{
      height: 44px; position: sticky; top: 60px; z-index: 35;
      background: var(--surface); border-bottom: 1px solid var(--line);
    }}
    .section-nav-inner {{ max-width: 1500px; height: 100%; margin: auto; padding: 0 26px; display: flex; gap: 32px; align-items: stretch; }}
    .section-tab {{
      color: var(--text); display: flex; align-items: center; font-weight: 600;
      font-size: 14px; border: 0; border-bottom: 3px solid transparent; background: none;
      padding: 0 3px; cursor: pointer;
    }}
    .section-tab.active {{ color: var(--blue-strong); border-bottom-color: var(--blue); }}
    .layout {{
      max-width: 1500px; margin: 0 auto; padding: 0 26px;
      display: grid; grid-template-columns: 244px minmax(0, 800px) 206px;
      gap: 42px; align-items: start;
    }}
    .sidebar {{
      position: sticky; top: 105px; height: calc(100vh - 105px);
      overflow-y: auto; padding: 18px 12px 60px 0; scrollbar-width: thin;
    }}
    .sidebar-group-title {{ font-weight: 700; font-size: 14px; margin: 16px 9px 6px; color: var(--text); }}
    .sidebar-link {{
      border: 0; background: none; color: var(--muted); width: 100%; text-align: left;
      display: block; padding: 7px 10px; border-radius: 6px; cursor: pointer;
      font-size: 14px; line-height: 1.45;
    }}
    .sidebar-link:hover {{ background: var(--surface-soft); color: var(--text); }}
    .sidebar-link.active {{ background: var(--blue-soft); color: var(--blue-strong); font-weight: 600; }}
    .content {{ min-width: 0; padding: 28px 0 80px; }}
    .page-title {{
      margin: 0 0 15px; font-size: 30px; line-height: 1.32; letter-spacing: -.02em; color: var(--text);
    }}
    .page-kicker {{ font-size: 13px; color: var(--muted); margin-bottom: 8px; }}
    .article h2 {{ font-size: 23px; margin: 38px 0 14px; line-height: 1.4; }}
    .article h3 {{ font-size: 20px; margin: 32px 0 12px; line-height: 1.4; }}
    .article h4 {{ font-size: 17px; margin: 26px 0 10px; }}
    .article p {{ margin: 12px 0; }}
    .article ul,.article ol {{ padding-left: 24px; }}
    .article li {{ margin: 5px 0; }}
    .article blockquote {{
      margin: 16px 0; padding: 10px 15px; background: var(--blue-soft);
      border-left: 4px solid var(--blue); color: var(--muted); border-radius: 0 6px 6px 0;
    }}
    .article blockquote p {{ margin: 4px 0; }}
    .article code {{
      padding: .16em .36em; border-radius: 4px; background: var(--code-bg);
      color: var(--code-text); font: .9em/1.5 ui-monospace,SFMono-Regular,Consolas,monospace;
    }}
    .article pre {{
      position: relative; overflow: auto; padding: 16px 18px; border-radius: 8px;
      border: 1px solid var(--line); background: var(--code-bg); line-height: 1.56;
    }}
    .article pre code {{ padding: 0; background: transparent; font-size: 13px; }}
    .copy-code {{
      position: absolute; top: 7px; right: 7px; border: 1px solid var(--line); border-radius: 5px;
      background: var(--surface); color: var(--muted); padding: 3px 8px; cursor: pointer; font-size: 11px;
    }}
    .article table {{
      display: block; width: 100%; overflow-x: auto; border-spacing: 0; border-collapse: collapse;
      margin: 16px 0 22px; font-size: 14px;
    }}
    .article th,.article td {{ border: 1px solid var(--line); padding: 9px 12px; text-align: left; vertical-align: top; }}
    .article th {{ background: var(--surface-soft); font-weight: 650; white-space: nowrap; }}
    .article tr:nth-child(even) td {{ background: color-mix(in srgb, var(--surface-soft) 58%, transparent); }}
    .article hr {{ border: 0; border-top: 1px solid var(--line); margin: 30px 0; }}
    .article .anchor {{ margin-left: 7px; opacity: 0; font-size: .72em; }}
    .article h2:hover .anchor,.article h3:hover .anchor,.article h4:hover .anchor {{ opacity: .65; }}
    .toc {{
      position: sticky; top: 112px; padding: 22px 0 40px; max-height: calc(100vh - 112px);
      overflow-y: auto; font-size: 13px;
    }}
    .toc-title {{ color: var(--muted); margin: 0 0 8px; font-weight: 600; }}
    .toc a {{ display: block; color: var(--muted); padding: 4px 0 4px 12px; border-left: 1px solid var(--line); line-height: 1.42; }}
    .toc a:hover,.toc a.active {{ color: var(--blue-strong); border-left-color: var(--blue); }}
    .toc a[data-level="4"] {{ padding-left: 24px; }}
    .search-modal {{
      position: fixed; inset: 0; z-index: 100; background: rgba(15,23,42,.44);
      display: none; padding-top: 8vh;
    }}
    .search-modal.open {{ display: block; }}
    .search-panel {{
      width: min(720px, calc(100vw - 30px)); margin: auto; border-radius: 12px;
      background: var(--surface); box-shadow: var(--shadow); overflow: hidden;
    }}
    .search-input-row {{ display: flex; gap: 10px; align-items: center; padding: 14px 16px; border-bottom: 1px solid var(--line); }}
    .search-input-row input {{ width: 100%; border: 0; outline: 0; background: transparent; color: var(--text); font-size: 17px; }}
    .search-results {{ max-height: 62vh; overflow-y: auto; padding: 8px; }}
    .search-result {{ display: block; width: 100%; border: 0; background: none; color: var(--text); padding: 11px 12px; border-radius: 7px; text-align: left; cursor: pointer; }}
    .search-result:hover,.search-result:focus {{ background: var(--blue-soft); outline: 0; }}
    .search-result small {{ display: block; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 2px; }}
    .empty {{ padding: 28px; text-align: center; color: var(--muted); }}
    .menu-button {{ display: none; }}
    @media (max-width: 1120px) {{
      .layout {{ grid-template-columns: 220px minmax(0,1fr); gap: 30px; }}
      .toc {{ display: none; }}
    }}
    @media (max-width: 760px) {{
      .navbar-inner {{ padding: 0 15px; gap: 12px; }}
      .brand span:last-child {{ display: none; }}
      .search-trigger {{ width: 42px; padding: 0; justify-content: center; }}
      .search-trigger span,.search-trigger kbd {{ display: none; }}
      .nav-right .nav-link {{ display: none; }}
      .section-nav-inner {{ padding: 0 15px; gap: 20px; overflow-x: auto; }}
      .layout {{ display: block; padding: 0 18px; }}
      .sidebar {{
        display: none; position: fixed; inset: 104px 0 0 0; z-index: 30; width: 290px;
        height: auto; padding: 14px; background: var(--surface); border-right: 1px solid var(--line);
      }}
      .sidebar.open {{ display: block; }}
      .content {{ padding-top: 22px; }}
      .page-title {{ font-size: 26px; }}
      .menu-button {{ display: grid; }}
      .announcement {{ font-size: 12px; text-align: center; padding: 0 38px; }}
    }}
  </style>
</head>
<body>
  <div class="announcement" id="announcement">
    <span>API 文档 v1.1 已更新：新增模型、Token、限速与错误码说明，</span>
    <a href="#" data-open-page="{update_page_id}">查看更新日志</a>
    <button class="announcement-close" aria-label="关闭公告" onclick="document.getElementById('announcement').remove()">×</button>
  </div>
  <header class="navbar">
    <div class="navbar-inner">
      <button class="icon-button menu-button" id="menuButton" aria-label="打开目录">☰</button>
      <a class="brand" href="#" data-open-page="first">
        <span class="brand-mark">AIS</span><span>自动询价系统 API 文档</span>
      </a>
      <div class="search-trigger" id="searchTrigger" role="button" tabindex="0">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></svg>
        <span>搜索</span><kbd>Ctrl K</kbd>
      </div>
      <nav class="nav-right">
        <div class="nav-dropdown">
          <button class="nav-link dropdown-trigger" id="moreButton">更多资源 <span>⌄</span></button>
          <div class="dropdown-menu" id="moreMenu">
            <a href="{source_link}" target="_blank" rel="noopener">Swagger UI</a>
            <a href="http://127.0.0.1:6900/redoc" target="_blank" rel="noopener">ReDoc</a>
            <a href="http://127.0.0.1:6900/openapi.json" target="_blank" rel="noopener">OpenAPI JSON</a>
          </div>
        </div>
        <a class="nav-link" href="{source_link}" target="_blank" rel="noopener">Swagger ↗</a>
        <a class="nav-link" href="/" target="_blank" rel="noopener">开放平台 ↗</a>
        <span class="nav-link">中文（中国）</span>
        <button class="icon-button" id="themeButton" aria-label="切换深浅主题">◐</button>
      </nav>
    </div>
  </header>
  <nav class="section-nav">
    <div class="section-nav-inner" id="sectionNav"></div>
  </nav>
  <div class="layout">
    <aside class="sidebar" id="sidebar"></aside>
    <main class="content">
      <div class="page-kicker" id="pageKicker"></div>
      <h1 class="page-title" id="pageTop"></h1>
      <article class="article" id="article"></article>
    </main>
    <aside class="toc" id="toc"></aside>
  </div>
  <div class="search-modal" id="searchModal" role="dialog" aria-modal="true" aria-label="文档搜索">
    <div class="search-panel">
      <div class="search-input-row">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></svg>
        <input id="searchInput" autocomplete="off" placeholder="搜索接口、参数或章节…">
        <kbd>Esc</kbd>
      </div>
      <div class="search-results" id="searchResults"></div>
    </div>
  </div>
  <script>
    const PAGES = {data_json};
    const HEADING_ROUTES = {heading_routes_json};
    const CATEGORIES = [
      ["quickstart", "快速开始"],
      ["guide", "API 指南"],
      ["reference", "API 文档"],
      ["errors", "错误码"],
      ["updates", "更新日志"]
    ];
    const byId = Object.fromEntries(PAGES.map(p => [p.id, p]));
    let current = null;

    function pageIdFromHash() {{
      const raw = decodeURIComponent(location.hash.replace(/^#/, ""));
      return byId[raw] ? raw : PAGES[0]?.id;
    }}

    function categoryPages(category) {{
      return PAGES.filter(p => p.category === category);
    }}

    function openPage(id, anchor = "", push = true) {{
      if (id === "first") id = PAGES[0]?.id;
      const page = byId[id] || PAGES[0];
      if (!page) return;
      current = page;
      document.getElementById("pageKicker").textContent = page.group;
      document.getElementById("pageTop").textContent = page.title;
      document.getElementById("article").innerHTML = page.html || "<p></p>";
      document.title = page.title + " | 自动询价系统 API 文档";
      renderSectionNav();
      renderSidebar();
      renderToc();
      addCopyButtons();
      if (push) history.replaceState(null, "", "#" + page.id + (anchor ? "::" + anchor : ""));
      if (anchor) {{
        requestAnimationFrame(() => document.getElementById(anchor)?.scrollIntoView({{behavior: "smooth", block: "start"}}));
      }} else {{
        window.scrollTo({{top: 0, behavior: push ? "smooth" : "auto"}});
      }}
      document.getElementById("sidebar").classList.remove("open");
    }}

    function renderSectionNav() {{
      const host = document.getElementById("sectionNav");
      host.innerHTML = "";
      for (const [key, label] of CATEGORIES) {{
        const b = document.createElement("button");
        b.className = "section-tab" + (current.category === key ? " active" : "");
        b.textContent = label;
        b.onclick = () => openPage(categoryPages(key)[0]?.id || current.id);
        host.appendChild(b);
      }}
    }}

    function renderSidebar() {{
      const host = document.getElementById("sidebar");
      host.innerHTML = "";
      const pages = categoryPages(current.category);
      let lastGroup = "";
      for (const page of pages) {{
        if (page.group !== lastGroup) {{
          const groupCount = pages.filter(item => item.group === page.group).length;
          if (groupCount > 1 || page.title !== page.group) {{
            const title = document.createElement("div");
            title.className = "sidebar-group-title";
            title.textContent = page.group;
            host.appendChild(title);
          }}
          lastGroup = page.group;
        }}
        const b = document.createElement("button");
        b.className = "sidebar-link" + (page.id === current.id ? " active" : "");
        b.textContent = page.title;
        b.onclick = () => openPage(page.id);
        host.appendChild(b);
      }}
    }}

    function renderToc() {{
      const host = document.getElementById("toc");
      const items = current.toc || [];
      host.innerHTML = '<div class="toc-title">本页目录</div>';
      const pageLink = document.createElement("a");
      pageLink.href = "#" + current.id + "::pageTop";
      pageLink.textContent = current.title;
      pageLink.dataset.level = "3";
      pageLink.onclick = event => {{
        event.preventDefault();
        document.getElementById("pageTop")?.scrollIntoView({{behavior: "smooth", block: "start"}});
        setTocActive("pageTop");
      }};
      host.appendChild(pageLink);
      for (const item of items) {{
        const a = document.createElement("a");
        a.href = "#" + current.id + "::" + item.id;
        a.textContent = item.title;
        a.dataset.level = item.level;
        a.onclick = event => {{
          event.preventDefault();
          document.getElementById(item.id)?.scrollIntoView({{behavior: "smooth", block: "start"}});
          history.replaceState(null, "", "#" + current.id + "::" + item.id);
          setTocActive(item.id);
        }};
        host.appendChild(a);
      }}
      observeHeadings();
    }}

    let headingObserver;
    function observeHeadings() {{
      headingObserver?.disconnect();
      if (!current?.toc?.length) return;
      headingObserver = new IntersectionObserver(entries => {{
        const visible = entries.filter(e => e.isIntersecting).sort((a,b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]) setTocActive(visible[0].target.id);
      }}, {{rootMargin: "-105px 0px -68% 0px", threshold: 0}});
      for (const item of current.toc) {{
        const el = document.getElementById(item.id);
        if (el) headingObserver.observe(el);
      }}
    }}
    function setTocActive(id) {{
      document.querySelectorAll("#toc a").forEach(a => a.classList.toggle("active", a.getAttribute("href").endsWith("::" + id)));
    }}

    function addCopyButtons() {{
      document.querySelectorAll("#article pre").forEach(pre => {{
        const button = document.createElement("button");
        button.className = "copy-code";
        button.textContent = "复制";
        button.onclick = async () => {{
          await navigator.clipboard.writeText(pre.querySelector("code")?.innerText || pre.innerText);
          button.textContent = "已复制";
          setTimeout(() => button.textContent = "复制", 1200);
        }};
        pre.appendChild(button);
      }});
    }}

    function openSearch() {{
      document.getElementById("searchModal").classList.add("open");
      const input = document.getElementById("searchInput");
      input.value = "";
      input.focus();
      renderSearch("");
    }}
    function closeSearch() {{
      document.getElementById("searchModal").classList.remove("open");
    }}
    function renderSearch(query) {{
      const host = document.getElementById("searchResults");
      host.innerHTML = "";
      const needle = query.trim().toLowerCase();
      const results = (needle ? PAGES : PAGES.filter(p => p.category === "quickstart"))
        .map(page => {{
          const titleHit = page.title.toLowerCase().includes(needle);
          const groupHit = page.group.toLowerCase().includes(needle);
          const textAt = page.text.toLowerCase().indexOf(needle);
          const score = titleHit ? 100 : groupHit ? 50 : textAt >= 0 ? 20 : 0;
          return {{page, score, textAt}};
        }})
        .filter(x => !needle || x.score)
        .sort((a,b) => b.score - a.score)
        .slice(0, 20);
      if (!results.length) {{
        host.innerHTML = '<div class="empty">没有找到相关内容</div>';
        return;
      }}
      for (const {{page, textAt}} of results) {{
        const b = document.createElement("button");
        b.className = "search-result";
        const start = textAt > 32 ? textAt - 32 : 0;
        const snippet = needle ? page.text.slice(start, start + 105) : page.group;
        b.innerHTML = `<strong></strong><small></small>`;
        b.querySelector("strong").textContent = page.title;
        b.querySelector("small").textContent = (start ? "…" : "") + snippet;
        b.onclick = () => {{ closeSearch(); openPage(page.id); }};
        host.appendChild(b);
      }}
    }}

    document.getElementById("searchTrigger").onclick = openSearch;
    document.getElementById("searchTrigger").onkeydown = event => {{
      if (event.key === "Enter" || event.key === " ") openSearch();
    }};
    document.getElementById("searchInput").oninput = event => renderSearch(event.target.value);
    document.getElementById("searchModal").onclick = event => {{
      if (event.target.id === "searchModal") closeSearch();
    }};
    document.addEventListener("keydown", event => {{
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {{
        event.preventDefault(); openSearch();
      }}
      if (event.key === "Escape") closeSearch();
      if (event.key === "Enter" && document.getElementById("searchModal").classList.contains("open")) {{
        document.querySelector(".search-result")?.click();
      }}
    }});
    document.getElementById("menuButton").onclick = () => document.getElementById("sidebar").classList.toggle("open");

    const storedTheme = localStorage.getItem("ais-api-docs-theme");
    if (storedTheme) document.documentElement.dataset.theme = storedTheme;
    document.getElementById("themeButton").onclick = () => {{
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("ais-api-docs-theme", next);
    }};

    document.addEventListener("click", event => {{
      const link = event.target.closest("[data-open-page]");
      if (link) {{
        event.preventDefault();
        openPage(link.dataset.openPage);
        return;
      }}
      const articleLink = event.target.closest("#article a[href^='#']");
      if (articleLink) {{
        const target = decodeURIComponent(articleLink.getAttribute("href").slice(1));
        if (HEADING_ROUTES[target]) {{
          event.preventDefault();
          openPage(HEADING_ROUTES[target]);
        }}
      }}
    }});
    window.addEventListener("hashchange", () => {{
      const [id, anchor] = decodeURIComponent(location.hash.slice(1)).split("::");
      openPage(id, anchor || "", false);
    }});
    const initial = decodeURIComponent(location.hash.slice(1)).split("::");
    openPage(initial[0] || PAGES[0]?.id, initial[1] || "", false);

    document.getElementById("moreButton").onclick = event => {{
      event.stopPropagation();
      document.getElementById("moreMenu").classList.toggle("open");
    }};
    document.addEventListener("click", () => document.getElementById("moreMenu").classList.remove("open"));
  </script>
</body>
</html>
"""


def main() -> None:
    markdown = SOURCE.read_text(encoding="utf-8")
    pages = build_pages(markdown)
    output = build_html(pages)
    for path in OUTPUTS:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(output, encoding="utf-8")
    print(f"built {len(pages)} pages -> {outputs_text()}")


def outputs_text() -> str:
    return ", ".join(str(path) for path in OUTPUTS)


if __name__ == "__main__":
    main()
