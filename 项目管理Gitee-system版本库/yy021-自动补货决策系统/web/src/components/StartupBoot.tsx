"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { usePathname } from "next/navigation";
import { pagePermissionFor } from "@/lib/auth-client";
import { useAuth, type PortalUser } from "@/lib/auth";
import styles from "./StartupBoot.module.css";

type BootConfig = PortalUser["startup_animation"];
type Scene = "brand" | "session" | "identity" | "role" | "data" | "welcome" | "leaving";
type CompleteReason = "done" | "skip" | "reduced-motion" | "off" | "already" | "error" | "timeout";

const DEFAULT_CONFIG: BootConfig = {
  enabled: true,
  mode: "daily",
  style: "full",
  allow_skip: true,
};

const WAVE_PATH = "M10 47H57Q67 47 71 38L79 22Q85 10 91 34L101 60Q107 74 113 47H151L159 41L167 47H228L235 33L244 47H330";

function localDateKey(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

function shouldPlay(config: BootConfig, username: string, force: boolean): boolean {
  if (force) return true;
  if (!config.enabled || document.hidden) return false;
  try {
    if (config.mode === "daily") {
      return localStorage.getItem(`auto-replenish.boot.day.${username}`) !== localDateKey();
    }
    if (config.mode === "session") {
      return sessionStorage.getItem(`auto-replenish.boot.session.${username}`) !== "1";
    }
  } catch {
    return true;
  }
  return true;
}

function writePlayedMarker(config: BootConfig, username: string): void {
  try {
    if (config.mode === "daily") {
      localStorage.setItem(`auto-replenish.boot.day.${username}`, localDateKey());
    } else if (config.mode === "session") {
      sessionStorage.setItem(`auto-replenish.boot.session.${username}`, "1");
    }
  } catch {
    /* 浏览器禁用存储时不影响系统进入。 */
  }
}

function clearPreviewParam(): void {
  try {
    const url = new URL(window.location.href);
    if (url.searchParams.get("boot") !== "1") return;
    url.searchParams.delete("boot");
    window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
  } catch {
    /* noop */
  }
}

function BootScreen({
  identity,
  config,
  started,
  onComplete,
}: {
  identity: PortalUser | null;
  config: BootConfig;
  started: boolean;
  onComplete: (reason: CompleteReason) => void;
}) {
  const [scene, setScene] = useState<Scene>("brand");
  const [progress, setProgress] = useState(5);
  const [metaOn, setMetaOn] = useState(false);
  const [dataReady, setDataReady] = useState(false);
  const [flashOn, setFlashOn] = useState(false);
  const completeRef = useRef(onComplete);
  const finishedRef = useRef(false);
  const welcomedRef = useRef(false);
  const dataReadyRef = useRef(false);

  useEffect(() => {
    completeRef.current = onComplete;
  }, [onComplete]);

  const finish = useCallback((reason: CompleteReason) => {
    if (finishedRef.current) return;
    finishedRef.current = true;
    completeRef.current(reason);
  }, []);

  useEffect(() => {
    if (!started) return;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (reduced) {
      setScene("identity");
      setMetaOn(true);
      setProgress(72);
      const reducedTimer = window.setTimeout(() => finish("reduced-motion"), 600);
      return () => window.clearTimeout(reducedTimer);
    }

    const full = config.style === "full";
    const dataAt = full ? 4200 : 1500;
    const hardLimit = 10000;
    const timers: number[] = [];
    let pollTimer: number | null = null;

    const at = (delay: number, callback: () => void) => {
      timers.push(window.setTimeout(callback, delay));
    };

    const welcome = () => {
      if (finishedRef.current || welcomedRef.current) return;
      welcomedRef.current = true;
      if (pollTimer !== null) {
        window.clearInterval(pollTimer);
        pollTimer = null;
      }
      setScene("welcome");
      setProgress(96);
      at(full ? 420 : 180, () => setFlashOn(true));
      at(full ? 510 : 250, () => setProgress(100));
      at(full ? 1210 : 480, () => {
        setScene("leaving");
      });
      at(full ? 1990 : 1260, () => finish("done"));
    };

    const forceReveal = () => {
      if (finishedRef.current) return;
      if (pollTimer !== null) {
        window.clearInterval(pollTimer);
        pollTimer = null;
      }
      setScene("leaving");
      setProgress(100);
      at(180, () => finish("timeout"));
    };

    const pageReady = () => {
      const main = document.querySelector("main");
      const heading = main?.querySelector("h1");
      return Boolean(
        heading?.textContent?.trim()
        || (main?.textContent?.trim().length ?? 0) > 50,
      );
    };

    const beginDataWait = () => {
      setScene("data");
      setProgress(64);
      pollTimer = window.setInterval(() => {
        if (welcomedRef.current) return;
        if (pageReady()) {
          dataReadyRef.current = true;
          setDataReady(true);
          setProgress(84);
          if (pollTimer !== null) {
            window.clearInterval(pollTimer);
            pollTimer = null;
          }
        }
      }, 150);
    };

    setScene("brand");
    setProgress(full ? 5 : 8);
    at(full ? 1000 : 300, () => {
      setScene("session");
      setProgress(full ? 16 : 30);
    });
    at(full ? 2200 : 800, () => {
      setScene("identity");
      setProgress(full ? 30 : 48);
    });
    at(full ? 2900 : 1100, () => {
      setMetaOn(true);
      setProgress(full ? 40 : 58);
    });
    at(full ? 3500 : 1500, () => {
      if (full) {
        setScene("role");
        setProgress(52);
      }
    });
    at(dataAt, beginDataWait);
    at(full ? 6400 : 1800, welcome);
    at(9000, () => {
      if (!dataReadyRef.current && !welcomedRef.current) forceReveal();
    });
    at(hardLimit, forceReveal);

    return () => {
      timers.forEach((timer) => window.clearTimeout(timer));
      if (pollTimer !== null) window.clearInterval(pollTimer);
    };
  }, [config.style, finish, started]);

  useEffect(() => {
    if (!started || !config.allow_skip) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") finish("skip");
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [config.allow_skip, finish, started]);

  const copy = {
    brand: ["自动补货决策系统", "AUTO REPLENISH DECISION SYSTEM"],
    session: ["建立安全会话", "ESTABLISHING SECURE SESSION"],
    identity: ["门户身份已核验", "PORTAL IDENTITY VERIFIED"],
    role: [
      `角色授权 · ${identity?.system_level_label || "门户用户"}`,
      "ROLE GRANTED",
    ],
    data: ["正在载入补货决策数据", "LOADING REPLENISHMENT DATA"],
    welcome: [
      `欢迎访问，${identity?.display_name || identity?.username || "门户用户"}`,
      "WELCOME, SESSION ESTABLISHED",
    ],
    leaving: [
      `欢迎访问，${identity?.display_name || identity?.username || "门户用户"}`,
      "WELCOME, SESSION ESTABLISHED",
    ],
  }[scene];

  const permissionLabel = identity
    ? `${identity.system_level_label} · ${identity.permissions.length} 项权限`
    : "等待门户身份";
  const sceneClass = {
    brand: styles.sceneBrand,
    session: styles.sceneSession,
    identity: styles.sceneIdentity,
    role: styles.sceneRole,
    data: styles.sceneData,
    welcome: styles.sceneWelcome,
    leaving: styles.sceneLeaving,
  }[scene];

  return (
    <div
      className={`${styles.layer} ${started ? styles.playing : styles.pending} ${sceneClass} ${scene === "leaving" ? styles.out : ""}`}
      data-startup-boot="true"
      role="dialog"
      aria-modal="true"
      aria-label="系统正在启动"
      onClick={() => started && config.allow_skip && finish("skip")}
    >
      <div className={styles.grid} />
      <div className={styles.grain} />
      <div className={styles.ambientA} />
      <div className={styles.ambientB} />
      <div className={styles.contextLines} />
      <div className={`${styles.glow} ${["welcome", "leaving"].includes(scene) ? styles.glowOn : ""}`} />
      <div className={`${styles.corner} ${styles.tl}`} />
      <div className={`${styles.corner} ${styles.tr}`} />
      <div className={`${styles.corner} ${styles.bl}`} />
      <div className={`${styles.corner} ${styles.br}`} />

      <header className={styles.brand}>
        <b>AUTO REPLENISH</b>
        <span>自动补货决策系统</span>
      </header>

      {started && config.allow_skip ? (
        <button
          type="button"
          className={styles.skip}
          onClick={(event) => {
            event.stopPropagation();
            finish("skip");
          }}
        >
          跳过 ESC
        </button>
      ) : null}

      <div className={styles.center} aria-live="polite">
        <svg className={styles.wave} viewBox="0 0 340 86" aria-hidden="true">
          <path className={styles.waveBase} d={WAVE_PATH} />
          <path className={styles.waveTrace} d={WAVE_PATH} />
          <circle className={styles.waveDot} r="3.4">
            <animateMotion
              dur="2.4s"
              repeatCount="indefinite"
              path={WAVE_PATH}
            />
          </circle>
        </svg>
        <h1 className={styles.zh} key={`title-${scene}`}>{copy[0]}</h1>
        <p className={styles.en} key={`subtitle-${scene}`}>{copy[1]}</p>
        <div className={`${styles.meta} ${metaOn ? styles.metaOn : ""}`}>
          <b>{identity?.display_name || identity?.username || "门户用户"}</b>
          <i />
          <span>{identity?.username || "等待门户身份"}</span>
          <i />
          <span>{permissionLabel}</span>
        </div>
      </div>

      <aside className={`${styles.status} ${["welcome", "leaving"].includes(scene) ? styles.statusFade : ""}`}>
        <p className={["identity", "role", "data", "welcome", "leaving"].includes(scene) ? styles.on : ""}>
          <i />
          <b>门户身份已核验</b>
          <em>IDENTITY VERIFIED</em>
        </p>
        <p className={["role", "data", "welcome", "leaving"].includes(scene) ? styles.on : ""}>
          <i />
          <b>角色授权已同步</b>
          <em>ROLE GRANTED</em>
        </p>
        <p className={["data", "welcome", "leaving"].includes(scene) ? styles.on : ""}>
          <i />
          <b>{dataReady ? "补货决策数据已就绪" : "补货决策数据加载中"}</b>
          <em>DATA READY</em>
        </p>
      </aside>

      <div className={`${styles.scan} ${dataReady ? styles.scanOn : ""}`} />
      <div className={`${styles.flash} ${flashOn ? styles.flashOn : ""}`} />
      <div className={styles.progress}><i style={{ width: `${progress}%` }} /></div>
      <div className={styles.version}>AUTO REPLENISH · SECURE SESSION</div>
    </div>
  );
}

export function StartupBootProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { user, loading, error, loggedOut, can } = useAuth();
  const [visible, setVisible] = useState(pathname !== "/docs");
  const [started, setStarted] = useState(false);
  const [identity, setIdentity] = useState<PortalUser | null>(null);
  const [config, setConfig] = useState<BootConfig>(DEFAULT_CONFIG);
  const completedRef = useRef(false);
  const forceRef = useRef(false);

  useEffect(() => {
    if (visible) {
      const previous = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      document.documentElement.classList.add("boot-lock");
      return () => {
        document.body.style.overflow = previous;
        document.documentElement.classList.remove("boot-lock");
      };
    }
    document.body.style.overflow = "";
    document.documentElement.classList.remove("boot-lock");
    return undefined;
  }, [visible]);

  useEffect(() => {
    if (completedRef.current || loading) return;

    const pagePermission = pagePermissionFor(pathname);
    const blocked = Boolean(
      !user
      || loggedOut
      || error
      || !user.app_access
      || (pagePermission && !can(pagePermission)),
    );
    if (blocked) {
      completedRef.current = true;
      setVisible(false);
      return;
    }
    if (!user) return;

    const force = new URLSearchParams(window.location.search).get("boot") === "1";
    if (pathname === "/docs" && !force) {
      completedRef.current = true;
      setVisible(false);
      return;
    }
    const nextConfig = user.startup_animation || DEFAULT_CONFIG;
    forceRef.current = force;
    setIdentity(user);
    setConfig(nextConfig);
    if (!shouldPlay(nextConfig, user.username, force)) {
      completedRef.current = true;
      setVisible(false);
      return;
    }
    setVisible(true);
    setStarted(true);
  }, [can, error, loading, loggedOut, pathname, user]);

  const complete = useCallback((reason: CompleteReason) => {
    if (completedRef.current) return;
    completedRef.current = true;
    if (
      user
      && !forceRef.current
      && ["done", "skip", "reduced-motion"].includes(reason)
    ) {
      writePlayedMarker(config, user.username);
    }
    if (forceRef.current) clearPreviewParam();
    setVisible(false);
  }, [config, user]);

  return (
    <>
      <div
        aria-hidden={visible ? true : undefined}
        inert={visible ? true : undefined}
        className={visible ? styles.appShellHidden : undefined}
      >
        {!loading ? children : null}
      </div>
      {visible ? (
        <BootScreen
          identity={identity}
          config={config}
          started={started}
          onComplete={complete}
        />
      ) : null}
    </>
  );
}
