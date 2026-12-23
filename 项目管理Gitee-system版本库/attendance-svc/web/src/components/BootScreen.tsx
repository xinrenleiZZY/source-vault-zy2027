"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export interface BootIdentity {
  uid: string;
  username?: string;
  display_name: string;
  avatar_url?: string | null;
  roles?: string[];
  permissions?: string[];
}

type MetaKind = "identity" | "assets" | null;

interface Scene {
  id: number;
  zh: string;
  en: string;
  meta: MetaKind;
  progress: number;
  identityLine?: boolean;
  roleLine?: boolean;
  dataLine?: boolean;
}

const INITIAL_SCENE: Scene = {
  id: 0,
  zh: "智能人事考勤",
  en: "INTELLIGENT HR ATTENDANCE",
  meta: null,
  progress: 5,
};

function trim(value: string, max: number) {
  return value.length > max ? `${value.slice(0, max)}…` : value;
}

function roleText(identity: BootIdentity) {
  const roles = (identity.roles || []).filter(Boolean);
  if (identity.permissions?.includes("*")) return "考勤管理员";
  if (!roles.length) return "人事考勤用户";
  if (roles.length > 3) {
    return `${roles.slice(0, 3).join(" · ")} 等 ${roles.length} 个角色`;
  }
  return roles.join(" · ");
}

export default function BootScreen({
  identity,
  style,
  allowSkip,
  started,
  onComplete,
}: {
  identity: BootIdentity | null;
  style: "full" | "light";
  allowSkip: boolean;
  started: boolean;
  onComplete: () => void;
}) {
  const [scene, setScene] = useState<Scene>(INITIAL_SCENE);
  const [lit, setLit] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [glowing, setGlowing] = useState(false);
  const [flashing, setFlashing] = useState(false);
  const timers = useRef<number[]>([]);
  const finished = useRef(false);
  const completeRef = useRef(onComplete);

  useEffect(() => {
    completeRef.current = onComplete;
  }, [onComplete]);

  const clearTimers = useCallback(() => {
    timers.current.forEach((timer) => window.clearTimeout(timer));
    timers.current = [];
  }, []);

  const reveal = useCallback(
    (delay = 0) => {
      if (finished.current) return;
      finished.current = true;
      clearTimers();
      setLeaving(true);
      setScanning(false);
      window.setTimeout(() => completeRef.current(), delay || 820);
    },
    [clearTimers],
  );

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    if (!started) {
      return () => {
        document.body.style.overflow = previousOverflow;
      };
    }
    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    const name = identity?.display_name || identity?.username || "门户用户";
    const username = identity?.username || identity?.uid || "—";
    const roles = roleText(
      identity || {
        uid: "",
        display_name: name,
      },
    );

    const at = (delay: number, run: () => void) => {
      const timer = window.setTimeout(() => {
        if (!finished.current) run();
      }, delay);
      timers.current.push(timer);
    };

    const bindSkip = (event: KeyboardEvent) => {
      if (event.key === "Escape" && allowSkip) reveal();
    };
    document.addEventListener("keydown", bindSkip);

    if (reducedMotion) {
      setLit(true);
      setPlaying(true);
      setScene({
        id: 1,
        zh: "智能人事考勤",
        en: "INTELLIGENT HR ATTENDANCE",
        meta: "identity",
        progress: 72,
        identityLine: true,
        roleLine: true,
        dataLine: true,
      });
      at(650, () => reveal(200));
    } else if (style === "light") {
      requestAnimationFrame(() => setPlaying(true));
      at(300, () => {
        setLit(true);
        setScene({
          id: 1,
          zh: "建立安全会话",
          en: "ESTABLISHING SECURE SESSION",
          meta: null,
          progress: 24,
        });
      });
      at(800, () => {
        setScene({
          id: 2,
          zh: "门户身份已核验",
          en: "PORTAL IDENTITY VERIFIED",
          meta: null,
          progress: 44,
          identityLine: true,
        });
      });
      at(1050, () => {
        setScene({
          id: 3,
          zh: "门户身份已核验",
          en: "PORTAL IDENTITY VERIFIED",
          meta: "identity",
          progress: 56,
          identityLine: true,
        });
      });
      at(1500, () => {
        setScanning(true);
        setScene({
          id: 4,
          zh: "正在载入排班数据",
          en: "LOADING SCHEDULE INDEX",
          meta: "assets",
          progress: 72,
          identityLine: true,
          roleLine: true,
          dataLine: true,
        });
      });
      at(1800, () => {
        setScene({
          id: 5,
          zh: `欢迎访问，${trim(name, 12)}`,
          en: "WELCOME, SESSION ESTABLISHED",
          meta: null,
          progress: 94,
          identityLine: true,
          roleLine: true,
          dataLine: true,
        });
        setGlowing(true);
      });
      at(2070, () => setFlashing(true));
      at(2160, () => {
        setFlashing(false);
        setScene((current) => ({ ...current, progress: 100 }));
      });
      at(2300, () => reveal(600));
    } else {
      requestAnimationFrame(() => setPlaying(true));
      at(1000, () => {
        setLit(true);
        setScene({
          id: 1,
          zh: "建立安全会话",
          en: "ESTABLISHING SECURE SESSION",
          meta: null,
          progress: 16,
        });
      });
      at(2200, () => {
        setScene({
          id: 2,
          zh: "门户身份已核验",
          en: "PORTAL IDENTITY VERIFIED",
          meta: null,
          progress: 30,
          identityLine: true,
        });
      });
      at(2900, () => {
        setScene({
          id: 3,
          zh: "门户身份已核验",
          en: "PORTAL IDENTITY VERIFIED",
          meta: "identity",
          progress: 40,
          identityLine: true,
        });
      });
      at(3500, () => {
        setScene({
          id: 4,
          zh: `角色授权 · ${roles}`,
          en: "ROLE GRANTED",
          meta: "identity",
          progress: 52,
          identityLine: true,
          roleLine: true,
        });
      });
      at(4200, () => {
        setScene({
          id: 5,
          zh: "正在载入排班数据",
          en: "LOADING SCHEDULE INDEX",
          meta: "assets",
          progress: 64,
          identityLine: true,
          roleLine: true,
          dataLine: true,
        });
      });
      at(5200, () => {
        setScanning(true);
        setScene({
          id: 6,
          zh: "排班数据已就绪",
          en: "SCHEDULE INDEX READY",
          meta: "assets",
          progress: 84,
          identityLine: true,
          roleLine: true,
          dataLine: true,
        });
      });
      at(6400, () => {
        setScene({
          id: 7,
          zh: `欢迎访问，${trim(name, 12)}`,
          en: "WELCOME, SESSION ESTABLISHED",
          meta: null,
          progress: 96,
          identityLine: true,
          roleLine: true,
          dataLine: true,
        });
        setGlowing(true);
      });
      at(6820, () => setFlashing(true));
      at(6910, () => {
        setFlashing(false);
        setScene((current) => ({ ...current, progress: 100 }));
      });
      at(7620, () => reveal(780));
    }

    return () => {
      clearTimers();
      document.removeEventListener("keydown", bindSkip);
      document.body.style.overflow = previousOverflow;
    };
  }, [allowSkip, clearTimers, identity, reveal, started, style]);

  const displayName = identity?.display_name || identity?.username || "门户用户";
  const identifier = identity?.username || identity?.uid || "—";
  const roles = roleText(
    identity || {
      uid: "",
      display_name: displayName,
    },
  );

  return (
    <div
      className={`boot-layer ${lit ? "boot-lit" : ""} ${
        playing ? "boot-playing" : ""
      } ${leaving ? "out" : ""}`}
      role="dialog"
      aria-modal="true"
      aria-label="正在进入人事考勤系统"
      onClick={allowSkip && started ? () => reveal() : undefined}
    >
      <div className="boot-grid" />
      <div className="boot-grain" />
      <div className={`boot-glow ${glowing ? "boot-go" : ""}`} />
      <div className="boot-corner boot-tl" />
      <div className="boot-corner boot-tr" />
      <div className="boot-corner boot-bl" />
      <div className="boot-corner boot-br" />

      <div className="boot-brand">
        <b>HR</b>
        <span>PERSONNEL ATTENDANCE PLATFORM</span>
      </div>

      <div className="boot-center">
        <svg className="boot-wave" viewBox="0 0 340 86" aria-hidden="true">
          <path
            className="boot-wave-path"
            d="M10 47 L56 47 Q66 47 70 38 L78 22 Q84 10 90 34 L100 60 Q106 74 112 47 L150 47 L158 41 L166 47 L228 47 L235 33 L244 47 L330 47"
          />
        </svg>
        <p key={`zh-${scene.id}`} className="boot-zh" aria-live="polite">
          {scene.zh}
        </p>
        <p key={`en-${scene.id}`} className="boot-en">
          {scene.en}
        </p>
        <div className={`boot-meta ${scene.meta ? "boot-show" : ""}`}>
          {scene.meta === "identity" && (
            <span className="boot-meta-group">
              <b>{trim(displayName, 12)}</b>
              <i className="boot-sep" />
              <span>工号 {trim(identifier, 16)}</span>
              <i className="boot-sep" />
              <span>{roles}</span>
            </span>
          )}
          {scene.meta === "assets" && (
            <span className="boot-meta-group">
              <b>权限范围已加载</b>
              <i className="boot-sep" />
              <span>排班规则</span>
              <i className="boot-sep" />
              <span>多公司日历</span>
            </span>
          )}
        </div>
      </div>

      <div className={`boot-lines ${scene.id >= 7 ? "boot-fade" : ""}`}>
        <p className={`boot-line ${scene.identityLine ? "boot-show boot-on" : ""}`}>
          <i className="boot-st" />
          <b>门户身份已核验</b>
          <em>PORTAL IDENTITY VERIFIED</em>
        </p>
        <p className={`boot-line ${scene.roleLine ? "boot-show boot-on" : ""}`}>
          <i className="boot-st" />
          <b>角色授权</b>
          <em>ROLE GRANTED</em>
        </p>
        <p className={`boot-line ${scene.dataLine ? "boot-show boot-on" : ""}`}>
          <i className="boot-st" />
          <b>载入排班数据</b>
          <em>LOADING SCHEDULE INDEX</em>
        </p>
      </div>

      {allowSkip && started && (
        <button
          className="boot-skip"
          type="button"
          onClick={(event) => {
            event.stopPropagation();
            reveal();
          }}
        >
          跳过 ESC
        </button>
      )}
      <div className={`boot-scan ${scanning ? "boot-go" : ""}`} />
      <div className={`boot-flash ${flashing ? "boot-show" : ""}`} />
      <div className="boot-progress">
        <i style={{ width: `${scene.progress}%` }} />
      </div>
    </div>
  );
}
