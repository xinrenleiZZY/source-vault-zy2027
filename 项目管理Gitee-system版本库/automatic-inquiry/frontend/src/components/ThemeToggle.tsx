import { Button, Tooltip } from 'antd';
import { MoonOutlined, SunOutlined } from '@ant-design/icons';

import { useThemeMode } from '../themeContext';
import { useOptionalAccountPreferences } from '../account/AccountPreferencesContext';
import { useI18n } from '../i18n/I18nContext';

export default function ThemeToggle({ className = '' }: { className?: string }) {
  const { mode, toggleTheme } = useThemeMode();
  const preferences = useOptionalAccountPreferences();
  const { language } = useI18n();
  const label = language === 'en-US'
    ? (mode === 'light' ? 'Switch to dark theme' : 'Switch to light theme')
    : language === 'ja-JP'
      ? (mode === 'light' ? 'ダークテーマに切り替える' : 'ライトテーマに切り替える')
      : (mode === 'light' ? '切换为暗色主题' : '切换为亮色主题');

  return (
    <Tooltip title={label}>
      <Button
        className={`ais-theme-toggle ${className}`.trim()}
        type="text"
        shape="circle"
        icon={mode === 'light' ? <MoonOutlined /> : <SunOutlined />}
        onClick={() => {
          if (preferences) {
            const next = mode === 'light' ? 'dark' : 'light';
            void preferences.update({ theme: next });
          } else {
            toggleTheme();
          }
        }}
        aria-label={label}
      />
    </Tooltip>
  );
}
