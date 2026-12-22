"use client";

import type { ReactNode } from "react";

import HelpLink from "@/components/HelpLink";
import { IconColumns, IconDownload, IconRefresh } from "@/components/TableIcons";

type Props = {
  /** 刷新当前页（保持筛选/分页） */
  onRefresh: () => void;
  refreshing?: boolean;
  /** 帮助：开发指南的文档节 id（如 page-calculation） */
  helpDocId: string;
  helpLabel: string;
  /** 导出：打开"导出字段"弹窗 */
  onExport: () => void;
  exporting?: boolean;
  /** 列配置：打开"列配置"弹窗 */
  onOpenColumnConfig: () => void;
  columnConfigOpen?: boolean;
  /** 刷新与帮助之间插入的自定义内容（如筛选控件） */
  children?: ReactNode;
};

/**
 * 列表页右上角工具条：刷新 / （自定义筛选）/ 帮助 / 导出 / 列配置
 * 顺序与样式对齐「计算结果」页，供各列表页统一复用。
 */
export default function TableToolbar({
  onRefresh, refreshing, helpDocId, helpLabel,
  onExport, exporting, onOpenColumnConfig, columnConfigOpen, children,
}: Props) {
  return (
    <div className="flex items-center gap-0.5">
      <button
        className="icon-btn"
        onClick={onRefresh}
        disabled={refreshing}
        title="刷新当前页面"
        aria-label="刷新当前页面"
      >
        <IconRefresh />
      </button>
      {children}
      <HelpLink docId={helpDocId} label={helpLabel} />
      <span className="icon-btn-sep" aria-hidden="true" />
      <button
        className="icon-btn"
        onClick={onExport}
        disabled={exporting}
        title={exporting ? "导出中..." : "导出（导出当前筛选的全量数据，可选字段）"}
        aria-label="导出"
      >
        <IconDownload />
      </button>
      <button
        className="icon-btn"
        onClick={onOpenColumnConfig}
        style={{ color: columnConfigOpen ? "var(--accent-blue)" : undefined }}
        title="列配置（字段显隐）"
        aria-label="列配置"
      >
        <IconColumns />
      </button>
    </div>
  );
}
