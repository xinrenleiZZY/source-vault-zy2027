"use client";

import { useState } from "react";

import { api, type ExportSource } from "@/lib/api";
import { watchExportJob } from "@/lib/export-jobs";
import type { ColumnDef } from "@/lib/table-columns";

export type ToastKind = "info" | "success" | "error";

type ExtraSection<T> = {
  title: string;
  hint?: string;
  columns: ColumnDef<T>[];
};

type Props<T> = {
  /** 主字段（列表字段） */
  columns: ColumnDef<T>[];
  /** 额外分组（如计算结果页的"操作字段：反馈/采纳"） */
  extraSections?: ExtraSection<T>[];
  /** 当前列显隐，用于「按当前显隐」按钮与默认勾选 */
  visibility?: Record<string, boolean>;
  /** 当前筛选下的总条数（弹窗里展示"导出范围"） */
  total: number;
  /** 导出范围说明，如「当前筛选数据结果（全量不分页）」 */
  rangeText?: string;
  /** 导出中心来源键（后端 SOURCE_META 注册的 source） */
  exportSource: ExportSource;
  /** 导出筛选参数（与列表接口同口径） */
  buildParams: () => Record<string, unknown>;
  /** 筛选条件摘要（导出工单的"数据范围"展示） */
  summary: string;
  /** 来源页面路径（导出中心展示用） */
  sourcePath: string;
  onClose: () => void;
  /** 可选：页面已有的 toast 推送（未提供时弹窗内显示内联状态） */
  pushToast?: (text: string, kind?: ToastKind, ttlMs?: number) => void;
};

/**
 * 导出字段选择 + 提交导出中心工单 + 轮询完成后自动下载。
 *
 * 与「计算结果」页的导出交互一致：导出范围为**当前筛选的全量数据**（不分页），
 * 默认勾选与当前列显隐一致；工单在「导出中心」留痕，可再次下载。
 */
export default function ExportFieldsModal<T>({
  columns, extraSections = [], visibility, total, rangeText,
  exportSource, buildParams, summary, sourcePath, onClose, pushToast,
}: Props<T>) {
  const allColumns = [...columns, ...extraSections.flatMap(s => s.columns)];
  const defaultSelected = () =>
    (visibility ? columns.filter(c => visibility[c.key as string]).map(c => c.key as string)
                : columns.filter(c => c.defaultVisible).map(c => c.key as string));

  const [fields, setFields] = useState<string[]>(defaultSelected);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<string | null>(null);

  const toggle = (key: string) => setFields(prev =>
    prev.includes(key) ? prev.filter(k => k !== key) : [...prev, key]);

  const doExport = async () => {
    setBusy(true);
    setStatus("正在提交导出工单…");
    try {
      const job = await api.exportCenter.create({
        source: exportSource,
        params: buildParams(),
        fields,
        summary,
        source_path: sourcePath,
      });
      setStatus(`已提交导出工单 ${job.job_id}（${total} 条 / ${fields.length} 个字段），生成完成后自动下载…`);
      pushToast?.(`已提交导出工单 ${job.job_id}（${total} 条 / ${fields.length} 个字段），生成完成后会自动下载`, "info", 6000);
      onClose();
      await watchExportJob(job.job_id, {
        onDone: (j, err) => {
          if (err) {
            pushToast?.(`导出完成，但自动下载失败（${err}）：请到「导出中心」手动下载 ${j.file_name ?? ""}`, "error", 10000);
          } else {
            pushToast?.(`导出完成，已自动下载 ${j.file_name ?? "CSV"}（${j.total_rows ?? 0} 行）`, "success", 8000);
          }
        },
        onFail: j => pushToast?.(`导出失败：${j.error_message || "生成失败"}，可在「导出中心」查看详情`, "error", 10000),
      });
    } catch (e) {
      const text = e instanceof Error ? e.message : "导出提交失败";
      setStatus(`提交失败：${text}`);
      pushToast?.(`提交导出工单失败：${text}`, "error", 8000);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center"
      style={{ backgroundColor: "rgba(15,23,42,0.5)" }}
      onClick={() => !busy && onClose()}
    >
      <div
        className="card w-full max-w-3xl max-h-[90vh] overflow-y-auto"
        style={{ backgroundColor: "var(--bg-secondary)" }}
        onClick={e => e.stopPropagation()}
      >
        <h3 className="text-lg font-semibold mb-1">选择导出字段（共 {allColumns.length} 个）</h3>
        <p className="text-sm mb-3" style={{ color: "var(--text-tertiary)" }}>
          导出范围：{rangeText || "当前筛选的全量数据（不分页，非仅当前页）"}，共 {total} 条；默认与当前字段显隐一致
        </p>
        <div className="flex flex-wrap items-center gap-2 mb-3">
          <button onClick={() => setFields(allColumns.map(c => c.key as string))}
            className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>全选</button>
          <button onClick={() => setFields([])}
            className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>清空</button>
          <button onClick={() => setFields(defaultSelected())}
            className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>按当前显隐</button>
          <span className="text-xs self-center" style={{ color: "var(--text-tertiary)" }}>已选 {fields.length} 个字段</span>
        </div>

        <h4 className="text-xs font-semibold mb-2" style={{ color: "var(--text-secondary)" }}>列表字段</h4>
        <div className="flex flex-wrap gap-4 mb-4">
          {columns.map(c => (
            <label key={c.key as string} className="flex items-center gap-2 text-sm cursor-pointer">
              <input type="checkbox" checked={fields.includes(c.key as string)} onChange={() => toggle(c.key as string)} />
              {c.label}
            </label>
          ))}
        </div>

        {extraSections.map(sec => (
          <div key={sec.title} className="mb-4">
            <h4 className="text-xs font-semibold mb-1" style={{ color: "var(--text-secondary)" }}>{sec.title}</h4>
            {sec.hint && <p className="text-xs mb-2" style={{ color: "var(--text-tertiary)" }}>{sec.hint}</p>}
            <div className="flex flex-wrap gap-4">
              {sec.columns.map(c => (
                <label key={c.key as string} className="flex items-center gap-2 text-sm cursor-pointer">
                  <input type="checkbox" checked={fields.includes(c.key as string)} onChange={() => toggle(c.key as string)} />
                  {c.label}
                </label>
              ))}
            </div>
          </div>
        ))}

        {status && (
          <p className="text-xs mb-2" style={{ color: "var(--accent-blue)" }}>{status}</p>
        )}
        <div className="flex justify-end gap-2 mt-2">
          <button onClick={onClose} disabled={busy}
            className="px-3 py-1.5 rounded-md text-sm font-medium" style={{ backgroundColor: "var(--bg-tertiary)" }}>取消</button>
          <button onClick={doExport} disabled={busy || fields.length === 0}
            className="px-3 py-1.5 rounded-md text-sm font-medium text-white"
            style={{ backgroundColor: busy || fields.length === 0 ? "#94a3b8" : "var(--accent-blue)" }}>
            {busy ? "导出中..." : `导出（${fields.length} 个字段）`}
          </button>
        </div>
      </div>
    </div>
  );
}
