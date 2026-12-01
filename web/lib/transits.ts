/**
 * 行运位置层（P3-A）：`POST /api/astro/transits` 的数据形状、调用与纯逻辑。
 *
 * 三条与这一页绑定的事实，写在这里而不是散在页面里：
 *
 * 1. **它是位置层，不是事件层**。同样的行运在不同生活里对应什么，不在这份数据里，
 *    也不该由前端补一句话去暗示（`ruleset.not_computed` 第一条就是这个）。
 * 2. **`phase` 有三态**，其中 `unknown` 是"变化极小，不判"，不是"入相"的别名。
 *    默认成入相会让读者看到一个不存在的方向，所以这里只在明确的两态里给方向。
 * 3. **时区是退化的**：本命盘输入只有地名 + 偏移分钟，没有 IANA 时区名，
 *    所以行运时刻的偏移要靠 `tz_offset_minutes` 传，或者退回出生时的那个偏移并写警告。
 *    这不是 bug，是必须显示出来的不确定性（`TZ_SOURCE_LABEL` 负责把它说成人话）。
 *
 * 类型与 `api/schemas.py::TransitsOut` 逐键对应，前端不另立一份命名。
 */

import { API_BASE } from "@/lib/api";

/** 引擎报的四种时区来源（`engine/astro/transits.py::transits` 的 when.tz_source）。 */
export type TransitTzSource = "explicit" | "iana" | "natal" | "embedded";

export interface TransitWhen {
  requested: string;
  date_only: boolean;
  local: string;
  utc: string;
  tz_offset_minutes: number;
  tz_source: TransitTzSource;
  julian_day: number;
}

export interface TransitNatalMeta {
  birth_utc: string | null;
  place: string | null;
  latitude: number | null;
  longitude: number | null;
  house_system: string | null;
  house_system_fallback: string | null;
  polar_latitude: boolean | null;
  houses_available: boolean;
}

export interface TransitPlanet {
  name: string;
  lon: number;
  sign: string;
  deg_in_sign: number;
  speed: number;
  retrograde: boolean;
  house: number;
  house_cusp_start: number;
  house_cusp_end: number;
}

export type TransitPointKind = "planet" | "node" | "angle" | "derived_angle";

export interface TransitTarget {
  name: string;
  kind: TransitPointKind;
  lon: number;
  /** 天体行本身不落宫（宫位属于"本命盘的某个点落在第几宫"），所以角度是 null */
  house: number | null;
  sign: string;
  deg_in_sign: number;
  derived_from?: string;
}

/** 三态：入相 / 出相 / 不判。`applying` 与 `phase` 永远同义（引擎侧有测试守着）。 */
export type TransitPhase = "入相" | "出相" | "unknown";

export interface TransitAspect {
  transit: string;
  natal: string;
  natal_kind: TransitPointKind;
  type: string;
  exact_angle: number;
  separation: number;
  orb: number;
  orb_limit: number;
  applying: boolean | null;
  phase: TransitPhase;
}

export interface TransitRuleset {
  engine: string;
  engine_version: string;
  layer: string;
  backend: string;
  ephemeris: string;
  zodiac: string;
  transit_bodies: string[];
  aspect_targets: string;
  aspects: string;
  orbs: Record<string, number>;
  houses: string;
  time_basis: string;
  phase_basis: string;
  not_computed: string[];
  reproduce: string;
}

export interface TransitPayload {
  transit_source: string;
  layer: string;
  when: TransitWhen;
  natal: TransitNatalMeta;
  planets: TransitPlanet[];
  targets: TransitTarget[];
  aspects: TransitAspect[];
  ruleset: TransitRuleset;
  note: string;
  warnings: string[];
}

export interface TransitsRequest {
  /** 与本命盘同形的出生信息（`lib/birth.ts::birthSlots` 的返回值） */
  slots: Record<string, unknown>;
  /** 行运时刻，'YYYY-MM-DD[ HH:MM]'。留空 = 此刻（服务端取带时区的当前时刻） */
  when?: string;
  /** 该时刻的 UTC 偏移（分钟）。只在给了 when 时有意义（理由见页面里的说明） */
  tz_offset_minutes?: number;
}

export async function postTransits(req: TransitsRequest): Promise<TransitPayload> {
  const resp = await fetch(`${API_BASE}/api/astro/transits`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!resp.ok) throw new Error(await errorText(resp));
  return (await resp.json()) as TransitPayload;
}

/**
 * 错误文案：优先用后端的 `message`（统一契约），再退 `detail`。
 *
 * `detail` 可能是字符串（路由自己抛的）**也可能是数组**（Pydantic 校验失败）。
 * 直接展示数组会露出 `{'type': 'dict_type', 'loc': [...]}` 这种内部结构，
 * 所以数组只报一句人话，具体哪一格要用户自己看表单。
 */
async function errorText(resp: Response): Promise<string> {
  try {
    const payload = (await resp.json()) as { message?: string; detail?: unknown };
    if (typeof payload.message === "string" && payload.message.trim()) return payload.message;
    if (typeof payload.detail === "string" && payload.detail.trim()) return payload.detail;
    if (Array.isArray(payload.detail)) return `请求没通过校验（HTTP ${resp.status}），检查一下填的日期与时刻`;
  } catch {
    /* 响应不是 JSON */
  }
  return `行运没有算出来（HTTP ${resp.status}）`;
}

/** 时区来源的人话。`natal` 那条必须显得"不牢"——它就是退化路径。 */
export const TZ_SOURCE_LABEL: Record<TransitTzSource, string> = {
  embedded: "随请求给的时刻（精确）",
  explicit: "你指定的偏移",
  iana: "IANA 历史时区规则",
  natal: "沿用本命盘偏移（退化）",
};

/** 三态的展示：unknown 一律显示成「不判方向」，不许借「入相」的字眼。 */
export function phaseText(aspect: TransitAspect): string {
  return aspect.phase === "unknown" ? "不判方向" : aspect.phase;
}

/**
 * `unknown` 的依据（与 `ruleset.phase_basis` 同一件事，用读者能读的话说一遍）。
 *
 * 措辞上刻意不让「不判方向」与「入相」混在一起：读者扫一列时只会记住最像的那个词，
 * 所以方向只有两种写法——入相、出相；判不出来就写"不判方向"，不给它一个近似值。
 */
export const UNKNOWN_PHASE_NOTE =
  "「不判方向」＝相邻一天重算的容许度变化落在浮点噪声里（≤ 1e-06°），判不出方向；"
  + "这种情况不猜入相或出相。";

export type AspectSort = "orb" | "transit";

/**
 * 相位表排序。
 *
 * 默认按容许度升序（最紧的在前）：容许度是"这条相位有多确实"的唯一量，
 * 把它排在第一位比按行星顺序更接近读者的问题（"哪几条最像在起作用"）。
 * 返回新数组，不改引擎给的顺序（那是"证据原样"的一部分，页面只是视图）。
 */
export function sortAspects(
  aspects: TransitAspect[],
  by: AspectSort,
  descending = false,
): TransitAspect[] {
  const rows = [...aspects];
  const sign = descending ? -1 : 1;
  rows.sort((a, b) => {
    if (by === "orb") {
      return sign * (a.orb - b.orb) || a.transit.localeCompare(b.transit, "zh");
    }
    return (
      a.transit.localeCompare(b.transit, "zh")
      || a.natal.localeCompare(b.natal, "zh")
      || a.orb - b.orb
    );
  });
  return rows;
}

/** 度数显示：两位小数足够（引擎存到 4 位，多印一位只会让人以为精度更高）。 */
export function degText(value: number): string {
  return `${value.toFixed(2)}°`;
}

/** 偏移分钟 → `UTC+08:00` 这种写法。 */
export function offsetText(minutes: number): string {
  const sign = minutes < 0 ? "-" : "+";
  const abs = Math.abs(minutes);
  const hour = String(Math.floor(abs / 60)).padStart(2, "0");
  const minute = String(abs % 60).padStart(2, "0");
  return `UTC${sign}${hour}:${minute}`;
}
