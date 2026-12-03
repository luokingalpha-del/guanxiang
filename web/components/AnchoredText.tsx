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
 * 三种形态（P5-63，此前只认第一种）：
 * - `[八字.…]` 与 `[citation:八字.…]`：**同一个锚点**。`citation:` 是外壳不是证据
 *   （P5-39 已让后端判据认它），所以壳层对读者不该有任何存在感——同样是那个小字。
 * - `[KB.…]`、`[citation:KB.…]`、`[citation:zd.shizi.work]`：知识库引用，走 kbTitle。
 *   写手侧只教过 `[citation:<knowledge[].id>]`，也就是说正文里最常见的长形态
 *   根本不是 `KB.` 开头——旧正则漏的正是这一档。
 * - `[citation:胡说八道]`：壳里既不是锚点，也不是点分的知识库 id。**整条不显示**。
 *   理由：这层壳承诺了一个出处，而壳里的东西没有可核对的形状；把它当正文留下来，
 *   读者读到的就是"一个没有出处的出处"（`胡说八道` 不是书，也不是条目），
 *   退成纯文本的 id 又正是本轮要消灭的"小写 id 堆在正文里"。宁可少一个装饰，
 *   也不给一个假出处——后端 `iter_citations()` 同样不把它算作引用，两边口径一致。
 *
 * `KB`（知识库）那一档特殊：悬停不能只给 `zw.qisha.ming` 这种机器 id，
 * 要给出读法、依据档和失效条件——所以它接受一份 id → 条目的索引。
 * 索引没有时退化成只显示 id，不猜内容（猜出来的"依据"正是本轮最想避免的东西）。
 */

import type { KnowledgeNote } from "@/lib/report";
import { CITATION_TOKEN_SOURCE } from "@/lib/citations";

const MARKS: Record<string, string> = {
  八字: "八",
  紫微: "紫",
  星盘: "星",
  占星: "星",
  // 星座是第四张盘，与星盘/占星同一个「星」字：读者只需要知道"这条出自盘面"。
  星座: "星",
  塔罗: "塔",
  // 合盘用「合」：这一档的出处是"两个人的盘交叉"，不是任何一个人的盘面。
  合盘: "合",
  // 卦（梅花易数）：与上面几档同一个位置、同一个小字，不另做一套夹注。
  卦: "卦",
  KB: "补",
};

type Piece =
  | { kind: "text"; value: string }
  | { kind: "bold"; value: string }
  | { kind: "anchor"; system: string; body: string };

/**
 * 一趟扫描两件事：`**结构**` 这类加粗小标题，和引用（含 `citation:` 外壳）。
 * 深度版依据段用加粗小标题分层，正文是 `whitespace-pre-wrap` 直接渲染的——
 * 不处理这两个星号，用户就会看到"**结构**"四个字符，和当初锚点原样落进正文
 * 是同一类问题。
 *
 * 引用那半边（含 `citation:` 外壳与知识库 id）的语法在 `@/lib/citations`，
 * 与后端 `verify.KIND_BY_PREFIX` 对账；这里不再抄第二份前缀清单。
 */
const TOKEN_RE = new RegExp(
  String.raw`\*\*(?<bold>[^*\n]{1,40})\*\*|` + CITATION_TOKEN_SOURCE, "g");

function split(text: string): Piece[] {
  const pieces: Piece[] = [];
  let last = 0;
  for (const match of text.matchAll(TOKEN_RE)) {
    const start = match.index ?? 0;
    if (start > last) pieces.push({ kind: "text", value: text.slice(last, start) });
    const groups = match.groups ?? {};
    if (groups.prefix !== undefined) {
      pieces.push({ kind: "anchor", system: groups.prefix, body: groups.body ?? "" });
    } else if (groups.kbId !== undefined) {
      pieces.push({ kind: "anchor", system: "KB", body: groups.kbId });
    } else if (groups.bold !== undefined) {
      pieces.push({ kind: "bold", value: groups.bold });
    }
    // 剩下的只有 `drop`（`[citation:胡说八道]`）：不产出任何片段，
    // 也就是连方括号带 `citation:` 一起消失。见文件头第三条。
    last = start + match[0].length;
  }
  if (last < text.length) pieces.push({ kind: "text", value: text.slice(last) });
  return pieces;
}

/** 知识库锚点的悬停文案：读法 + 依据档 + 失效条件，三样一起给。 */
function kbTitle(note: KnowledgeNote | undefined, body: string): string {
  if (!note) return `知识库条目 ${body}（本页未取得条目正文）`;
  const source = [note.level, note.book].filter(Boolean).join("·");
  const locators = note.locators ?? [];
  const lines = [note.claim, source ? `依据：${source}` : "依据：未标注"];
  // 有落点就写落点；没有落点才说「未核校原文」。
  // 不能一边列出段落一边声明没核过——那是两句里必有一句假话。
  if (locators.length === 0) {
    lines[1] = `${lines[1]}（通行读法，未核校原文）`;
  } else {
    for (const locator of locators) {
      const where = [locator.book, locator.paragraph].filter(Boolean).join(" · ");
      lines.push(`落点：${where}${locator.checked ? "（引文已与本仓底本快照逐字核过）" : ""}`);
    }
  }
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
  // 一个字都没动才原样吐回：既保住"纯文本不带 span"的既有输出，
  // 也不会把"只含一条被丢弃的 citation"的句子重新变成原文。
  if (pieces.length === 1 && pieces[0].kind === "text" && pieces[0].value === text) {
    return <>{text}</>;
  }
  return (
    <>
      {pieces.map((piece, index) =>
        piece.kind === "text" ? (
          <span key={index}>{piece.value}</span>
        ) : piece.kind === "bold" ? (
          // 深度版的四层小标题（结构 / 机制 / 时间 / 互证与反证）：
          // 小一号字 + 字距，读起来像分节标题，而不是正文里的一句强调。
          <strong key={index}
                  className="mr-1 block pt-3 text-[11.5px] font-medium tracking-[0.2em] text-[#8f241c]/70">
            {piece.value}
          </strong>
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
