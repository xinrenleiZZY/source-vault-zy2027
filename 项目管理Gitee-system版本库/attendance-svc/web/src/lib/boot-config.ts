export type BootMode = "session" | "always" | "daily";
export type BootStyle = "full" | "light";

export interface BootConfig {
  enabled: boolean;
  mode: BootMode;
  style: BootStyle;
  allowSkip: boolean;
}

export const BOOT_MODES: BootMode[] = ["session", "always", "daily"];
export const BOOT_STYLES: BootStyle[] = ["full", "light"];

export const DEFAULT_BOOT_CONFIG: BootConfig = {
  enabled: true,
  mode: "session",
  style: "full",
  allowSkip: true,
};

function coerceBoolean(value: unknown, fallback: boolean) {
  if (typeof value === "boolean") return value;
  if (typeof value === "number") return value !== 0;
  if (typeof value === "string") {
    return ["1", "true", "yes", "on", "y", "t"].includes(
      value.trim().toLowerCase(),
    );
  }
  return fallback;
}

export function normalizeBootConfig(raw: unknown): BootConfig {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return { ...DEFAULT_BOOT_CONFIG };
  }
  const source = raw as Record<string, unknown>;
  const mode = String(source.mode || "").trim().toLowerCase();
  const style = String(source.style || "").trim().toLowerCase();
  return {
    enabled:
      "enabled" in source
        ? coerceBoolean(source.enabled, DEFAULT_BOOT_CONFIG.enabled)
        : DEFAULT_BOOT_CONFIG.enabled,
    mode: BOOT_MODES.includes(mode as BootMode)
      ? (mode as BootMode)
      : DEFAULT_BOOT_CONFIG.mode,
    style: BOOT_STYLES.includes(style as BootStyle)
      ? (style as BootStyle)
      : DEFAULT_BOOT_CONFIG.style,
    allowSkip:
      "allowSkip" in source
        ? coerceBoolean(source.allowSkip, DEFAULT_BOOT_CONFIG.allowSkip)
        : DEFAULT_BOOT_CONFIG.allowSkip,
  };
}
