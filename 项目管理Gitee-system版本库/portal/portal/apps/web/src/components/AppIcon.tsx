"use client";

import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import {
  BarChart3,
  Bell,
  Box,
  FileText,
  LayoutGrid,
  Layers3,
  Settings,
  ShoppingCart,
  Star,
  Tag,
  Truck,
  UserRound,
} from "lucide-react";

export const BUILTIN_APP_ICONS = [
  { token: "icon:chart", label: "数据报表", Icon: BarChart3 },
  { token: "icon:cart", label: "采购商城", Icon: ShoppingCart },
  { token: "icon:grid", label: "应用矩阵", Icon: LayoutGrid },
  { token: "icon:cube", label: "资源管理", Icon: Box },
  { token: "icon:tag", label: "业务标签", Icon: Tag },
  { token: "icon:user", label: "人员中心", Icon: UserRound },
  { token: "icon:bell", label: "消息通知", Icon: Bell },
  { token: "icon:truck", label: "物流供应", Icon: Truck },
  { token: "icon:star", label: "重点关注", Icon: Star },
  { token: "icon:layers", label: "分层系统", Icon: Layers3 },
  { token: "icon:doc", label: "文档中心", Icon: FileText },
  { token: "icon:cog", label: "系统设置", Icon: Settings },
] as const;

export function isImageIconValue(value: string | null | undefined): boolean {
  return Boolean(
    value &&
      (value.startsWith("http://") ||
        value.startsWith("https://") ||
        value.startsWith("/") ||
        value.startsWith("blob:"))
  );
}

export function builtinAppIcon(
  value: string | null | undefined
): (typeof BUILTIN_APP_ICONS)[number] | null {
  return BUILTIN_APP_ICONS.find((item) => item.token === value) || null;
}

export function BuiltinAppIcon({
  token,
  name,
  className,
  style,
}: {
  token: string;
  name?: string;
  className?: string;
  style?: CSSProperties;
}) {
  const item = builtinAppIcon(token);
  const Icon = item?.Icon;
  return (
    <span
      className={["app-icon-token", className].filter(Boolean).join(" ")}
      style={style}
      aria-label={item?.label || name || "内置图标"}
      title={item?.label || name}
    >
      {Icon ? <Icon aria-hidden /> : null}
    </span>
  );
}

export default function AppIcon({
  icon,
  name,
  className,
  style,
  fallback,
}: {
  icon?: string | null;
  name: string;
  className?: string;
  style?: CSSProperties;
  fallback?: ReactNode;
}) {
  const [imageFailed, setImageFailed] = useState(false);
  const value = (icon || "").trim();
  const builtin = builtinAppIcon(value);
  const initial = Array.from(name.trim())[0]?.toUpperCase() || "A";

  useEffect(() => setImageFailed(false), [value]);

  if (isImageIconValue(value) && !imageFailed) {
    return (
      <span className={["app-icon-value", className].filter(Boolean).join(" ")} style={style}>
        <img src={value} alt="" onError={() => setImageFailed(true)} />
      </span>
    );
  }
  if (builtin) {
    return (
      <BuiltinAppIcon
        token={value}
        name={name}
        className={className}
        style={style}
      />
    );
  }
  if (value && value !== "📦") {
    return (
      <span className={["app-icon-value", className].filter(Boolean).join(" ")} style={style}>
        <span>{value}</span>
      </span>
    );
  }
  return (
    <span className={["app-icon-value", className].filter(Boolean).join(" ")} style={style}>
      {fallback || <span>{initial}</span>}
    </span>
  );
}
