/** 列表右上角操作组图标（内联 SVG，颜色跟随 currentColor） */

const ICON_COMMON = {
  width: 18,
  height: 18,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.7,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

/** 刷新当前页面 */
export function IconRefresh() {
  return (
    <svg {...ICON_COMMON} aria-hidden="true">
      <polyline points="22 4.5 22 10 16.5 10" />
      <path d="M20.1 14.6a8.5 8.5 0 1 1-2-8.8L22 10" />
    </svg>
  );
}

/** 帮助（跳转「开发指南 · 使用教程」，由 HelpLink 组件包裹使用） */
export function IconHelp() {
  return (
    <svg {...ICON_COMMON} aria-hidden="true">
      <circle cx="12" cy="12" r="9.2" />
      <path d="M9.3 9.4a2.8 2.8 0 0 1 5.5.7c0 1.9-2.8 2.4-2.8 4" />
      <line x1="12" y1="17.1" x2="12.01" y2="17.1" />
    </svg>
  );
}

/** 导出 */
export function IconDownload() {
  return (
    <svg {...ICON_COMMON} aria-hidden="true">
      <path d="M20.5 15.2v3.4a1.9 1.9 0 0 1-1.9 1.9H5.4a1.9 1.9 0 0 1-1.9-1.9v-3.4" />
      <polyline points="7.6 10.4 12 14.8 16.4 10.4" />
      <line x1="12" y1="14.8" x2="12" y2="3.5" />
    </svg>
  );
}

/** 列配置 */
export function IconColumns() {
  return (
    <svg {...ICON_COMMON} aria-hidden="true">
      <path d="M12 3.3 19.7 7.6v8.8L12 20.7 4.3 16.4V7.6Z" />
      <path d="M8.4 10.3h6.9" />
      <circle cx="13.3" cy="10.3" r="1.5" />
      <path d="M8.4 13.7h6.9" />
      <circle cx="10.7" cy="13.7" r="1.5" />
    </svg>
  );
}
