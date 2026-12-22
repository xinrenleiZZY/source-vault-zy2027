"use client";

/**
 * 表格列定义 + 列显隐（本机记忆）—— 全局共享
 *
 * 用在「计算结果」的列配置/导出这套交互上，供各列表页复用：
 *   · ColumnDef：列定义（key/label/默认是否显示/对齐）
 *   · loadVisibility / useColumnVisibility：读本机 localStorage 记忆显隐，
 *     新增列自动按默认值兜底（老配置里没有的字段不会变成"全隐藏"）
 */

import { useCallback, useState } from "react";

export interface ColumnDef<T = any> {
  /** 列/字段键（与接口返回字段名一致） */
  key: Extract<keyof T, string>;
  label: string;
  /** 列配置里的默认显隐；导出字段里表示"是否默认勾选" */
  defaultVisible: boolean;
  align?: "left" | "right" | "center";
}

/** 读本机记忆的列显隐（无记忆/解析失败 → 用默认值；缺失的列补默认值） */
export function loadVisibility<T>(storageKey: string, columns: ColumnDef<T>[]): Record<string, boolean> {
  const defaults: Record<string, boolean> = Object.fromEntries(
    columns.map(c => [c.key as string, c.defaultVisible]),
  );
  try {
    const raw = localStorage.getItem(storageKey);
    if (!raw) return defaults;
    const saved = JSON.parse(raw) as Record<string, boolean>;
    if (!saved || typeof saved !== "object") return defaults;
    return { ...defaults, ...saved };
  } catch {
    return defaults;   // 服务端渲染 / 隐私模式下 localStorage 不可用
  }
}

export function useColumnVisibility<T>(storageKey: string, columns: ColumnDef<T>[]) {
  const [visibility, setVisibility] = useState<Record<string, boolean>>(
    () => loadVisibility(storageKey, columns),
  );

  const persist = useCallback((next: Record<string, boolean>) => {
    setVisibility(next);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      /* 忽略写入失败（隐私模式等） */
    }
  }, [storageKey]);

  const toggleColumn = useCallback((key: string) => {
    setVisibility(prev => {
      const next = { ...prev, [key]: !prev[key] };
      try {
        localStorage.setItem(storageKey, JSON.stringify(next));
      } catch {
        /* ignore */
      }
      return next;
    });
  }, [storageKey]);

  const setAll = useCallback((value: boolean) => {
    persist(Object.fromEntries(columns.map(c => [c.key as string, value])));
  }, [columns, persist]);

  const reset = useCallback(() => {
    persist(Object.fromEntries(columns.map(c => [c.key as string, c.defaultVisible])));
  }, [columns, persist]);

  const visibleColumns = columns.filter(c => visibility[c.key as string]);

  return { visibility, visibleColumns, toggleColumn, setAll, reset };
}
