import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { get, put } from '../api/client';
import { useThemeMode } from '../themeContext';
import { useI18n, type LanguagePreference } from '../i18n/I18nContext';
import type { ThemePreference } from '../themeContext';
import { DEFAULT_TIME_ZONE, setActiveTimeZone } from '../utils/format';

export interface AccountPreferences {
  theme: ThemePreference;
  language: LanguagePreference;
  timezone: string;
  task_notifications: boolean;
  recent_event_notifications: boolean;
}

const DEFAULT_PREFERENCES: AccountPreferences = {
  theme: 'system',
  language: 'system',
  timezone: DEFAULT_TIME_ZONE,
  task_notifications: true,
  recent_event_notifications: true,
};

interface PreferencesState {
  preferences: AccountPreferences;
  loading: boolean;
  update: (patch: Partial<AccountPreferences>) => Promise<AccountPreferences>;
  refresh: () => Promise<AccountPreferences>;
}

const Ctx = createContext<PreferencesState | null>(null);

export function AccountPreferencesProvider({ children }: { children: ReactNode }) {
  const { setPreference: setTheme } = useThemeMode();
  const { setPreference: setLanguage } = useI18n();
  const [preferences, setPreferences] = useState(DEFAULT_PREFERENCES);
  const [loading, setLoading] = useState(true);

  const apply = useCallback((next: AccountPreferences) => {
    setPreferences(next);
    setTheme(next.theme);
    setLanguage(next.language);
    setActiveTimeZone(next.timezone);
  }, [setLanguage, setTheme]);

  const refresh = useCallback(async () => {
    try {
      const response = await get<{ preferences: AccountPreferences }>('/api/account/preferences');
      apply(response.preferences);
      return response.preferences;
    } catch {
      return DEFAULT_PREFERENCES;
    } finally {
      setLoading(false);
    }
  }, [apply]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const update = useCallback(async (patch: Partial<AccountPreferences>) => {
    const next = { ...preferences, ...patch };
    apply(next);
    const response = await put<{ preferences: AccountPreferences }>(
      '/api/account/preferences',
      next,
    );
    apply(response.preferences);
    return response.preferences;
  }, [apply, preferences]);

  const value = useMemo<PreferencesState>(
    () => ({ preferences, loading, update, refresh }),
    [preferences, loading, update, refresh],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useAccountPreferences = () => {
  const value = useContext(Ctx);
  if (!value) throw new Error('useAccountPreferences must be used inside AccountPreferencesProvider');
  return value;
};

export const useOptionalAccountPreferences = () => useContext(Ctx);
