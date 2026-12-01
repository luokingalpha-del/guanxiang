/**
 * 能力地图的数据形状：与 `api/routes/capability.py` 的响应一一对应。
 *
 * 为什么不在这边写死清单：账本在 `engine/capability.py`（代码数据），
 * 前端再抄一份就必然与实现分叉——而这一页的价值恰恰是"说的和做的一致"。
 */

export type CapabilityState = "implemented" | "computable" | "out_of_scope" | "deprecated";

export interface CapabilityItem {
  id: string;
  system: string;
  name: string;
  state: CapabilityState;
  state_label: string;
  spec: string;
  oracle: string[];
  tests: string[];
  reason: string;
  note: string;
  surfaces: string[];
}

export interface CapabilityGroup {
  system: string;
  label: string;
  items: CapabilityItem[];
}

export interface CapabilityPayload {
  groups: CapabilityGroup[];
  counts: Record<string, Record<CapabilityState, number>>;
  states: { value: CapabilityState; label: string }[];
  summary: string;
  problems: string[];
}

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";

export async function loadCapability(): Promise<CapabilityPayload> {
  const response = await fetch(`${API_BASE}/api/capability`, { cache: "no-store" });
  if (!response.ok) throw new Error(`能力地图取不到（HTTP ${response.status}）`);
  return (await response.json()) as CapabilityPayload;
}

/** 状态的视觉口径：已实现用墨色，可算用赭，不做用灰——不做不是耻辱，是信息。 */
export const STATE_TONE: Record<CapabilityState, string> = {
  implemented: "text-ink/80 border-ink/25",
  computable: "text-[#8a6a2a] border-[#8a6a2a]/30",
  out_of_scope: "text-ink/35 border-ink/15",
  deprecated: "text-[#8f241c]/60 border-[#8f241c]/25",
};
