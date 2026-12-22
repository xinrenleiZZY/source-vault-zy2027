import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import type { ThemeMode } from './theme';

const STORAGE_KEY = 'ais:theme';
export type ThemePreference = 'system' | ThemeMode;

interface ThemeState {
  mode: ThemeMode;
  preference: ThemePreference;
  setMode: (mode: ThemeMode) => void;
  setPreference: (preference: ThemePreference) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeState>({
  mode: 'light',
  preference: 'system',
  setMode: () => undefined,
  setPreference: () => undefined,
  toggleTheme: () => undefined
});

function systemMode(): ThemeMode {
  return typeof window !== 'undefined'
    && window.matchMedia?.('(prefers-color-scheme: dark)').matches
    ? 'dark'
    : 'light';
}

function initialPreference(): ThemePreference {
  if (typeof document !== 'undefined' && document.documentElement.dataset.theme === 'dark') {
    return 'dark';
  }
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === 'light' || saved === 'dark' || saved === 'system') return saved;
  } catch {
    /* 存储被禁用时继续使用系统偏好 */
  }
  return 'system';
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [preference, setPreferenceState] = useState<ThemePreference>(initialPreference);
  const [mode, setModeState] = useState<ThemeMode>(() => (
    preference === 'system' ? systemMode() : preference
  ));

  const setPreference = useCallback((next: ThemePreference) => {
    setPreferenceState(next);
    setModeState(next === 'system' ? systemMode() : next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* 主题仍会在当前页面生效 */
    }
  }, []);

  const setMode = useCallback((next: ThemeMode) => {
    setPreference(next);
  }, [setPreference]);

  useEffect(() => {
    document.documentElement.dataset.theme = mode;
    document.documentElement.style.colorScheme = mode;
  }, [mode]);

  useEffect(() => {
    if (preference !== 'system' || typeof window === 'undefined') return;
    const media = window.matchMedia?.('(prefers-color-scheme: dark)');
    if (!media) return;
    const apply = () => setModeState(media.matches ? 'dark' : 'light');
    apply();
    media.addEventListener?.('change', apply);
    return () => media.removeEventListener?.('change', apply);
  }, [preference]);

  const value = useMemo<ThemeState>(
    () => ({
      mode,
      preference,
      setMode,
      setPreference,
      toggleTheme: () => setMode(mode === 'light' ? 'dark' : 'light')
    }),
    [mode, preference, setMode, setPreference]
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export const useThemeMode = () => useContext(ThemeContext);
