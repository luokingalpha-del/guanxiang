/**
 * 知识库台账的数据形状：与 `api/routes/knowledge.py` 的响应一一对应。
 *
 * 为什么不在这边写死条目或计数：49 条是**代码数据**（`engine/knowledge/rules_*.py`），
 * 前端再抄一份就必然与真表分叉——而这一页的全部价值就是"引的是什么、核到哪一步"
 * 说得跟引擎里一模一样。docs/22 定的三个禁用词同理：我们一条影印原文都没核过，
 * 写了就是自吹，所以这页的文案里一个都不出现。
 */

import { API_BASE } from "@/lib/api";

/** 一个出处：某本书的某个版本里的某一段（`Source.to_dict()` 原样 + 层归属）。 */
export interface KnowledgeSource {
  book: string;
  edition: string;
  paragraph: string;
  url: string;
  retrieved: boolean;
  /** 书名（版本），报告与清单里都用它 */
  label: string;
  /** 段落就是这条正文本身（口诀韵文），不是书页落点 */
  paragraph_is_text: boolean;
  /** 原典 / 语料 / 自撰（docs/62 §1 的三层；由坐标是否存在判，不按书名） */
  layer: string;
  layer_label: string;
  /** 原典层才有：页面版本号与重取时间（`is_canonical` 的四件套之一） */
  revision: string;
  retrieved_at: string;
  /** 影印本 / 電子本 / 未校勘 */
  collation: string;
  /** 版本谱系：判"是不是同一个祖本"用 */
  lineage: string;
  /** 这本书里那句话的原文（≤300 字） */
  quote: string;
}

export interface KnowledgeItem {
  id: string;
  system: string;
  system_label: string;
  level: string;          // 口诀 / 通行说法 / 本工具推演
  status: string;         // draft / cited / corroborated / verified
  status_label: string;
  status_rank: number;
  outbound: boolean;
  strength: string;       // 主证 / 旁证
  topic: string;
  tags: string[];
  claim: string;
  counter: string;
  /** 能复现的那句话：这一页要让人核的就是它凭什么这么写 */
  evidence_text: string;
  book: string;
  when: string[][];
  /** 命中条件的人话（后端把谓词翻好，前端不另译一遍） */
  when_summary: string;
  /** 能指到书页的段落数（0 = 没有落点；口诀的段落不算落点） */
  paragraph_locators: number;
  sources: KnowledgeSource[];
}

export interface KnowledgeBookRow {
  book: string;
  edition: string;
  label: string;
  retrieved: boolean;
  paragraphs: string[];
  paragraph_count: number;
  has_paragraph: boolean;
  paragraph_is_text: boolean;
  items: string[];
  count: number;
  levels: Record<string, number>;
  systems: string[];
}

export interface KnowledgeGap {
  key: string;
  title: string;
  statement: string;
  need: string;
  counts: Record<string, number>;
}

export interface KnowledgeTally {
  total: number;
  by_level: Record<string, number>;
  by_status: Record<string, number>;
}

export interface KnowledgeCounts {
  total: number;
  /** 与 `engine.knowledge.stats()` 同形：测试钉住两者相等 */
  by_system: Record<string, KnowledgeTally>;
  systems: ({ value: string; label: string } & KnowledgeTally)[];
  by_level: Record<string, number>;
  by_status: Record<string, number>;
  cross: Record<string, Record<string, Record<string, number>>>;
}

export interface KnowledgeMeta {
  value: string;
  label: string;
  criteria: string;
  count: number;
  rank?: number;
  outbound?: boolean;
}

/** K6 的逐条版：不只给数，给 id。页面上必须能让读者照着 id 去挑错。 */
export interface KnowledgeTransparencyList {
  count: number;
  ids: string[];
  note: string;
}

export interface KnowledgeTransparency {
  derived: KnowledgeTransparencyList;
  common_without_locator: KnowledgeTransparencyList;
}

export interface KnowledgePayload {
  counts: KnowledgeCounts;
  levels: KnowledgeMeta[];
  statuses: KnowledgeMeta[];
  sources: KnowledgeBookRow[];
  items: KnowledgeItem[];
  gaps: KnowledgeGap[];
  /** 自撰条目与「通行说法但无落点」的条目，逐条点名（K6） */
  transparency: KnowledgeTransparency;
}

export async function loadKnowledge(): Promise<KnowledgePayload> {
  const response = await fetch(`${API_BASE}/api/knowledge`, { cache: "no-store" });
  if (!response.ok) throw new Error(`知识库台账取不到（HTTP ${response.status}）`);
  return (await response.json()) as KnowledgePayload;
}

/**
 * 状态的视觉口径：四档一路加重——未落地灰、已引墨、已互校赭、已核原文朱。
 * 颜色不是装饰：它让"49 条全在同一档"这件事在列表里一眼可见。
 */
export const STATUS_TONE: Record<string, string> = {
  draft: "text-ink/35 border-ink/15",
  cited: "text-ink/70 border-ink/25",
  corroborated: "text-[#8a6a2a] border-[#8a6a2a]/30",
  verified: "text-[#8f241c] border-[#8f241c]/30",
};

/** 档位不排强弱（口诀与通行说法不是同一把尺子），所以只用一种墨色，靠正文说话。 */
export const LEVEL_TONE = "text-ink/55 border-ink/15";
