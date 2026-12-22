/**
 * 开发指南文档（使用教程 / 开发者文档）的数据模型。
 *
 * 内容以「块」描述，页面侧统一渲染；新增一个页面教程或一个功能说明，
 * 只需往 GUIDE_SECTIONS / DEV_SECTIONS 里加一条记录，不必改渲染层。
 */

export type DocBlock =
  | { kind: "p"; text: string }
  | { kind: "bullets"; title?: string; items: string[] }
  | { kind: "table"; title?: string; head: string[]; rows: string[][] }
  | { kind: "code"; title?: string; text: string }
  | { kind: "note"; level?: "info" | "warn"; text: string };

export interface DocSection {
  /** 锚点 id，同时作为帮助按钮深链参数（/docs?tab=guide&page=<id>） */
  id: string;
  /** 目录分组名 */
  group: string;
  icon: string;
  title: string;
  /** 教程=页面路径；开发者文档=所属模块/功能标识 */
  subtitle: string;
  /** 一句话概论（目录与搜索摘要也用它） */
  summary: string;
  /** 关键字，仅用于搜索匹配（标题/正文之外的同义词） */
  keywords?: string[];
  blocks: DocBlock[];
}

/** 把一条记录压平成可搜索的文本 */
export function sectionHaystack(section: DocSection): string {
  const parts: string[] = [
    section.title,
    section.subtitle,
    section.group,
    section.summary,
    ...(section.keywords ?? []),
  ];
  for (const block of section.blocks) {
    switch (block.kind) {
      case "p":
      case "note":
        parts.push(block.text);
        break;
      case "bullets":
        if (block.title) parts.push(block.title);
        parts.push(...block.items);
        break;
      case "table":
        if (block.title) parts.push(block.title);
        parts.push(...block.head, ...block.rows.flat());
        break;
      case "code":
        if (block.title) parts.push(block.title);
        parts.push(block.text);
        break;
    }
  }
  return parts.join("\n").toLowerCase();
}

/** 按分组切分（保持 sections 的原始顺序，组顺序按 groups 数组） */
export function groupSections(
  sections: DocSection[],
  groups: string[]
): { name: string; items: DocSection[] }[] {
  const buckets = groups.map(name => ({ name, items: [] as DocSection[] }));
  const index = new Map(buckets.map((b, i) => [b.name, i]));
  for (const section of sections) {
    const i = index.get(section.group);
    if (i == null) buckets.push({ name: section.group, items: [section] });
    else buckets[i].items.push(section);
  }
  return buckets.filter(b => b.items.length > 0);
}
