/**
 * 合盘（P5）：两个人 → 交叉计算结果。
 *
 * 与其它三个入口的本质区别，也是这一页必须写在最前面的东西：
 * **它不调模型**。`POST /api/synastry` 是纯计算，同输入同输出，
 * 没有会话、没有四段报告、没有可回看的 URL——所以它也不进历史记录。
 *
 * `score` 恒为 null：产品不打"匹配度"。理由见 docs/35 §1（无外部真值、
 * 不可复现、只能自证）。界面上必须把这句话摆出来，否则用户会去找那个不存在的分数。
 */
import { API_BASE } from "@/lib/api";

export type Slots = {
  birth_date: string;
  hour: number | null;
  minute: number;
  time_precision: "L0" | "L3";
  gender: "male" | "female";
  birthplace: string | null;
  calendar_type: "solar";
};

export interface BranchRelation {
  type: string;
  pair: string;
  hua?: string;
  name?: string;
  group?: string;
  text: string;
}

export interface SynastryResult {
  chart_source: string;
  // 键名与后端 ruleset 同名（P2 全仓统一为 `engine_version`）：TS 这边写 `version`
  // 就等于在类型层面重命名一次，运行时取到的永远是 undefined。
  ruleset: { engine: string; engine_version: string; scope: string;
             not_computed: string[]; reproduce: string; upstream: string };
  parties: Record<"a" | "b", { label: string; gender: string | null;
                              time_precision: string | null;
                              birth: Record<string, number>; place: string | null }>;
  score: null;
  score_absent_reason: string;
  unavailable: { system: string; reason: string }[];
  systems_computed: string[];
  bazi?: {
    day_master: {
      a: { day_gan: string; day_zhi: string; day_wuxing: string;
           verdict: string | null; score: number | null };
      b: { day_gan: string; day_zhi: string; day_wuxing: string;
           verdict: string | null; score: number | null };
      relation: { code: string; label: string; text: string } | null;
    };
    day_branch: { a: string; b: string; relations: BranchRelation[] };
    year_branch: { a: string; b: string; relations: BranchRelation[] };
    yongshen: {
      a: { favorable: string[]; unfavorable: string[]; method?: string };
      b: { favorable: string[]; unfavorable: string[]; method?: string };
      shared_favorable: string[];
      a_needs_what_b_avoids: string[];
      b_needs_what_a_avoids: string[];
    };
    wuxing: { a: Record<string, number>; b: Record<string, number>;
              delta: Record<string, number>; basis: string };
    dayun: { a: { direction: string; start_age: number } | null;
             b: { direction: string; start_age: number } | null };
  };
  astro?: {
    sun: { a: { sign: string; element: string }; b: { sign: string; element: string };
           element_relation: { code: string; text: string; basis: string; disputed: boolean } };
    moon: { a: { sign: string; element: string }; b: { sign: string; element: string };
            element_relation: { code: string; text: string; basis: string; disputed: boolean } };
    cross_aspects: {
      a_planet: string; b_planet: string; type: string; orb: number;
      separation: number; a_sign: string; b_sign: string; family: "hard" | "soft" | "other";
    }[];
    cross_aspects_total: number;
    aspect_counts: Record<string, number>;
    aspect_basis: string;
    element_delta: Record<string, number>;
    modality_delta: Record<string, number>;
    applying_note: string;
  };
  ziwei?: {
    soul: Record<"a" | "b", { branch: string; stem: string; major_stars: string[] }>;
    spouse: Record<"a" | "b", { branch: string; stem: string; major_stars: string[] }>;
    spouse_vs_soul: {
      pair: string; a_branch: string; b_branch: string;
      branch_relations: BranchRelation[];
      shared_major_stars: string[]; a_major_stars: string[]; b_major_stars: string[];
    }[];
    mutagens: { star: string; mutagen: string; in_palace: string;
                side: string; text: string }[];
    basis: string;
  };
  differences: { dimension: string; a: unknown; b: unknown; note: string }[];
  absent: string[];
  warnings: string[];
}

export async function postSynastry(
  a: Slots, b: Slots, labels: [string, string],
): Promise<SynastryResult> {
  const resp = await fetch(`${API_BASE}/api/synastry`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ a, b, labels }),
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.message ?? body.detail ?? `合盘没有完成（${resp.status}）`);
  }
  const data = await resp.json();
  return data.result as SynastryResult;
}

// ── 星座合盘（两级模块里的第二级）────────────────────────────────
//
// 与生辰合盘**不是同一个东西**：那边有十颗星、十二宫、跨盘相位；
// 这里只有两个太阳星座，能说的只有星座距离、元素、形态、阴阳。
// 类型分开写就是为了让"少算了什么"在代码里也看得见（absent 字段）。

export type ZodiacParty = {
  label: string;
  sign: string;
  element: string;
  modality: string;
  polarity: string;
  ruler: string;
  season: string;
};

export type ZodiacDifference = {
  item: string;
  a_value: string;
  b_value: string;
  relation: string;
  note: string;
};

export type ZodiacResult = {
  chart_source: string;
  ruleset: {
    engine: string;
    engine_version: string;
    upstream: string;
    scope: string;
    not_computed: string[];
    reproduce: string;
  };
  score: null;
  score_absent_reason: string;
  parties: [ZodiacParty, ZodiacParty];
  distance: { steps: number; angle: number; separation: number; aspect: string; family: string };
  element: { a: string; b: string; relation: string; note: string; basis: string };
  modality: { a: string; b: string; relation: string; note: string };
  polarity: { a: string; b: string; relation: string; note: string };
  differences: ZodiacDifference[];
  absent: string[];
  warnings: string[];
};

export async function postZodiacSynastry(
  a: string, b: string, labels: [string, string],
): Promise<ZodiacResult> {
  const resp = await fetch(`${API_BASE}/api/synastry/zodiac`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ a, b, labels }),
  });
  if (!resp.ok) throw new Error(await errorText(resp));
  const data = (await resp.json()) as { result: ZodiacResult };
  return data.result;
}


async function errorText(resp: Response): Promise<string> {
  try {
    const payload = await resp.json();
    return payload.message ?? payload.detail ?? `请求未完成（HTTP ${resp.status}）`;
  } catch {
    return `请求未完成（HTTP ${resp.status}）`;
  }
}
