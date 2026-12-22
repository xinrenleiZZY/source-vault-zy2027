import { theme as antdTheme, type ThemeConfig } from 'antd';

export type ThemeMode = 'light' | 'dark';

export const BRAND = {
  primary: '#3b6fe0',
  primaryDark: '#2b56b8',
  success: '#18a058',
  warning: '#e6a23c',
  danger: '#e5534b',
  violet: '#7a5af8',
  cyan: '#17a2b8'
};

export function createThemeConfig(mode: ThemeMode): ThemeConfig {
  const dark = mode === 'dark';
  return {
    algorithm: dark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
    token: {
      colorPrimary: BRAND.primary,
      colorSuccess: BRAND.success,
      colorWarning: BRAND.warning,
      colorError: BRAND.danger,
      colorInfo: BRAND.primary,
      borderRadius: 10,
      fontSize: 14,
      fontFamily:
        '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif',
      colorBgLayout: dark ? '#0d1524' : '#f2f4f8',
      colorBgContainer: dark ? '#151f31' : '#ffffff',
      colorBgElevated: dark ? '#1a263a' : '#ffffff',
      colorBorderSecondary: dark ? '#28354a' : '#eef1f6'
    },
    components: {
      Layout: {
        siderBg: dark ? '#060a1b' : '#f5f8fd',
        headerBg: dark ? '#111a2b' : '#ffffff',
        headerHeight: 60,
        bodyBg: dark ? '#0d1524' : '#f2f4f8'
      },
      Menu: {
        itemBg: 'transparent',
        subMenuItemBg: 'transparent',
        itemColor: '#1b2740',
        itemHoverColor: '#4053c7',
        itemHoverBg: '#5366d913',
        itemSelectedColor: '#4053c7',
        itemSelectedBg: '#eef1ff',
        subMenuItemSelectedColor: '#1b2740',
        darkItemBg: 'transparent',
        darkSubMenuItemBg: 'transparent',
        darkItemColor: '#b9c4e0',
        darkItemHoverColor: '#ffffff',
        darkItemHoverBg: '#ffffff13',
        darkItemSelectedColor: '#ffffff',
        darkItemSelectedBg: 'rgba(69, 93, 193, 0.55)',
        itemHeight: 42,
        itemMarginInline: 0,
        itemBorderRadius: 9,
        subMenuItemBorderRadius: 9
      },
      Card: {
        boxShadowTertiary: dark
          ? '0 1px 2px rgba(0,0,0,.24), 0 8px 24px rgba(0,0,0,.18)'
          : '0 1px 2px rgba(16,24,40,.04), 0 4px 12px rgba(16,24,40,.05)'
      },
      Table: {
        headerBg: dark ? '#192539' : '#f7f9fc',
        headerColor: dark ? '#c9d4e7' : '#42526b',
        rowHoverBg: dark ? '#1a2940' : '#f5f8ff',
        borderColor: dark ? '#2a374c' : '#eef1f6'
      },
      Statistic: { titleFontSize: 13 }
    }
  };
}

export const themeConfig = createThemeConfig('light');
