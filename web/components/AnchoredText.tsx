"use client";

/**
 * 把正文里的锚点标记渲染成「小字夹注」。
 *
 * 为什么需要它：锚点 `[八字.日主.强弱=身弱]` 是给校验器看的机器语法，
 * 不是给读者看的。直接落进正文，用户读到的是一串方括号和英文点号——
 * 版式上像坏掉的 Markdown，语义上也没有任何帮助（按规则，锚点值本来就
 * 必须已经出现在这句话里，例如"身弱"）。
 *
 * 做法：换成宋版书式的夹注——一个字（八/紫/星/塔/补），
 * 悬停显示完整出处。想核对的人仍能核对，不想看的人读到的是一句干净的中文。
 *
 * `KB`（知识库）那一档特殊：悬停不能只给 `zw.qisha.ming` 这种机器 id，
 * 要给出读法、依据档和失效条件——所以它接受一份 id → 条目的索引。
 * 索引没有时退化成只显示 id，不猜内容（猜出来的"依据"正是本轮最想避免的东西）。
 */

import type { KnowledgeNote } from "@/lib/report";

const ANCHOR_RE = /\[(八字|紫微|星盘|占星|塔罗|合盘|KB)\.([^\]\n]+)\]/g;

const MARKS: Record<string, string> = {
  八字: "八",
  紫微: "紫",
  星盘: "星",
  占星: "星",
  塔罗: "塔",
  // 合盘用「合」：这一档的出处是"两个人的盘交叉"，不是任何一个人的盘面。
  合盘: "合",
  KB: "补",
};

type Piece =
  | { kind: "text"; value: string }
  | { kind: "anchor"; system: string; body: string };

function split(text: string): Piece[] {
  const pieces: Piece[] = [];
  let last = 0;
  for (const match of text.matchAll(ANCHOR_RE)) {
    const start = match.index ?? 0;
    if (start > last) pieces.push({ kind: "text", value: text.slice(last, start) });
    pieces.push({ kind: "anchor", system: match[1], body: match[2] });
    last = start + match[0].length;
  }
  if (last < text.length) pieces.push({ kind: "text", value: text.slice(last) });
  return pieces;
}

/** 知识库锚点的悬停文案：读法 + 依据档 + 失效条件，三样一起给。 */
function kbTitle(note: KnowledgeNote | undefined, body: string): string {
  if (!note) return `知识库条目 ${body}（本页未取得条目正文）`;
  const source = [note.level, note.book].filter(Boolean).join("·");
  const lines = [
    note.claim,
    source ? `依据：${source}（通行读法，未核校原文）` : "依据：未标注（通行读法，未核校原文）",
  ];
  if (note.counter) lines.push(`不适用：${note.counter}`);
  if (note.strength) lines.push(`强度：${note.strength}`);
  return lines.join("\n");
}

export default function AnchoredText({ text, knowledge }: {
  text: string;
  /** id → 条目。缺省时知识库锚点退化成只显示 id，不猜内容。 */
  knowledge?: Record<string, KnowledgeNote>;
}) {
  if (!text) return null;
  const pieces = split(text);
  if (!pieces.some((piece) => piece.kind === "anchor")) {
    return <>{text}</>;
  }
  return (
    <>
      {pieces.map((piece, index) =>
        piece.kind === "text" ? (
          <span key={index}>{piece.value}</span>
        ) : (
          <sup
            key={index}
            title={piece.system === "KB"
              ? kbTitle(knowledge?.[piece.body], piece.body)
              : `${piece.system}.${piece.body}`}
            className="ml-0.5 cursor-help align-super text-[9.5px] tracking-[0.08em] text-[#8f241c]/45 transition-colors hover:text-[#8f241c]"
          >
            {MARKS[piece.system] ?? "·"}
          </sup>
        ),
      )}
    </>
  );
}
