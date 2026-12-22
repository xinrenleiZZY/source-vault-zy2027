import type { Metadata } from "next";
import { DEFAULT_BRAND } from "@/lib/brand";

export const metadata: Metadata = {
  title: `${DEFAULT_BRAND.portal.apiDocTitle} · ${DEFAULT_BRAND.portal.displayName}`,
  description: `${DEFAULT_BRAND.portal.apiDocTitle}：REST API、IAM、RBAC、租户和资源接口文档`,
};

export default function ApiDocsLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
