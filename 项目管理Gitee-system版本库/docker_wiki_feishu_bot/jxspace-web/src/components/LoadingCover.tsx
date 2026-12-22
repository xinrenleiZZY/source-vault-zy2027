"use client";

import { useEffect, useRef, useState } from "react";

import styles from "./LoadingCover.module.css";

interface LoadingCoverProps {
  displayName?: string;
  username?: string;
  roles?: string[];
  permissionCount?: number;
}

const SHOWN_KEY = "jxspace.boot.shown.v2";

const SCENES = [
  { title: "JXSpace 管理中心", english: "JXSpace OPERATIONS CENTER" },
  { title: "正在建立安全会话", english: "ESTABLISHING SECURE SESSION" },
  { title: "门户身份已核验", english: "PORTAL IDENTITY VERIFIED" },
  { title: "页面访问权限已载入", english: "PAGE ACCESS GRANTED" },
  { title: "正在载入业务视图", english: "LOADING WORKSPACE" },
];

export default function LoadingCover({
  displayName,
  username,
  roles = [],
  permissionCount = 0,
}: LoadingCoverProps) {
  const [visible, setVisible] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [scene, setScene] = useState(0);
  const [progress, setProgress] = useState(4);
  const finishRef = useRef<() => void>(() => undefined);

  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    const force = query.get("boot") === "1";
    let alreadyShown = false;
    try {
      alreadyShown = sessionStorage.getItem(SHOWN_KEY) === "1";
    } catch {
      alreadyShown = false;
    }

    if (!force && alreadyShown) return;
    if (
      !force &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
    ) {
      try {
        sessionStorage.setItem(SHOWN_KEY, "1");
      } catch {
        // 忽略隐私模式存储限制。
      }
      return;
    }

    try {
      sessionStorage.setItem(SHOWN_KEY, "1");
    } catch {
      // 忽略隐私模式存储限制。
    }
    if (force) {
      query.delete("boot");
      const nextQuery = query.toString();
      window.history.replaceState(
        null,
        "",
        `${window.location.pathname}${nextQuery ? `?${nextQuery}` : ""}${window.location.hash}`,
      );
    }

    setVisible(true);
    document.body.style.overflow = "hidden";
    const startedAt = performance.now();
    let pageReady = false;
    let finished = false;
    const timers: number[] = [];
    const MIN_FULL = 4600;
    const MAX_WAIT = 7800;

    const detectReady = () => {
      const main = document.querySelector("main");
      const text = main?.textContent?.trim() || "";
      if (text.length > 80) pageReady = true;
    };
    detectReady();
    const readyObserver = new MutationObserver(detectReady);
    readyObserver.observe(document.body, { childList: true, subtree: true });

    const finish = (reason: "done" | "skip" = "done") => {
      if (finished) return;
      finished = true;
      setProgress(100);
      setLeaving(true);
      (window as typeof window & {
        __JXSPACE_BOOT__?: Record<string, unknown>;
      }).__JXSPACE_BOOT__ = {
        reason,
        elapsed: Math.round(performance.now() - startedAt),
      };
      timers.push(
        window.setTimeout(() => {
          document.body.style.overflow = "";
          setVisible(false);
        }, 680),
      );
    };
    finishRef.current = () => finish("skip");

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") finish("skip");
    };
    window.addEventListener("keydown", onKeyDown);

    const timer = window.setInterval(() => {
      const elapsed = performance.now() - startedAt;
      if ((pageReady && elapsed >= MIN_FULL) || elapsed >= MAX_WAIT) {
        finish("done");
        return;
      }
      setScene(
        elapsed >= 3900
          ? 5
          : elapsed >= 3100
            ? 4
            : elapsed >= 2300
              ? 3
              : elapsed >= 1500
                ? 2
                : elapsed >= 700
                  ? 1
                  : 0,
      );
      setProgress(Math.min(94, Math.round((elapsed / MIN_FULL) * 88 + 6)));
    }, 100);
    timers.push(timer);

    return () => {
      window.clearInterval(timer);
      timers.forEach((item) => window.clearTimeout(item));
      readyObserver.disconnect();
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = "";
    };
  }, []);

  if (!visible) return null;

  const final = scene === 5;
  const current = SCENES[Math.min(scene, SCENES.length - 1)];
  const roleText = roles.length ? roles.join(" · ") : "门户用户";

  return (
    <div
      className={`${styles.layer} ${leaving ? styles.leaving : ""}`}
      role="status"
      aria-live="polite"
      aria-label="系统启动"
    >
      <div className={styles.grid} aria-hidden="true" />
      <div className={styles.glow} aria-hidden="true" />
      <span className={`${styles.corner} ${styles.tl}`} />
      <span className={`${styles.corner} ${styles.tr}`} />
      <span className={`${styles.corner} ${styles.bl}`} />
      <span className={`${styles.corner} ${styles.br}`} />

      <div className={styles.brand}>
        <b>JXSpace</b>
        <span>MANAGEMENT CENTER</span>
      </div>

      <div className={styles.center}>
        <svg className={styles.wave} viewBox="0 0 340 86" aria-hidden="true">
          <path d="M10 47 L56 47 Q66 47 70 38 L78 22 Q84 10 90 34 L100 60 Q106 74 112 47 L150 47 L158 41 L166 47 L228 47 L235 33 L244 47 L330 47" />
        </svg>
        <p className={styles.zh}>
          {final
            ? `欢迎访问，${displayName || username || "门户用户"}`
            : current.title}
        </p>
        <p className={styles.en}>
          {final ? "SESSION ESTABLISHED · WELCOME" : current.english}
        </p>
        <div className={styles.meta}>
          {final ? (
            <>
              <b>{roles.length ? roleText : "已载入业务视图"}</b>
              <i />
              <span>{permissionCount} 个页面已授权</span>
            </>
          ) : (
            <>
              <b>{displayName || username || "JXSpace 用户"}</b>
              <i />
              <span>{roleText}</span>
            </>
          )}
        </div>
      </div>

      <div className={styles.status}>
        <p className={styles.on}>
          <i />
          <b>门户身份</b>
          <span>SSO 已核验</span>
        </p>
        <p className={scene >= 3 ? styles.on : ""}>
          <i />
          <b>访问权限</b>
          <span>{permissionCount} 个页面</span>
        </p>
        <p className={scene >= 4 ? styles.on : ""}>
          <i />
          <b>业务视图</b>
          <span>{final ? "已就绪" : "载入中"}</span>
        </p>
      </div>

      <button
        type="button"
        className={styles.skip}
        onClick={() => finishRef.current()}
      >
        跳过 ESC
      </button>
      <div className={styles.progress}>
        <i style={{ width: `${progress}%` }} />
      </div>
    </div>
  );
}
