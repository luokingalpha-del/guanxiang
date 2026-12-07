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
 * - `[citation:胡说八道]`：壳里既不是锚点，也不是点分的知识库 id。
 *   若壳内**像书名/篇名**（`looksLikeTitle`），把壳剥掉、**内容留下**当正文
 *   （`[citation:滴天髓]` → 显示「滴天髓」）；
 *   否则整条不显示——这层壳承诺了一个出处，而壳里的东西没有可核对的形状，
 *   留下来读者读到的就是"一个没有出处的出处"（`胡说八道` 不是书，也不是条目），
 *   退成纯文本的 id 又正是本轮要消灭的"小写 id 堆在正文里"。
 *   为什么两档要分开：书名是有意义的文本，"宁可少一个装饰也不给假出处"不能
 *   连真内容一起丢；而后端 `iter_citations()` 对两者都不算引用，口径仍一致。
 *
 * **删掉引用之后的标点**（P5-65）：整条被删时，它两侧的标点会撞在一起
 * （`外财，[citation:胡说八道]，但不宜` → 「外财，，但不宜」）。删完要收拢：
 * 两侧都是标点就只留一个（同类留一个；有一侧是句末标点 `。！？` 就留句末；
 * 否则留前一个），句首被删则去掉紧随的行首标点。收拢只发生在**被删引用两侧**，
 * 不做全局改写——正常正文的标点一个都不动。
 *
 * `KB`（知识库）那一档特殊：悬停不能只给 `zw.qisha.ming` 这种机器 id，
 * 要给出原文、落点、读法、依据档和失效条件——所以它接受一份 id → 条目的索引。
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

/** 中文标点（收拢用）。只认这几个——它们是"删掉引用后可能撞车"的那些。 */
const PUNCT = new Set(["，", "。", "、", "；", "：", "！", "？", ",", ".", ";", ":", "!", "?"]);
/** 句末标点：两侧撞车时优先保留它（"外财，" + "。但" 留句号）。 */
const SENTENCE_END = new Set(["。", "！", "？", ".", "!", "?"]);

/**
 * 壳里那段字像不像书名/篇名。
 *
 * 判据：**在本仓底本书名表里**、或是 `卷五·論偏官` 这种卷次式篇名。
 * 为什么不用"几个汉字"这种形状判据：`[citation:胡说八道]` 也是 4 个汉字，
 * 形状判据会把它当书名留下来——那等于让一句胡话冒充出处，比删掉更糟。
 * 名单来源：`engine/knowledge/data/canon/*.json` 的 `book` 字段
 * （`三命通會` / `淵海子平` / `滴天髓` / `紫微斗數全書` / `周易` / `梅花易數` 等，
 * 简繁两种写法都收），前端无法 import 后端，故在此手工同步——**加一本底本要两处一起加**。
 * 代价：名单外的书名（例如新收的底本）会被整条删掉，宁可少显示一个书名，
 * 也不让机器 id 或胡话漏进正文；真遇到就补名单并加一条反证测试。
 */
const BOOK_TITLES = new Set([
  "三命通會", "三命通会", "淵海子平", "渊海子平", "滴天髓", "紫微斗數全書", "紫微斗数全书",
  "紫微斗數", "紫微斗数", "周易", "梅花易數", "梅花易数", "窮通寶鑑", "穷通宝鉴",
  "子平真詮", "子平真诠", "神峰通考", "星平會海", "星平会海",
]);

function looksLikeTitle(value: string): boolean {
  const text = value.trim();
  if (!text) return false;
  if (BOOK_TITLES.has(text)) return true;
  // 卷次式篇名：`卷五·論偏官`、`卷一·問…`——它指向底本里的一篇，不是一条机器 id。
  return /^卷[一二三四五六七八九十百]+[·．.、]?\S{1,12}$/.test(text);
}

/** 被删引用两侧的标点该怎么收：返回调整后的（左, 右）。 */
function collapsePunctuation(left: string, right: string): [string, string] {
  const tail = left.slice(-1);
  const head = right.slice(0, 1);
  if (!tail || !head) return [left, right];
  if (!PUNCT.has(tail) || !PUNCT.has(head)) return [left, right];
  if (tail === head) return [left, right.slice(1)];            // 「，，」→「，」
  if (SENTENCE_END.has(tail)) return [left, right.slice(1)];   // 「，。」→「。」
  if (SENTENCE_END.has(head)) return [left.slice(0, -1), right]; // 「，。」→ 保留右侧句号
  return [left, right.slice(1)];                                // 「，、」→ 留前一个
}

function split(text: string): Piece[] {
  const pieces: Piece[] = [];
  /** 被整条删掉的引用所在的"片边界"下标（下一个 text 片会落在这里）。 */
  const dropped: number[] = [];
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
    } else if (groups.drop !== undefined) {
      const inner = groups.drop ?? "";
      // 像书名：剥壳留内容；否则整条删，并记下边界等会儿收拢标点。
      if (looksLikeTitle(inner)) pieces.push({ kind: "text", value: inner });
      else dropped.push(pieces.length);
    }
    last = start + match[0].length;
  }
  if (last < text.length) pieces.push({ kind: "text", value: text.slice(last) });

  // 从右往左收拢：改动只落在被删引用两侧那一个字符上，别处一个字不动。
  for (const gap of [...dropped].sort((a, b) => b - a)) {
    const prev = pieces[gap - 1];
    const next = pieces[gap];
    if (!next || next.kind !== "text") continue;
    if (!prev) {
      // 引用在句首：去掉紧随的行首标点（「，开头」→「开头」）。
      next.value = next.value.replace(/^[，。、；：,.;:!?]/, "");
      continue;
    }
    if (prev.kind !== "text") continue;
    const [left, right] = collapsePunctuation(prev.value, next.value);
    prev.value = left;
    next.value = right;
  }

  // 合并相邻文本片：既让"什么都没变"能被识别成原样返回，也少几个 span。
  const merged: Piece[] = [];
  for (const piece of pieces) {
    if (piece.kind === "text" && piece.value === "") continue;
    const previous = merged[merged.length - 1];
    if (piece.kind === "text" && previous?.kind === "text") previous.value += piece.value;
    else merged.push(piece);
  }
  return merged;
}

/**
 * 知识库锚点的悬停文案，顺序固定的六段（P5-70）：
 * **原文 → 落点（有就写，书名 · 篇/卷）→ 读法 → 依据档 → 不适用 → 强度**。
 *
 * 为什么原文排最前：读者核一条"补"注，第一个问题是**书上到底怎么写的**，
 * 第二个才是"这句话落在哪一篇"，最后才轮到我们据此读成什么。把读法放最前，
 * 读起来就成了"我们的结论＋一个装饰性的书名"，而 P5-70 之前悬停里根本没有原文——
 * 我们的话和古书的话在版面上无从分辨。
 *
 * 没有原文时**分两种说法**，不许混：
 * - `quoteKnown === false`（载荷没带证据，比如解读页的卡片负载）：写「本页没有下发」，
 *   并指出去哪儿看（同一张卡下方的「原典依据」）——那是"没查"，不是"没有"；
 * - 查过来源链、主源确实没有原文：写「这一条没有可引原文」。
 * 两种都不拿 `claim` 顶上去：在"原文："后面接一句我们自己的解释，
 * 等于替那本书认领它没说过的话。
 * 读法一律带「读法：」标签，让读者一眼看出那是我们的话。
 *
 * 落点为空时整段省掉，改在依据档后注明「未核校原文」——
 * 有落点就绝不写这句，一边列段落一边声明没核过是两句里必有一句假话。
 */
function kbTitle(note: KnowledgeNote | undefined, body: string): string {
  if (!note) return `知识库条目 ${body}（本页未取得条目正文）`;
  const source = [note.level, note.book].filter(Boolean).join("·");
  const locators = note.locators ?? [];
  const lines: string[] = [];
  // ① 原文：主源逐字原文，一字不改、不截断；没有就分开说"没下发"与"确实没有"。
  if (note.quote) lines.push(`原文：${note.quote}`);
  else if (note.quoteKnown === false) {
    lines.push("原文：本页没有下发（这张卡下方的「原典依据」里有）");
  } else {
    lines.push("原文：这一条没有可引原文");
  }
  // ② 落点：有才写（没落点下面那句会说清楚，不在这里留一行"无"）。
  for (const locator of locators) {
    const where = [locator.book, locator.paragraph].filter(Boolean).join(" · ");
    lines.push(`落点：${where}${locator.checked ? "（引文已与本仓底本快照逐字核过）" : ""}`);
  }
  // ③ 读法：这一条是我们的话，所以带标签——没有标签，读法就成了伪原文。
  lines.push(`读法：${note.claim}`);
  // ④ 依据档：档位 + 书名；没落点才在这里补「未核校原文」。
  const basis = source ? `依据：${source}` : "依据：未标注";
  lines.push(locators.length === 0 ? `${basis}（通行读法，未核校原文）` : basis);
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
