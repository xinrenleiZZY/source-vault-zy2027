# -*- coding: utf-8 -*-
"""HCC 3.7.x 亮色主题（暗色默认）验收测试。

契约 docs/HCC-3.7-亮色主题契约.md：
- head 内联 #hccThemeInit 早于 styles.css；localStorage["hcc-theme"] 仅 dark/light、默认 dark；
  设置 html[data-theme]/color-scheme/meta theme-color；
- 侧栏 + 设置页两组「暗色/亮色」分段控件（data-theme-value、aria-pressed、active）；
- html[data-theme="light"] 变量块（bg/panel/line/text/muted/blue/green/amber/rose/shadow…）；
- 亮色选择器覆盖关键页面/组件；@media print 始终白底黑字并隐藏主题控件；
- app.js applyTheme/initTheme、localStorage 持久化、storage 跨标签同步、双控件同步；
- ?v=3.7.1；全量无回归。

除可选的 Node 内联脚本行为用例外，全部为静态/JS 源码断言，不依赖浏览器。
"""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"


def read_text(name):
    return (STATIC_DIR / name).read_text(encoding="utf-8")


def theme_init_script(index: str) -> str:
    start = index.index('<script id="hccThemeInit">') + len(
        '<script id="hccThemeInit">')
    end = index.index("</script>", start)
    return index[start:end]


# ---------------------------------------------------------------- A. head 内联脚本
def test_theme_init_script_before_stylesheet_and_default_dark():
    index = read_text("index.html")
    script = theme_init_script(index)
    script_at = index.index('<script id="hccThemeInit">')
    styles_at = index.index('<link rel="stylesheet" href="/static/styles.css?v=3.7.1">')
    head_at = index.index("<head>")
    assert head_at < script_at < styles_at, "主题内联脚本必须在 head 内、styles.css 之前"

    assert 'var theme = "dark";' in script
    assert 'localStorage.getItem("hcc-theme")' in script
    assert 'if (saved === "light" || saved === "dark") theme = saved;' in script
    assert 'document.documentElement.setAttribute("data-theme", theme)' in script
    assert "document.documentElement.style.colorScheme = theme" in script
    assert 'meta[name="theme-color"]' in script
    assert 'theme === "light" ? "#f2f5fa" : "#0b1220"' in script

    # meta 默认暗色
    assert '<meta name="theme-color" content="#0b1220">' in index


def test_theme_controls_dom_sidebar_and_settings():
    index = read_text("index.html")

    # 侧栏控件
    assert 'id="themeSwitch"' in index
    assert 'aria-label="主题切换"' in index
    # 设置页控件
    assert "外观 / 主题" in index
    assert "theme-switch-settings" in index
    assert 'aria-label="外观主题"' in index
    assert "与侧栏底部主题切换同步" in index
    assert "打印 / 导出 PDF 样式始终为白底黑字，不受主题影响" in index

    # 两组、各两个按钮；默认 dark aria-pressed=true
    assert index.count('data-theme-value="dark"') == 2
    assert index.count('data-theme-value="light"') == 2
    assert index.count('data-theme-value="dark" title="暗色主题" aria-pressed="true"') == 2
    assert index.count('data-theme-value="light" title="亮色主题" aria-pressed="false"') == 2
    assert index.count("☾") == 2 and index.count("☀") == 2
    assert index.count(">暗色<") == 2 and index.count(">亮色<") == 2


# ---------------------------------------------------------------- B. light CSS 变量/选择器
def test_light_theme_variables_block():
    css = read_text("styles.css")
    root_start = css.index(":root {")
    root_block = css[root_start:css.index("}", root_start)]
    for token, value in (
        ("--bg", "#070d17"), ("--text", "#eef5ff"), ("--blue", "#5294ff"),
        ("--green", "#3ddc97"), ("--amber", "#f6bb54"), ("--rose", "#ff728a"),
    ):
        assert "%s: %s" % (token, value) in root_block, token

    light_start = css.index('html[data-theme="light"] {')
    light_block = css[light_start:css.index("}", light_start)]
    assert "color-scheme: light;" in light_block
    for token, value in (
        ("--bg", "#f2f5fa"),
        ("--panel", "#ffffff"),
        ("--line", "#dbe3ee"),
        ("--text", "#172033"),
        ("--muted", "#5b6b82"),
        ("--muted-dim", "#8494a8"),
        ("--blue", "#2f7df6"),
        ("--green", "#158a5e"),
        ("--amber", "#b37510"),
        ("--rose", "#d6455f"),
    ):
        assert "%s: %s" % (token, value) in light_block, token
    assert "--shadow-card:" in light_block
    assert "--shadow-lift:" in light_block
    assert "--shadow-modal:" in light_block


def test_light_selectors_cover_main_pages_and_components():
    css = read_text("styles.css")
    light_css = css[css.index('html[data-theme="light"] {'):]
    assert light_css.count('html[data-theme="light"]') >= 200

    for selector in (
        '.sidebar', '.brand', '.nav-item', '.topbar', '.icon-button',
        '.panel', '.metric', 'table', 'th', 'td',
        '.status-pill', '.tag', '.modal', '.modal-backdrop', '.detail-title',
        '.detail-section', '.settings-', '.report-', '.part-', '.hw-',
        '.asset-', '.timeline', '.deploy-', '.theme-switch', '.empty-state',
    ):
        assert selector in light_css, selector

    # 表格 / 斑马纹 / hover 亮色覆盖
    assert "tbody tr:nth-child(even)" in light_css or "tr:nth-child(even)" in light_css
    assert "hover" in light_css
    # 亮色下滚动条/选中态
    assert "::-webkit-scrollbar-thumb" in light_css
    assert "::selection" in light_css

    # 启动层保持品牌深色（契约允许；亮色主题不覆盖启动层）
    assert 'html[data-theme="light"] #bootLayer' not in css


# ---------------------------------------------------------------- C. print 白底黑字/隐藏控件
def test_print_always_white_and_hides_theme_controls():
    css = read_text("styles.css")
    print_blocks = [match.start() for match in re.finditer(r"@media print\s*\{", css)]
    assert print_blocks
    print_css = "\n".join(css[start:start + 6000] for start in print_blocks)

    assert "body { background: #fff; color: #111; }" in print_css
    assert ('html[data-theme="light"] body { background: #fff !important; '
            'color: #111 !important; }') in print_css
    assert "html[data-theme=\"light\"] .panel" in print_css
    assert ".theme-switch," in print_css and ".icon-button { display: none !important; }" in print_css
    # 打印覆盖中仍有白底/黑字声明
    assert "background: #fff !important" in print_css
    assert "color: #111 !important" in print_css


# ---------------------------------------------------------------- D. app.js 主题行为源码
def test_theme_js_apply_init_persist_and_sync():
    app_js = read_text("app.js")

    assert 'const THEME_STORAGE_KEY = "hcc-theme";' in app_js
    assert 'const THEME_META_COLORS = { dark: "#0b1220", light: "#f2f5fa" };' in app_js
    assert "function readStoredTheme()" in app_js
    assert 'return saved === "light" || saved === "dark" ? saved : "dark";' in app_js

    assert "function applyTheme(theme, persist)" in app_js
    assert 'document.documentElement.setAttribute("data-theme", value);' in app_js
    assert "document.documentElement.style.colorScheme = value;" in app_js
    assert 'meta.setAttribute("content", THEME_META_COLORS[value]);' in app_js
    assert '$$("[data-theme-value]").forEach(button => {' in app_js
    assert 'button.classList.toggle("active", active);' in app_js
    assert 'button.setAttribute("aria-pressed", active ? "true" : "false");' in app_js
    assert 'localStorage.setItem(THEME_STORAGE_KEY, value);' in app_js

    assert "function initTheme()" in app_js
    assert "applyTheme(readStoredTheme(), false);" in app_js
    assert '$$("[data-theme-value]").forEach(button => button.addEventListener("click"' in app_js
    assert 'applyTheme(button.dataset.themeValue, true);' in app_js
    assert 'window.addEventListener("storage", event => {' in app_js
    assert 'if (event.key === THEME_STORAGE_KEY && (event.newValue === "dark" || event.newValue === "light"))' in app_js
    assert "applyTheme(event.newValue, false);" in app_js
    assert "initTheme();" in app_js
    assert app_js.index("initTheme();") < app_js.rindex("init();"), \
        "必须在启动流程（init）前后调用 initTheme()"


# ---------------------------------------------------------------- E. 可选：Node 执行内联脚本
def _run_inline_theme(saved, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node 不可用，内联脚本行为由静态断言覆盖")
    index = read_text("index.html")
    script = theme_init_script(index)
    harness = """
const SAVED = process.env.HCC_THEME_SAVED || "";
const store = {};
if (SAVED) store["hcc-theme"] = SAVED;
global.localStorage = {
  getItem: key => Object.prototype.hasOwnProperty.call(store, key) ? store[key] : null,
  setItem: (key, value) => { store[key] = String(value); },
  removeItem: key => { delete store[key]; },
};
const attrs = {};
const meta = { content: "#0b1220", setAttribute(key, value) { this[key] = value; } };
global.document = {
  documentElement: { setAttribute(key, value) { attrs[key] = value; }, style: {} },
  querySelector() { return meta; },
};
""" + script + """
console.log(JSON.stringify({
  theme: attrs["data-theme"],
  scheme: document.documentElement.style.colorScheme,
  meta: meta.content,
}));
"""
    path = pathlib.Path(tmp_path) / "theme-harness.js"
    path.write_text(harness, encoding="utf-8")
    env = dict(__import__("os").environ)
    env["HCC_THEME_SAVED"] = saved
    try:
        result = subprocess.run([node, str(path)], capture_output=True, text=True,
                                encoding="utf-8", env=env, timeout=30)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout.strip().splitlines()[-1])
    finally:
        path.unlink(missing_ok=True)


def test_theme_init_script_behavior_with_node(tmp_path):
    assert _run_inline_theme("", tmp_path) == {
        "theme": "dark", "scheme": "dark", "meta": "#0b1220"}
    assert _run_inline_theme("light", tmp_path) == {
        "theme": "light", "scheme": "light", "meta": "#f2f5fa"}
    # 非法值回退 dark
    assert _run_inline_theme("blue", tmp_path) == {
        "theme": "dark", "scheme": "dark", "meta": "#0b1220"}


# ---------------------------------------------------------------- F. 版本
def test_theme_static_versions():
    index = read_text("index.html")
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index

