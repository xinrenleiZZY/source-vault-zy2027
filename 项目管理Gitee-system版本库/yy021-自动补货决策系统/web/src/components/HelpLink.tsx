"use client";

import Link from "next/link";
import { IconHelp } from "@/components/TableIcons";

/**
 * 帮助按钮：统一跳转到「开发指南」的使用教程章节。
 *
 * docId 为 web/src/lib/guide-docs.ts 中的章节 id（如 page-products）；
 * 文档页会读取 ?tab=guide&page=<docId> 并自动定位到对应章节。
 */
export default function HelpLink({
  docId,
  label,
  className = "icon-btn",
}: {
  docId: string;
  /** 悬浮提示文案，默认按章节 id 生成 */
  label?: string;
  className?: string;
}) {
  const title = label ?? "帮助（打开开发指南 · 使用教程）";
  return (
    <Link
      href={`/docs?tab=guide&page=${encodeURIComponent(docId)}`}
      className={className}
      title={title}
      aria-label={title}
    >
      <IconHelp />
    </Link>
  );
}
