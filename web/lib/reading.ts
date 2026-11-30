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

/* ------------------------------------------------------------------ 主题卡 */

/**
 * 主题卡（docs/46）。字段与后端 `orchestrator.cards.Card` 一一对应。
 *
 * `anchors` 是这张卡的溯源：`[体系.字段=值]`。界面上要翻成人话再显示，
 * 否则读者看到的是"一坨方括号"，等于没有溯源。
 */
export interface ReadingCard {
  index: number;
  title: string;
  observe: string;
  scenes: string[];
  tension: string;
  attempt: string;
  reflect: string[];
  anchors: string[];
  quality?: { kind: string; reason: string }[];
  blocked?: string[];
}

/** 出生信息确认卡：全是输入与规则集，不含解读。精度是一等字段。 */
export interface SubjectCard {
  date?: string | null;
  calendar?: string;
  hour?: number | null;
  minute?: number | null;
  precision?: string;
  precision_label?: string;
  birthplace?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  tz_offset_minutes?: number | null;
  utc?: string | null;
  house_system?: string | null;
  zodiac?: string | null;
  orbs?: Record<string, number> | null;
  uncertainty?: { level?: string; level_desc?: string; missing?: string[];
                  affected_conclusions?: string[] } | null;
}

/** 锚点里的字段名：英文键 → 中文。只翻译常见路径，翻不出就原样显示。 */
const FIELD_LABEL: Record<string, string> = {
  "日主": "日主", "强弱": "身强弱", "格局": "格局", "喜用": "喜用神",
  "大运": "大运", "流年": "流年", "干支": "干支", "十神": "十神",
  "月亮": "月亮", "太阳": "太阳", "上升": "上升", "天顶": "天顶",
  "宫位": "宫位", "星座": "星座", "相位": "相位", "元素": "元素",
  "命宫": "命宫", "主星": "主星", "四化": "四化", "五行局": "五行局",
};

export function fieldLabel(path: string): string {
  const parts = path.split(".").filter(Boolean);
  const last = parts[parts.length - 1] ?? path;
  const named = FIELD_LABEL[last];
  if (named) return named;
  // `行星.月亮.宫位` 这类：取最后一个能翻的段，前面用点连起来便于定位
  return parts.map((part) => FIELD_LABEL[part] ?? part).join(" · ");
}

/** 在已收到的盘面卡片里找一条 facts（三盘一瞥用过，主题卡的时间窗也用）。 */
export function findFact(charts: { payload?: { facts?: { k: string; v: string }[] } }[],
                         key: string): string | undefined {
  for (const chart of charts) {
    const hit = chart.payload?.facts?.find((fact) => fact.k === key);
    if (hit) return hit.v;
  }
  return undefined;
}
