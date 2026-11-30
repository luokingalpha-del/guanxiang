/** 选择式解读的客户端类型与流式调用。 */
import { API_BASE } from "@/lib/api";

export type ReadingMode = "chart" | "zodiac" | "tarot";
export type Focus = "overall" | "career" | "love" | "money" | "study";

export const FOCUS_OPTIONS: { value: Focus; label: string }[] = [
  { value: "overall", label: "整体" },
  { value: "career", label: "事业" },
  { value: "love", label: "感情" },
  { value: "money", label: "财运" },
  { value: "study", label: "成长" },
];

export const READING_URL = `${API_BASE}/api/reading`;
export const TAROT_QUESTIONS_URL = `${API_BASE}/api/tarot/questions`;

/**
 * 出站数据的如实说明：排盘是确定性的，解读要经过模型服务商。
 *
 * 不写"匿名"——四柱与农历本身就是生辰的等价写法（docs/17）。
 * 只写能核的事实：什么在本地、什么会发出去、发出去之后无法收回。
 */
export const PRIVACY_NOTE =
  "排盘由本地引擎完成；生成解读时，盘面会发送给模型服务商。四柱与农历本身即生辰，做不到匿名。";

/** 塔罗问题卡：文案与"更深一层抽几张"都由后端给（engine/tarot/questions.py）。 */
export interface QuestionCard {
  id: string;
  text: string;
  focus: Focus;
  deep_spread: string;
  hint: string;
}

export interface TierOption {
  value: "quick" | "standard" | "deep";
  label: string;
  note: string;
}

export interface TarotQuestions {
  cards: QuestionCard[];
  tiers: TierOption[];
  focus_order: Focus[];
  focus_label: Record<Focus, string>;
}

export const SPREAD_LABEL: Record<string, string> = {
  single: "单张", three: "三张", diamond: "五牌", moon: "月亮四张",
  horseshoe: "马蹄七张", celtic: "凯尔特十字",
};

/** 关注点的中文名。结果页的方向切换与历史记录共用一份，避免两处措辞不一致。 */
export const FOCUS_LABEL: Record<Focus, string> = {
  overall: "整体", career: "事业", love: "感情", money: "财运", study: "成长",
};

/** 一行字概括"这次看的是什么"。结果页副标题与历史记录都用它。 */
export function subtitle(input: ReadingInput): string {
  const slots = (input.slots ?? {}) as Record<string, unknown>;
  const parts: string[] = [];
  if (input.mode === "tarot") {
    const question = (input.question ?? "").trim();
    if (question) parts.push(question.length > 26 ? `${question.slice(0, 26)}…` : question);
    // 牌阵不再由用户选，但结果副标题要写实际抽了几张——六种牌阵都得有名字，
    // 否则"更深一层"抽了十张，副标题还写"三张"。
    if (input.spread) parts.push(SPREAD_LABEL[input.spread] ?? input.spread);
  } else if (input.mode === "zodiac") {
    if (input.zodiac_sign) parts.push(`${input.zodiac_sign}座`);
  } else {
    if (slots.birth_date) parts.push(String(slots.birth_date));
    if (slots.hour !== null && slots.hour !== undefined) {
      parts.push(`${String(slots.hour).padStart(2, "0")}:${String(slots.minute ?? 0).padStart(2, "0")}`);
    } else {
      parts.push("时辰未知");
    }
  }
  parts.push(FOCUS_LABEL[input.focus] ?? "整体");
  return parts.join(" · ");
}

export interface ReadingInput {
  mode: ReadingMode;
  slots?: Record<string, unknown>;
  zodiac_sign?: string | null;
  focus: Focus;
  question?: string;
  /** 塔罗问题卡 id：给了就以卡片文案为问题，牌阵由后端按 tier 决定 */
  card_id?: string | null;
  spread?: string;
  tier?: "quick" | "standard" | "deep";
}

export interface ReadingChart {
  kind: string;
  summary: string;
  anchors?: string[];
  /** 塔罗：牌面；星座：属性；八字/紫微：命中的知识库条目（供 `[KB.id]` 锚点显示读法）。
   *  只在需要画图/解释锚点时出现，完整盘面走 /api/chart */
  payload?: {
    cards?: { position?: string; name: string; reversed: boolean;
              is_major?: boolean; asks?: string }[];
    spread?: string;
    spread_name?: string;
    seed?: number;
    time_factor?: string;
    sign?: string;
    element?: string;
    modality?: string;
    ruler?: string;
    traits?: string[];
  boundary?: string;
    /** 三盘一瞥：后端从盘里取的 4–5 条事实（`engine/orchestrator/glance.py`）。
     *  卡片上的每个值都必须与盘面原始 JSON 一致——这里不做换算 */
    facts?: { k: string; v: string }[];
    /** 八字：八个字（年/月/日/时 的干与支 + 各自五行） */
    pillars?: { label: string; gan: string; zhi: string;
                gan_wuxing: string; zhi_wuxing: string }[];
    /** 紫微：本命四化（禄/权/科/忌 各落哪颗星） */
    sihua?: { kind: string; star: string }[];
    /** 五行/元素分布（八字用 `wuxing_balance.percent`，星盘用 `balance.elements`） */
    elements?: Record<string, number>;
    /** 与 `chart.knowledge` 同形；知识库索引靠它把机器 id 换成读法 */
    knowledge?: {
      id: string;
      claim: string;
      counter?: string;
      strength?: string;
      evidence?: { level?: string; book?: string };
    }[];
  };
}

export interface Suggestion {
  when: string;
  do: string;
  verify: string;
  /** 「为什么是这条」：模型给的解释行（≤20 字）；老格式没有这一行 */
  why?: string;
}
