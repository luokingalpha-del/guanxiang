/**
 * 依据段 → 「层 + 点」的纯解析。放在这里而不是组件里，是为了能单独跑测试：
 * 排版错了用户看不出原因，只看到一个"没分点"的字墙。
 *
 * 分点顺序：
 * - 模型照约定写成 `- 一条` → 按行拆；
 * - 多行都以「星象：」开头且带星座锚点 → 按行拆；
 * - 万一它还是整段 → 按句号/分号拆兜底；
 * - 拆不开（一整段没有句末标点）→ 原样一条，宁可不分点也不硬切。
 */

const HEADING_RE = /\*\*([^*\n]{1,24})\*\*/g;
const BULLET_RE = /^\s*(?:[-·•*]|\d+[.、)])\s+/;

export type ReasonBlock = { heading: string; items: string[] };

export function splitReasonItems(body: string): string[] {
  const lines = body.split("\n").map((line) => line.trim()).filter(Boolean);
  if (lines.length === 0) return [];
  const bullets = lines.filter((line) => BULLET_RE.test(line));
  if (bullets.length >= 2) {
    return lines.map((line) => line.replace(BULLET_RE, "").trim()).filter(Boolean);
  }
  if (
    lines.length >= 2 &&
    lines.every((line) => /^星象\s*[：:]/.test(line) && /\[星座\.[^\]]+\]/.test(line))
  ) {
    return lines;
  }
  const sentences = body
    .split(/(?<=[。；;])\s*/)
    .map((line) => line.trim())
    .filter((line) => line.length >= 8);
  return sentences.length >= 2 ? sentences : [body.trim()];
}

export function parseReason(text: string): ReasonBlock[] {
  const source = text || "";
  const marks = Array.from(source.matchAll(HEADING_RE));
  if (marks.length === 0) {
    return [{ heading: "", items: splitReasonItems(source) }];
  }
  const blocks: ReasonBlock[] = [];
  const intro = source.slice(0, marks[0].index ?? 0).trim();
  if (intro) blocks.push({ heading: "", items: splitReasonItems(intro) });
  marks.forEach((mark, index) => {
    const start = (mark.index ?? 0) + mark[0].length;
    const end = index + 1 < marks.length ? (marks[index + 1].index ?? source.length) : source.length;
    blocks.push({ heading: mark[1].trim(), items: splitReasonItems(source.slice(start, end)) });
  });
  return blocks.filter((block) => block.heading || block.items.length > 0);
}
