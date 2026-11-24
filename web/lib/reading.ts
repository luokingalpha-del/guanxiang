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
