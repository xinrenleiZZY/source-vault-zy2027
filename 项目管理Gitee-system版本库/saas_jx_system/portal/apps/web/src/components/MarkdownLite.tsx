"use client";

/**
 * 轻量 Markdown 渲染（零依赖，不引新包）。
 *
 * 为什么自己写：项目里没有 markdown 依赖，Docker 构建只 `COPY package.json`
 * 再 `npm install`，新增依赖会让构建强依赖外网 registry，风险偏高。
 *
 * 覆盖 DeepSeek 回答里常见的排版：
 *   标题 / 粗体 / 斜体 / 删除线 / 行内代码 / 代码块 / 有序·无序列表（一层嵌套）
 *   / 引用 / 分隔线 / 表格 / 链接
 *
 * 流式友好：逐行解析，未闭合的标记按普通文本渲染（例如刚收到 "**加" 时
 * 显示为字面量而不是吞掉后面所有内容），所以可以直接用于逐字输出。
 * 全部走 React 文本节点渲染，不使用 innerHTML，天然免疫 XSS。
 */
import React, { useMemo } from "react";

// ---------------------------------------------------------------------------
// 行内标记
// ---------------------------------------------------------------------------
const INLINE_RE =
  /(`[^`]+`|\*\*[^*\n]+\*\*|__[^_\n]+__|~~[^~\n]+~~|\*[^*\n]+\*|_[^_\n]+_|\[[^\]\n]+\]\([^)\s]+\))/g;

function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  let last = 0;
  let n = 0;
  INLINE_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = INLINE_RE.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    const key = `${keyPrefix}-${n++}`;
    if (tok.startsWith("`")) {
      out.push(
        <code key={key} className="sr-md-code">
          {tok.slice(1, -1)}
        </code>
      );
    } else if (tok.startsWith("**") || tok.startsWith("__")) {
      out.push(<strong key={key}>{tok.slice(2, -2)}</strong>);
    } else if (tok.startsWith("~~")) {
      out.push(<del key={key}>{tok.slice(2, -2)}</del>);
    } else if (tok.startsWith("[")) {
      const link = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(tok);
      if (link) {
        out.push(
          <a key={key} href={link[2]} target="_blank" rel="noreferrer">
            {link[1]}
          </a>
        );
      } else {
        out.push(tok);
      }
    } else {
      out.push(<em key={key}>{tok.slice(1, -1)}</em>);
    }
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

// ---------------------------------------------------------------------------
// 块级解析
// ---------------------------------------------------------------------------
type ListItem = { level: number; text: string };
type Block =
  | { t: "p"; lines: string[] }
  | { t: "h"; level: number; text: string }
  | { t: "ul"; items: ListItem[] }
  | { t: "ol"; items: ListItem[] }
  | { t: "quote"; lines: string[] }
  | { t: "code"; lang: string; lines: string[] }
  | { t: "hr" }
  | { t: "table"; head: string[]; rows: string[][] };

const LIST_RE = /^([-*+]|\d+[.)])\s+(.*)$/;
// 段落终止判断：与上面的块分支保持一致（否则 "a > b" 这类文本会被误判成引用）
const BLOCK_START_RE =
  /^(?:`{3,}|~{3,}|#{1,6}\s+|>\s?|[-*+]\s+|\d+[.)]\s+|-{3,}|\*{3,}|_{3,})/;

function splitRow(line: string): string[] {
  return line
    .replace(/^\|/, "")
    .replace(/\|\s*$/, "")
    .split("|")
    .map((c) => c.trim());
}

function isTableSep(line: string): boolean {
  return /^\|?[\s:|-]*-[\s:|-]*\|?$/.test(line.trim()) && line.includes("|");
}

function toBlocks(src: string): Block[] {
  const lines = src.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const line = raw.trim();

    if (!line) {
      i++;
      continue;
    }

    // 代码块（流式中可能还没有结束围栏）
    const fence = /^(`{3,}|~{3,})/.exec(line);
    if (fence) {
      const mark = fence[1][0].repeat(3);
      const lang = line.slice(fence[1].length).trim();
      const body: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith(mark)) {
        body.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++;
      blocks.push({ t: "code", lang, lines: body });
      continue;
    }

    // 标题
    const h = /^(#{1,6})\s+(.*)$/.exec(line);
    if (h) {
      blocks.push({ t: "h", level: h[1].length, text: h[2].trim() });
      i++;
      continue;
    }

    // 分隔线
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(line)) {
      blocks.push({ t: "hr" });
      i++;
      continue;
    }

    // 引用
    if (/^>\s?/.test(line)) {
      const body: string[] = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        body.push(lines[i].trim().replace(/^>\s?/, ""));
        i++;
      }
      blocks.push({ t: "quote", lines: body });
      continue;
    }

    // 表格（表头 + 分隔行 + 数据行）
    if (
      line.includes("|") &&
      i + 1 < lines.length &&
      isTableSep(lines[i + 1])
    ) {
      const head = splitRow(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trim().includes("|")) {
        rows.push(splitRow(lines[i].trim()));
        i++;
      }
      blocks.push({ t: "table", head, rows });
      continue;
    }

    // 列表（支持缩进两格的一层嵌套）
    const first = LIST_RE.exec(line);
    if (first) {
      const ordered = /^\d/.test(first[1]);
      const items: ListItem[] = [];
      while (i < lines.length) {
        const cur = lines[i];
        const ct = cur.trim();
        if (!ct) {
          const next = (lines[i + 1] || "").trim();
          const nm = LIST_RE.exec(next);
          if (nm && /^\d/.test(nm[1]) === ordered) {
            i++;
            continue;
          }
          break;
        }
        const mm = LIST_RE.exec(ct);
        if (!mm || /^\d/.test(mm[1]) !== ordered) break;
        const indent = (cur.match(/^\s*/)?.[0] || "").replace(/\t/g, "  ").length;
        items.push({ level: indent >= 2 ? 1 : 0, text: mm[2] });
        i++;
      }
      blocks.push(ordered ? { t: "ol", items } : { t: "ul", items });
      continue;
    }

    // 段落：连续非空且不是别的块起点
    const para: string[] = [];
    while (i < lines.length) {
      const ct = lines[i].trim();
      if (!ct || BLOCK_START_RE.test(ct)) break;
      para.push(ct);
      i++;
    }
    if (para.length === 0) {
      // 兜底：理论上到不了这里，避免任何情况下死循环
      i++;
      continue;
    }
    blocks.push({ t: "p", lines: para });
  }

  return blocks;
}

/** 渲染列表（带一层嵌套） */
function renderList(
  items: ListItem[],
  ordered: boolean,
  keyPrefix: string
): React.ReactNode {
  const nodes: React.ReactNode[] = [];
  let idx = 0;
  let n = 0;
  while (idx < items.length) {
    const item = items[idx];
    if (item.level === 0) {
      const nested: ListItem[] = [];
      let j = idx + 1;
      while (j < items.length && items[j].level > 0) {
        nested.push({ level: 0, text: items[j].text });
        j++;
      }
      nodes.push(
        <li key={`${keyPrefix}-li${n++}`}>
          {renderInline(item.text, `${keyPrefix}-l${n}`)}
          {nested.length > 0 && renderList(nested, ordered, `${keyPrefix}-n${n}`)}
        </li>
      );
      idx = j;
    } else {
      nodes.push(
        <li key={`${keyPrefix}-li${n++}`}>
          {renderInline(item.text, `${keyPrefix}-l${n}`)}
        </li>
      );
      idx++;
    }
  }
  return React.createElement(
    ordered ? "ol" : "ul",
    { key: `${keyPrefix}-list` },
    ...nodes
  );
}

// ---------------------------------------------------------------------------
export interface MarkdownLiteProps {
  text: string;
  className?: string;
  /** 追加在末尾的节点（流式输出的闪烁光标） */
  cursor?: React.ReactNode;
}

export default function MarkdownLite({ text, className, cursor }: MarkdownLiteProps) {
  const blocks = useMemo(() => toBlocks(text || ""), [text]);

  const rendered = blocks.map((b, i) => {
    const isLast = i === blocks.length - 1;
    const key = `b${i}`;
    switch (b.t) {
      case "h": {
        const level = Math.min(b.level, 4);
        const Tag = `h${level}` as keyof React.JSX.IntrinsicElements;
        return (
          <Tag key={key}>
            {renderInline(b.text, key)}
            {isLast ? cursor : null}
          </Tag>
        );
      }
      case "hr":
        return <hr key={key} />;
      case "code":
        return (
          <pre key={key}>
            <code>{b.lines.join("\n")}</code>
          </pre>
        );
      case "quote":
        return (
          <blockquote key={key}>
            {b.lines.map((l, j) => (
              <React.Fragment key={`${key}-${j}`}>
                {renderInline(l, `${key}-${j}`)}
                {j < b.lines.length - 1 ? <br /> : null}
              </React.Fragment>
            ))}
            {isLast ? cursor : null}
          </blockquote>
        );
      case "table":
        return (
          <div className="sr-md-tablewrap" key={key}>
            <table>
              <thead>
                <tr>
                  {b.head.map((c, j) => (
                    <th key={`${key}-h${j}`}>{renderInline(c, `${key}-h${j}`)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {b.rows.map((r, j) => (
                  <tr key={`${key}-r${j}`}>
                    {b.head.map((_, k) => (
                      <td key={`${key}-r${j}c${k}`}>
                        {renderInline(r[k] ?? "", `${key}-r${j}c${k}`)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {isLast ? cursor : null}
          </div>
        );
      case "ul":
      case "ol":
        return (
          <React.Fragment key={key}>
            {renderList(b.items, b.t === "ol", key)}
            {isLast ? cursor : null}
          </React.Fragment>
        );
      default:
        return (
          <p key={key}>
            {b.lines.map((l, j) => (
              <React.Fragment key={`${key}-${j}`}>
                {renderInline(l, `${key}-${j}`)}
                {j < b.lines.length - 1 ? <br /> : null}
              </React.Fragment>
            ))}
            {isLast ? cursor : null}
          </p>
        );
    }
  });

  return <div className={className ? `sr-md ${className}` : "sr-md"}>{rendered}</div>;
}
