import type { Metadata } from "next";
import { Suspense } from "react";
import DocsView from "./DocsView";

export const metadata: Metadata = {
  title: "开发指南 · 自动补货决策系统",
  description: "使用教程文档（页面维度）与开发者文档（功能维度）",
};

// 深链（?tab=dev&page=…）需要在服务端就按参数渲染，避免先渲染默认标签再切换
export const dynamic = "force-dynamic";

export default function DocsPage() {
  return (
    <Suspense fallback={<p style={{ color: "var(--text-tertiary)" }}>文档加载中…</p>}>
      <DocsView />
    </Suspense>
  );
}
