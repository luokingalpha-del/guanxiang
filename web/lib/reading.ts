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
    parts.push(input.spread === "single" ? "单张" : "三张");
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
  spread?: string;
  tier?: "quick" | "standard" | "deep";
}

export interface ReadingChart {
  kind: string;
  summary: string;
  anchors?: string[];
  /** 塔罗：牌面；星座：属性。只在需要画图时出现，完整盘面走 /api/chart */
  payload?: {
    cards?: { position?: string; name: string; reversed: boolean; is_major?: boolean }[];
    spread?: string;
    spread_name?: string;
    seed?: number;
    time_factor?: string;
    sign?: string;
    element?: string;
    modality?: string;
    ruler?: string;
    traits?: string[];
  };
}

export interface Suggestion {
  when: string;
  do: string;
  verify: string;
}
