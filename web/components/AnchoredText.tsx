"use client";

/**
 * 把正文里的锚点标记渲染成「小字夹注」。
 *
 * 为什么需要它：锚点 `[八字.日主.强弱=身弱]` 是给校验器看的机器语法，
 * 不是给读者看的。直接落进正文，用户读到的是一串方括号和英文点号——
 * 版式上像坏掉的 Markdown，语义上也没有任何帮助（按规则，锚点值本来就
 * 必须已经出现在这句话里，例如"身弱"）。
 *
 * 做法：换成宋版书式的夹注——一个字（八/紫/星/塔），
 * 悬停显示完整出处。想核对的人仍能核对，不想看的人读到的是一句干净的中文。
 */

const ANCHOR_RE = /\[(八字|紫微|星盘|占星|塔罗|KB)\.([^\]\n]+)\]/g;

const MARKS: Record<string, string> = {
  八字: "八",
  紫微: "紫",
  星盘: "星",
  占星: "星",
  塔罗: "塔",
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

export default function AnchoredText({ text }: { text: string }) {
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
            title={`${piece.system}.${piece.body}`}
            className="ml-0.5 cursor-help align-super text-[9.5px] tracking-[0.08em] text-[#8f241c]/45 transition-colors hover:text-[#8f241c]"
          >
            {MARKS[piece.system] ?? "·"}
          </sup>
        ),
      )}
    </>
  );
}
