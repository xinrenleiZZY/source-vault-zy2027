/* 系统启动动画：完整运行时（复制自 server/static/app.js 的 HCCBoot 模块）。
   依赖：
   - 全局 $ (querySelector 简写) 与 BOOT_CFG_LS_KEY（localStorage 键名）；
   - DOM：见 01-boot-layer.html；
   - window.__HCC_BOOT_CFG__（由服务端注入或本地缓存提供）；
   - 在登录成功/身份返回后调用 HCCBoot.start(me)，首屏数据就绪后调用 HCCBoot.data(overview)。 */

/* ================================================================ 启动动画（登录后首屏）
 * 定位：me 200 后、主界面数据就绪前的过场，不是登录页。
 * 硬约束：层默认隐藏；start() 才显示并锁滚动；任何异常/超时立即揭幕，绝不黑屏。
 * 必须定义在 init() 之前：文件最后一行是 init();，追加到末尾会触发 TDZ。
 * 状态机：idle → gate →(不播→done) / start → scene1..4 → scene5 → revealing → done
 */
var BOOT_CFG_LS_KEY = "lx.boot.cfg";
window.HCCBoot = (function () {
  const FAILSAFE = 9000;
  const MAX = 10000;
  const REVEAL_MS = 820;
  const DAY_PREFIX = "lx.boot.day.";
  const S = {
    gen: 0,
    state: "idle",
    finished: false,
    t0: 0,
    user: "",
    displayName: "",
    roles: [],
    force: false,
    mode: "daily",
    style: "full",
    allowSkip: true,
    dataReady: false,
    pendingSkip: false,
    pendingOverview: null,
    pendingFailed: false,
    scene4: false,
    countTarget: null,
    timers: [],
    capId: 0,
    failId: 0,
    goneId: 0,
    layer: null,
    reduced: false,
    skipBound: false,
  };

  function el(id) { return document.getElementById(id); }

  function today() {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  }

  function dayKey(user) { return DAY_PREFIX + user; }

  function lastDay(user) {
    try { return localStorage.getItem(dayKey(user)) || ""; } catch (_) { return ""; }
  }

  function readCfg() {
    let raw = window.__HCC_BOOT_CFG__;
    if (!raw || typeof raw !== "object") {
      // 服务端未更新时没有注入：与设置页共用同一份本浏览器缓存
      try { raw = JSON.parse(localStorage.getItem(BOOT_CFG_LS_KEY) || "null"); } catch (_) { raw = null; }
    }
    const cfg = raw && typeof raw === "object" ? raw : {};
    const mode = ["daily", "session", "always", "off"].includes(cfg.mode) ? cfg.mode : "daily";
    const style = ["full", "light"].includes(cfg.style) ? cfg.style : "full";
    return { enabled: cfg.enabled !== false, mode, style, allowSkip: cfg.allowSkip !== false };
  }

  function toNumber(value) {
    if (value === null || value === undefined || value === "") return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  function formatCount(value) {
    const number = toNumber(value);
    if (number === null) return "—";
    return String(Math.round(number)).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function setText(id, text) {
    const node = el(id);
    if (node) node.textContent = text;
  }

  function setZh(text) {
    const node = el("bootZh");
    if (!node) return;
    node.textContent = text;
    node.classList.remove("boot-show");
    void node.offsetWidth;
    node.classList.add("boot-show");
  }

  function setEn(text) {
    const node = el("bootEn");
    if (!node) return;
    node.textContent = text;
    node.classList.remove("boot-show");
    void node.offsetWidth;
    node.classList.add("boot-show");
  }

  function setProgress(value) {
    const node = el("bootProgress");
    if (!node) return;
    node.style.width = `${Math.max(2, Math.min(100, value))}%`;
  }

  function showMeta(kind) {
    const identity = el("bootMetaId");
    const assets = el("bootMetaAssets");
    const wait = el("bootMetaWait");
    const meta = el("bootMeta");
    if (identity) identity.hidden = kind !== "identity";
    if (assets) assets.hidden = kind !== "assets";
    if (wait) wait.hidden = kind !== "wait";
    if (meta) meta.classList.toggle("boot-show", !!kind);
  }

  function showLine(key) {
    const lines = el("bootLines");
    if (!lines) return;
    const line = lines.querySelector(`.boot-line[data-k="${key}"]`);
    if (!line) return;
    line.classList.add("boot-show", "boot-on");
  }

  function unlockApp() {
    const shell = document.querySelector(".app-shell, #main-page");
    if (shell) shell.removeAttribute("aria-hidden");
  }

  function rolesList() {
    return S.roles.filter(role => !!role);
  }

  function rolesText() {
    const roles = rolesList();
    if (!roles.length) return "未分配角色";
    if (roles.length > 3) return `${roles.slice(0, 3).join(" · ")}等 ${roles.length} 个`;
    return roles.join(" · ");
  }

  function roleHeadline() {
    const roles = rolesList();
    if (!roles.length) return "角色授权";
    return `角色授权 · ${roles.slice(0, 3).join(" · ")}`;
  }

  function writeIdentity() {
    const name = String(S.displayName || "门户用户").trim() || "门户用户";
    setText("bootName", name.length > 12 ? `${name.slice(0, 12)}…` : name);
    setText("bootId", S.user ? `账号 ${S.user.length > 16 ? `${S.user.slice(0, 16)}…` : S.user}` : "账号 —");
    setText("bootRoles", rolesText());
  }

  function drawWave() {
    const path = el("bootWavePath");
    if (!path) return;
    try {
      const length = path.getTotalLength();
      path.style.strokeDasharray = String(length);
      path.style.strokeDashoffset = String(length);
      path.style.opacity = "1";
      void path.getBoundingClientRect();
      path.style.transition = "stroke-dashoffset 1s cubic-bezier(.55,.06,.24,1), opacity .3s ease";
      path.style.strokeDashoffset = "0";
    } catch (_) {
      path.style.opacity = "1";
      path.style.strokeDashoffset = "0";
    }
  }

  function clearTimers() {
    S.timers.forEach(id => window.clearTimeout(id));
    S.timers = [];
    if (S.capId) { window.clearTimeout(S.capId); S.capId = 0; }
    if (S.failId) { window.clearTimeout(S.failId); S.failId = 0; }
  }

  function at(gen, delay, run) {
    const id = window.setTimeout(() => {
      if (gen !== S.gen || S.finished) return;
      try {
        run();
      } catch (error) {
        console.warn("[hcc-boot] scene failed", error);
        reveal("error");
      }
    }, delay);
    S.timers.push(id);
    return id;
  }

  function writeMarks() {
    if (S.user) {
      try { localStorage.setItem(dayKey(S.user), today()); } catch (_) {}
    }
    try { sessionStorage.setItem("lx.boot.shown", "1"); } catch (_) {}
  }

  function hideLayer(reason) {
    try { document.documentElement.classList.remove("boot-lock"); } catch (_) {}
    document.documentElement.classList.add("boot-ready");
    unlockApp();
    const layer = S.layer || el("bootLayer");
    if (layer) {
      layer.classList.remove("boot-playing");
      layer.setAttribute("aria-hidden", "true");
      if (layer.classList.contains("boot-hidden")) {
        layer.classList.add("gone");
      } else {
        layer.classList.add("out");
        if (S.goneId) window.clearTimeout(S.goneId);
        S.goneId = window.setTimeout(() => { layer.classList.add("gone"); }, REVEAL_MS);
      }
    }
    if (!window.__HCC_BOOT__) {
      window.__HCC_BOOT__ = {
        reason,
        elapsed: S.t0 ? Math.round(performance.now() - S.t0) : 0,
        user: S.user,
      };
    }
  }

  function clearForceOnce() {
    // ?boot=1 / 设置页“立即预览”是一次性强制播放：任何揭幕路径都要清干净，
    // 否则本会话内每次刷新都会被 force 命中、导致动画反复播放。
    if (!S.force) return;
    S.force = false;
    try { sessionStorage.removeItem("lx.boot.force"); } catch (_) {}
    try {
      if (/[?&]boot=1(?:&|$)/.test(location.search)) {
        const params = new URLSearchParams(location.search);
        params.delete("boot");
        const query = params.toString();
        history.replaceState(null, "", location.pathname + (query ? "?" + query : "") + location.hash);
      }
    } catch (_) {}
  }

  function reveal(reason) {
    if (S.finished) return;
    S.finished = true;
    S.state = "done";
    clearTimers();
    if (S.countTarget !== null) setText("bootCount", formatCount(S.countTarget));
    window.__HCC_BOOT__ = {
      reason,
      elapsed: S.t0 ? Math.round(performance.now() - S.t0) : 0,
      user: S.user,
    };
    if (!S.force && ["done", "skip", "reduced-motion"].includes(reason)) writeMarks();
    clearForceOnce();
    hideLayer(reason);
    try { window.dispatchEvent(new CustomEvent("hcc-boot:done")); } catch (_) {}
  }

  function skip() {
    if (S.finished || !S.allowSkip) return;
    if (S.state === "done") return;
    if (S.state === "idle") {
      S.pendingSkip = true;
      hideLayer("skip");
      return;
    }
    reveal("skip");
  }

  function bindSkip() {
    if (S.skipBound) return;
    S.skipBound = true;
    const layer = S.layer || el("bootLayer");
    const button = el("bootSkip");
    if (button) {
      button.hidden = S.allowSkip === false;
      button.addEventListener("click", event => {
        event.stopPropagation();
        skip();
      });
    }
    if (layer) layer.addEventListener("click", () => skip());
    document.addEventListener("keydown", event => {
      if (event.key === "Escape") skip();
    });
  }

  function countUp(target) {
    const node = el("bootCount");
    if (!node) return;
    if (target === null) {
      node.textContent = "—";
      return;
    }
    const gen = S.gen;
    const startedAt = performance.now();
    const duration = 900;
    node.textContent = "0";
    const frame = () => {
      if (gen !== S.gen || S.finished) return;
      const progress = Math.min(1, (performance.now() - startedAt) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = el("bootCount");
      if (!current) return;
      current.textContent = formatCount(target * eased);
      if (progress < 1) requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }

  function scheduleScene5() {
    const gen = S.gen;
    const light = S.style === "light";
    const wait = Math.max(light ? 500 : 1600,
      S.t0 + (light ? 1800 : 6400) - performance.now());
    at(gen, wait, scene5);
  }

  function scene5() {
    const gen = S.gen;
    const light = S.style === "light";
    const lines = el("bootLines");
    if (lines) lines.classList.add("boot-fade");
    setZh(S.displayName ? `欢迎访问，${S.displayName}` : "欢迎访问");
    setEn("WELCOME, SESSION ESTABLISHED");
    setProgress(96);
    const glow = el("bootGlow");
    if (glow) glow.classList.add("boot-go");
    const flash = el("bootFlash");
    at(gen, light ? 200 : 420, () => {
      if (!flash) return;
      flash.style.transition = "opacity 70ms linear";
      flash.style.opacity = "0.55";
    });
    at(gen, light ? 250 : 510, () => {
      if (!flash) return;
      flash.style.transition = "opacity 340ms cubic-bezier(.4,0,.2,1)";
      flash.style.opacity = "0";
      setProgress(100);
    });
    at(gen, light ? 600 : 1210, () => reveal("done"));
  }

  function applyData(overview) {
    if (S.state !== "playing" || S.dataReady) return;
    S.dataReady = true;
    S.countTarget = toNumber(overview && overview.total);
    showMeta("assets");
    countUp(S.countTarget);
    setText("bootOnline", `${formatCount(overview && overview.online)} 个登录有效`);
    setText("bootToday", `${formatCount(overview && overview.today_collected)} 个浏览器在线`);
    const scan = el("bootScan");
    if (scan) {
      scan.classList.remove("boot-go");
      void scan.offsetWidth;
      scan.classList.add("boot-go");
    }
    setProgress(84);
    scheduleScene5();
  }

  function scene4() {
    S.scene4 = true;
    setZh("正在载入领星账号");
    setEn("LOADING LINGXING ACCOUNTS");
    showMeta("wait");
    showLine("assets");
    setProgress(64);
    if (S.pendingFailed) {
      dataFailed();
      return;
    }
    if (S.pendingOverview) applyData(S.pendingOverview);
  }

  function data(overview) {
    if (S.state !== "playing" || S.dataReady) return;
    if (!S.scene4) {
      S.pendingOverview = overview || {};
      return;
    }
    applyData(overview);
  }

  function dataFailed() {
    if (S.state !== "playing" || S.dataReady) return;
    if (!S.scene4) {
      S.pendingFailed = true;
      return;
    }
    S.dataReady = true;
    setZh("领星账号暂不可用");
    setEn("LINGXING ACCOUNTS UNAVAILABLE");
    // 同步修正左下状态行，避免还挂着“正在载入资产索引”
    const assetsLine = el("bootLines")
      && el("bootLines").querySelector('.boot-line[data-k="assets"]');
    if (assetsLine) {
      assetsLine.classList.remove("boot-on");
      const zhNode = assetsLine.querySelector("b");
      const enNode = assetsLine.querySelector("em");
      if (zhNode) zhNode.textContent = "领星账号读取失败";
      if (enNode) enNode.textContent = "LINGXING ACCOUNTS UNAVAILABLE";
    }
    showMeta(null);
    setProgress(84);
    scheduleScene5();
  }

  function timelineLight(gen) {
    // 轻量样式：三幕（品牌 → 身份 → 数据就绪），约 2.5s，不播角色/资产/欢迎的长叙事
    setZh("领星 API 服务站");
    setEn("LINGXING API SERVICE STATION");
    setProgress(8);
    at(gen, 300, () => {
      if (S.layer) S.layer.classList.add("boot-lit");
      drawWave();
      setZh("建立安全会话");
      setEn("ESTABLISHING SECURE SESSION");
      setProgress(30);
    });
    at(gen, 800, () => {
      setZh("门户身份已核验");
      setEn("PORTAL IDENTITY VERIFIED");
      setProgress(48);
      showLine("identity");
    });
    at(gen, 1100, () => {
      showMeta("identity");
      setProgress(58);
    });
    at(gen, 1500, () => scene4());
  }

  function timeline(gen) {
    setZh("领星 API 服务站");
    setEn("LINGXING API SERVICE STATION");
    setProgress(5);
    at(gen, 1000, () => {
      if (S.layer) S.layer.classList.add("boot-lit");
      drawWave();
      setZh("建立安全会话");
      setEn("ESTABLISHING SECURE SESSION");
      setProgress(16);
    });
    at(gen, 2200, () => {
      setZh("门户身份已核验");
      setEn("PORTAL IDENTITY VERIFIED");
      setProgress(30);
      showLine("identity");
    });
    at(gen, 2900, () => {
      showMeta("identity");
      setProgress(40);
    });
    at(gen, 3500, () => {
      showLine("role");
      setZh(roleHeadline());
      setEn("ROLE GRANTED");
      setProgress(52);
    });
    at(gen, 4200, () => scene4());
  }

  function start(me) {
    if (S.state !== "idle") return;
    S.layer = el("bootLayer");
    S.user = (me && me.username) || "";
    S.displayName = (me && (me.display_name || me.username)) || "门户用户";
    S.roles = me && Array.isArray(me.roles) ? me.roles : [];
    if (S.pendingSkip) {
      S.state = "done";
      if (!S.force) writeMarks();
      clearForceOnce();
      hideLayer("skip");
      return;
    }
    if (S.mode === "daily" && !S.force) {
      let shownThisSession = false;
      try { shownThisSession = sessionStorage.getItem("lx.boot.shown") === "1"; } catch (_) {}
      if ((S.user && lastDay(S.user) === today()) || shownThisSession) {
        S.state = "done";
        hideLayer("daily");
        return;
      }
    }
    if (!S.layer) {
      S.state = "done";
      unlockApp();
      return;
    }
    try {
      S.state = "playing";
      S.t0 = performance.now();
      S.gen += 1;
      const gen = S.gen;
      const layer = S.layer;
      layer.classList.remove("boot-hidden", "out", "gone");
      layer.classList.add("boot-playing");
      layer.setAttribute("aria-hidden", "false");
      document.documentElement.classList.add("boot-lock");
      writeIdentity();
      const button = el("bootSkip");
      if (button) button.hidden = S.allowSkip === false;
      S.failId = window.setTimeout(() => {
        // 只在「层已显示、数据仍未就绪」时兜底收尾；正常收尾由幕 5 自己完成
        if (S.state === "playing" && !S.dataReady) reveal("failsafe");
      }, FAILSAFE);
      S.timers.push(S.failId);
      S.capId = window.setTimeout(() => {
        if (S.state === "playing") reveal("timeout");
      }, MAX);
      S.timers.push(S.capId);
      document.addEventListener("visibilitychange", () => {
        if (!document.hidden && S.state === "playing" && S.t0 && performance.now() - S.t0 > MAX) {
          reveal("timeout");
        }
      });
      if (S.reduced) {
        layer.classList.add("boot-lit");
        setZh("领星 API 服务站");
        setEn("LINGXING API SERVICE STATION");
        setProgress(40);
        at(gen, 600, () => reveal("reduced-motion"));
        return;
      }
      // 让浏览器先绘制一帧「层已显示、文案仍透明」的状态，首幕渐显/波形过渡才会真正播放
      requestAnimationFrame(() => {
        if (gen !== S.gen || S.finished) return;
        if (S.style === "light") timelineLight(gen);
        else timeline(gen);
      });
    } catch (error) {
      console.warn("[hcc-boot] start failed", error);
      reveal("error");
    }
  }

  function gate() {
    const cfg = readCfg();
    S.mode = cfg.mode;
    S.style = cfg.style;
    S.allowSkip = cfg.allowSkip;
    S.force = !!window.__HCC_BOOT_FORCE__;
    S.reduced = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    S.layer = el("bootLayer");
    if (window.__HCC_BOOT_SKIP__) {
      S.state = "done";
      window.__HCC_BOOT__ = {
        reason: window.__HCC_BOOT_REASON__ || "off",
        elapsed: 0,
        user: "",
      };
      clearForceOnce();
      document.documentElement.classList.add("boot-ready");
      unlockApp();
      return;
    }
    if (!cfg.enabled && !S.force) {
      S.state = "done";
      hideLayer("off");
      return;
    }
    if (S.mode === "off" && !S.force) {
      S.state = "done";
      hideLayer("off");
      return;
    }
    if (document.hidden) {
      S.state = "done";
      window.__HCC_BOOT__ = { reason: "hidden", elapsed: 0, user: "" };
      clearForceOnce();
      hideLayer("hidden");
      return;
    }
    if (!S.layer) {
      S.state = "done";
      unlockApp();
      return;
    }
    bindSkip();
  }

  return { gate, start, data, dataFailed, skip, reveal };
})();
