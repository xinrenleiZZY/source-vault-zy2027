/**
 * ASIN 文本解析（与后端 app/services/asin_text.py 同口径）
 *
 * 用于「多项精确搜索」：统计识别数量、超限提示、提交前归一。
 * 规则：按空白/中英文逗号/分号/顿号/竖线切分；大写归一；能抠出 B0 开头的 10 位则取之，
 * 否则要求整项是 10 位字母数字；丢弃空项与非法项，去重保序。
 */

const SEPARATORS = /[\s,;，；、|\t]+/;
const ASIN_TOKEN = /^[A-Z0-9]{10}$/;
const B0_ASIN = /B0[A-Z0-9]{8}/;

export function parseAsins(value: string | string[] | null | undefined): string[] {
  const out: string[] = [];
  const items = Array.isArray(value) ? value : [value ?? ""];
  for (const item of items) {
    for (const raw of String(item).split(SEPARATORS)) {
      let token = raw.trim().toUpperCase();
      if (!token) continue;
      const m = B0_ASIN.exec(token);
      if (m) token = m[0];
      else if (!ASIN_TOKEN.test(token)) continue;
      if (!out.includes(token)) out.push(token);
    }
  }
  return out;
}
