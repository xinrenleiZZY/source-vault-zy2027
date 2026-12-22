# -*- coding: utf-8 -*-
"""HCC 3.6 网页启动动画 + 设置页静态契约（docs/HCC-启动动画设计方案.md v2）。

覆盖（全部只读文件，不启动服务、不依赖浏览器）：
- index.html：关键样式 #hccBootCritical、启动层 #bootLayer（默认 boot-hidden / aria-hidden）、
  内联判定脚本 #hccBootGate（读 __HCC_BOOT_CFG__ / ?boot=1 / sessionStorage）、
  <noscript> 兜底、启动层在 .ambient 与 .app-shell 之前、<html> 无静态 boot-lock；
- index.html：设置页 view-settings + 导航 data-view="settings" + 启用/模式/允许跳过/保存/预览/状态提示；
- 版本串：两处 ?v=3.7.1（3.6 统一版本串，不含 -boot 后缀）；
- styles.css：boot 段落（按注释头切片）含 #bootLayer 作用域、触发类、媒体查询、
  prefers-reduced-motion 分支、体积 ≤ 22KB、无外部资源；
- app.js：HCCBoot 模块定义在 function init( 之前（TDZ 防护）、5 幕时间线常量、
  跳过/揭幕/去重键、设置页读写 /api/boot-config、连接两段式接入。

注：本机 pwsh 不可用，故本文件只做静态断言，不做浏览器/接口联调。
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"

BOOT_CSS_MARKER = "/* ===== Boot startup animation (login-gated) ===== */"


def boot_css_section(css: str) -> str:
    """只截取 boot 自身段落：到下一个 `/* ====` 段落标记为止。

    3.7 起 styles.css 在 boot 段之后追加了亮色主题/打印覆盖，不能再切片到文件末尾，
    否则体积预算/令牌断言会把主题 CSS 也算进 boot 段。
    """
    start = css.index(BOOT_CSS_MARKER)
    end = css.find("/* ====", start + len(BOOT_CSS_MARKER))
    return css[start:end if end != -1 else len(css)]


def read_text(name):
    return (STATIC_DIR / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------- index.html：启动层
def test_boot_layer_markup_exists():
    index = read_text("index.html")

    assert 'id="hccBootCritical"' in index, "缺少首屏关键样式块 #hccBootCritical"
    critical = index[index.index('id="hccBootCritical"'):
                     index.index("</style>", index.index('id="hccBootCritical"'))]
    assert "html.boot-lock" in critical
    assert "#bootLayer" in critical
    assert "#bootLayer.boot-hidden" in critical
    assert "#bootLayer.out" in critical
    assert "#bootLayer.gone" in critical

    assert 'id="bootLayer"' in index, "缺少启动层 #bootLayer"
    assert 'class="boot-layer boot-hidden"' in index, "启动层必须默认 boot-hidden"
    assert 'aria-hidden="true"' in index

    # 结构齐全：网格/噪点/四角/品牌块/波形/主字/副题/元信息/状态行/跳过/扫描线/光晕/白闪/进度条
    for class_name in ("boot-grid", "boot-grain", "boot-glow", "boot-corner",
                       "boot-brand", "boot-wave", "boot-zh", "boot-en",
                       "boot-meta", "boot-lines", "boot-line", "boot-skip",
                       "boot-scan", "boot-flash", "boot-progress"):
        assert class_name in index, "启动层缺少视觉元素：%s" % class_name
    assert index.count("boot-corner") >= 4, "四角机框应为 4 个"

    for dom_id in ("bootWavePath", "bootZh", "bootEn", "bootMeta", "bootName",
                   "bootId", "bootRoles", "bootLines", "bootSkip", "bootProgress",
                   "bootCount", "bootScan", "bootGlow", "bootFlash"):
        assert 'id="%s"' % dom_id in index, "启动层缺少 DOM id：%s" % dom_id

    # 主字是唯一 aria-live 区域；跳过按钮初始隐藏
    assert 'id="bootZh" aria-live="polite"' in index
    assert 'id="bootSkip" type="button" hidden' in index
    assert "跳过 ESC" in index


def test_boot_layer_order_and_no_static_lock():
    index = read_text("index.html")

    boot_at = index.index('id="bootLayer"')
    assert boot_at < index.index('class="ambient'), "启动层必须是 body 第一个节点（在 .ambient 之前）"
    assert boot_at < index.index('class="app-shell"'), "启动层必须在 .app-shell 之前"
    assert boot_at < index.index('id="hccBootGate"'), "内联判定脚本必须在启动层之后"

    # 滚动锁只能由 JS 加：<html> 标签上不得静态出现 boot-lock
    html_at = index.index("<html")
    html_tag = index[html_at:index.index(">", html_at) + 1]
    assert "boot-lock" not in html_tag, "<html> 不得静态写 boot-lock"

    # 播放期主界面对读屏隐藏，reveal() 负责移除
    assert 'class="app-shell" aria-hidden="true"' in index
    assert "removeAttribute(\"aria-hidden\")" in read_text("app.js")

    # JS 禁用兜底
    assert "<noscript>" in index
    noscript_at = index.index("<noscript>")
    noscript = index[noscript_at:index.index("</noscript>", noscript_at)]
    assert "#bootLayer{display:none!important}" in noscript


def test_boot_gate_inline_script():
    index = read_text("index.html")

    assert 'id="hccBootGate"' in index
    gate_at = index.index('id="hccBootGate"')
    gate = index[gate_at:index.index("</script>", gate_at)]
    assert "__HCC_BOOT_CFG__" in gate, "内联脚本必须读取服务端注入的 __HCC_BOOT_CFG__"
    assert "__HCC_BOOT_SKIP__" in gate
    assert "[?&]boot=1" in gate, "内联脚本必须支持 ?boot=1 强制重播"
    assert "hcc.boot.force" in gate
    assert "hcc.boot.shown" in gate
    assert "sessionStorage" in gate
    # 仅确定不播时才摘掉层（不删层就不能保证不闪黑；这里断言存在 removeChild 分支）
    assert "parentNode.removeChild" in gate


# ---------------------------------------------------------------- index.html：设置页
def test_boot_settings_page():
    index = read_text("index.html")

    assert 'data-view="settings"' in index, "侧栏缺少「设置」导航"
    assert "设置" in index
    assert 'id="view-settings"' in index, "缺少设置页 section"
    assert 'class="view" id="view-settings"' in index

    for dom_id in ("bootEnabledSwitch", "bootModeSelect", "bootStyleSelect",
                   "bootAllowSkipSwitch", "bootSaveBtn", "bootPreviewBtn", "bootStatus"):
        assert 'id="%s"' % dom_id in index, "设置页缺少 DOM id：%s" % dom_id
    for mode in ("session", "always", "daily"):
        assert 'value="%s"' % mode in index, "显示模式缺少选项：%s" % mode
    for style in ("full", "light"):
        assert 'value="%s"' % style in index, "动画样式缺少选项：%s" % style
    for label in ("启动动画", "启用启动动画", "显示模式", "动画样式", "轻量", "完整",
                  "允许跳过", "保存设置", "立即预览"):
        assert label in index, "设置页缺少文案：%s" % label


# ---------------------------------------------------------------- 版本串
def test_boot_static_versions():
    index = read_text("index.html")

    # 3.6 起版本串统一为 ?v=3.7.1（并行启动动画分支曾用 -boot 后缀，已收敛）
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index


# ---------------------------------------------------------------- styles.css
def test_boot_css_section():
    css = read_text("styles.css")

    assert BOOT_CSS_MARKER in css, "styles.css 缺少 boot 段落注释头"
    boot_css = boot_css_section(css)

    assert "#bootLayer" in boot_css
    assert "#bootLayer.boot-hidden" in boot_css
    assert "#bootLayer.out" in boot_css
    assert "#bootLayer.gone" in boot_css

    for class_name in ("boot-grid", "boot-grain", "boot-glow", "boot-corner",
                       "boot-brand", "boot-wave", "boot-zh", "boot-en",
                       "boot-meta", "boot-lines", "boot-line", "boot-skip",
                       "boot-scan", "boot-flash", "boot-progress"):
        assert "." + class_name in boot_css, "boot 段缺少样式：.%s" % class_name

    # 触发类（设计 §5.1 映射：lit/show/on/go + 揭幕 out）
    for trigger in ("boot-lit", "boot-show", "boot-on", "boot-go"):
        assert trigger in boot_css, "boot 段缺少触发类：%s" % trigger
    assert "#bootLayer.out" in boot_css, "boot 段缺少揭幕触发类 #bootLayer.out"
    assert "boot-scan" in boot_css and "@keyframes boot-scan" in boot_css

    # 作用域：所有 boot 规则都限定在 #bootLayer（不污染主界面）
    assert boot_css.count("#bootLayer") >= 20, "boot 样式未统一限定 #bootLayer 作用域"

    # 响应式与无障碍
    assert "@media (max-width: 900px)" in boot_css
    assert "@media (max-width: 640px)" in boot_css
    assert "@media (prefers-reduced-motion" in boot_css

    # 体积预算与无外部资源（噪点 data-URI 允许，xmlns 里的 http 不算外部请求）
    assert len(boot_css.encode("utf-8")) <= 22 * 1024, "boot CSS 超过 22KB 预算"
    assert "url(http" not in boot_css
    assert "src=" not in boot_css
    assert "<img" not in boot_css
    assert "@import" not in boot_css


def test_settings_css_reuses_existing_tokens():
    css = read_text("styles.css")

    assert ".settings-row" in css
    assert ".settings-switch" in css
    assert ".settings-status" in css
    assert ".settings-body" in css
    boot_css = boot_css_section(css)
    for undefined_token in ("--sub", "--primary", "--din", "--accent"):
        assert undefined_token not in boot_css, "boot 段不得使用未定义令牌：%s" % undefined_token


# ---------------------------------------------------------------- app.js
def test_boot_app_module_before_init():
    app_js = read_text("app.js")

    assert "window.HCCBoot" in app_js, "app.js 缺少 HCCBoot 模块"
    assert app_js.index("window.HCCBoot") < app_js.index("function init("), \
        "HCCBoot 必须定义在 init() 之前（文件末尾是 init();，否则 TDZ）"
    assert app_js.rstrip().endswith("init();"), "init(); 仍必须是文件最后一行"

    # 对外接口
    assert "return { gate, start, data, dataFailed, skip, reveal };" in app_js, \
        "HCCBoot 对外接口不完整（gate/start/data/dataFailed/skip/reveal）"
    assert "HCCBoot.gate()" in app_js
    assert "HCCBoot.start(me)" in app_js
    assert "HCCBoot.data(" in app_js
    assert "HCCBoot.dataFailed()" in app_js

    # 兜底与去重
    assert "FAILSAFE = 9000" in app_js
    assert "MAX = 10000" in app_js
    assert "10000" in app_js
    assert "hcc.boot.day." in app_js
    assert "__HCC_BOOT_SKIP__" in app_js
    assert "requestAnimationFrame" in app_js
    assert "S.timers" in app_js and "clearTimeout" in app_js
    assert "pendingSkip" in app_js

    # 五幕时间线关键节点
    for scene_ms in ("1000", "2200", "2900", "3500", "4200", "6400", "1600"):
        assert scene_ms in app_js
    for copy in ("主机资产中心", "建立安全会话", "门户身份已核验", "正在载入资产索引",
                 "资产索引暂不可用", "WELCOME, SESSION ESTABLISHED"):
        assert copy in app_js, "缺少文案：%s" % copy


def test_boot_settings_wiring_in_app_js():
    app_js = read_text("app.js")

    assert 'settings: "设置"' in app_js
    assert 'view === "settings"' in app_js and "loadBootConfig()" in app_js
    assert "async function loadBootConfig()" in app_js
    assert "async function saveBootConfig()" in app_js
    assert '"/api/boot-config"' in app_js
    assert "method: \"POST\"" in app_js and "JSON.stringify(payload)" in app_js
    assert 'location.href = "/?boot=1"' in app_js
    assert "读取失败，使用默认值" in app_js
    assert "已保存" in app_js
    # 动画样式：轻量/完整 + 服务端未更新（404）时 localStorage 降级
    assert "BOOT_STYLE_OPTIONS" in app_js and "timelineLight" in app_js
    assert "style: (styleInput && styleInput.value)" in app_js
    assert "hcc.boot.cfg" in app_js and "error.status === 404" in app_js


def test_boot_connect_is_split_into_two_stages():
    app_js = read_text("app.js")

    connect_at = app_js.index("async function connect(")
    connect = app_js[connect_at:app_js.index("\nfunction setServerState", connect_at)]
    # me 成功立即起播；overview 独立 try/catch 走 data/dataFailed，不 abort 动画
    assert 'api("/api/auth/me")' in connect
    assert "HCCBoot.start(me)" in connect
    assert "await loadOverview()" in connect
    assert "HCCBoot.dataFailed()" in connect
    assert "setServerState(false)" in connect
    assert "setServerState(true)" in connect
    assert "setupDeployCommands()" in connect
    assert connect.index("HCCBoot.start(me)") < connect.index("await loadOverview()")

