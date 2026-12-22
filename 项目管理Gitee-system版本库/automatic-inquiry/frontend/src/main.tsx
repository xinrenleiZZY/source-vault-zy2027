import React, { useMemo } from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ConfigProvider, App as AntApp } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import enUS from 'antd/locale/en_US';
import jaJP from 'antd/locale/ja_JP';
import 'dayjs/locale/zh-cn';
import 'dayjs/locale/en';
import 'dayjs/locale/ja';
import dayjs from 'dayjs';

import App from './App';
import { AuthProvider } from './auth/AuthContext';
import { createThemeConfig } from './theme';
import { ThemeProvider, useThemeMode } from './themeContext';
import { I18nProvider, useI18n } from './i18n/I18nContext';
import './styles.css';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      staleTime: 5000
    }
  }
});

function ThemedApplication() {
  const { mode } = useThemeMode();
  const { language } = useI18n();
  const themeConfig = useMemo(() => createThemeConfig(mode), [mode]);
  const locale = language === 'en-US' ? enUS : language === 'ja-JP' ? jaJP : zhCN;

  React.useEffect(() => {
    dayjs.locale(language === 'en-US' ? 'en' : language === 'ja-JP' ? 'ja' : 'zh-cn');
  }, [language]);

  return (
    <ConfigProvider locale={locale} theme={themeConfig}>
      <AntApp>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <AuthProvider>
              <App />
            </AuthProvider>
          </BrowserRouter>
        </QueryClientProvider>
      </AntApp>
    </ConfigProvider>
  );
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <I18nProvider>
      <ThemeProvider>
        <ThemedApplication />
      </ThemeProvider>
    </I18nProvider>
  </React.StrictMode>
);
