/** 选择式解读的客户端类型与流式调用。 */
import { API_BASE } from "@/lib/api";
// 只借类型：塔罗牌的原文块与它在报告页用的是同一个形状（`web/lib/charttypes.ts`）
import type { JudgmentRow, TarotCardReference, TarotTextsMeta } from "@/lib/charttypes";

export type ReadingMode = "chart" | "zodiac" | "tarot" | "gua";
/**
 * 方向（focus）：六个，与后端 `engine/reading/feedback.py::FOCUS_ORDER` 同序。
 *
 * `academic`（学业：升学/考试/求学/专业选择）与 `study`（成长：学习成长，偏
 * 个人成长）是**两个不同的方向**，别合并、别改名。学业排在成长之前：前者是
 * 具体处境，后者是更泛的那一格。
 */
export type Focus = "overall" | "career" | "love" | "money" | "academic" | "study";

/** 入口页「看哪个方向」与结果页「换个方向再看」共用这一份顺序。 */
export const FOCUS_OPTIONS: { value: Focus; label: string }[] = [
  { value: "overall", label: "整体" },
  { value: "career", label: "事业" },
  { value: "love", label: "感情" },
  { value: "money", label: "财运" },
  { value: "academic", label: "学业" },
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

/**
 * 关注点的中文名。结果页的方向切换与历史记录共用一份，避免两处措辞不一致。
 *
 * 键顺序就是渲染顺序：「换个方向再看」直接遍历 `Object.keys(FOCUS_LABEL)`
 * （web/components/ReadingView.tsx 的 switchFocus 区），必须与 FOCUS_OPTIONS 同序。
 */
export const FOCUS_LABEL: Record<Focus, string> = {
  overall: "整体", career: "事业", love: "感情", money: "财运",
  academic: "学业", study: "成长",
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
  } else if (input.mode === "gua") {
    // 一卦一事：副标题只写"这一卦问的是什么 + 怎么起的"，不再缀关注点。
    // 缀上「整体」会让读者以为这是一卦通用运势，正好撞上规范里那条禁项。
    const question = (input.question ?? "").trim();
    if (question) parts.push(question.length > 26 ? `${question.slice(0, 26)}…` : question);
    if (input.gua?.method) parts.push(input.gua.method);
    return parts.join(" · ");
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
  /**
   * 这次要看哪几套盘（P5-101）。不给 = 按入口默认（chart 三盘、zodiac 只太阳星座）。
   * 生辰测算 → `["bazi","ziwei"]`；星座补生辰升级 → `["astro"]`。
   */
  systems?: ("bazi" | "ziwei" | "astro")[];
  /** 起卦参数：原样转给 `/api/reading`（`mode:"gua"`），前端不补默认值 */
  gua?: GuaRequest;
}

export interface ReadingChart {
  kind: string;
  summary: string;
  anchors?: string[];
  /** 塔罗：牌面；星座：属性；八字/紫微：命中的知识库条目（供 `[KB.id]` 锚点显示读法）。
   *  只在需要画图/解释锚点时出现，完整盘面走 /api/chart */
  payload?: {
    cards?: { position?: string; name: string; reversed: boolean;
              is_major?: boolean; asks?: string;
              /** 这张牌的韦特原文（引文逐字 + 出处 + 同向性档位） */
              reference?: TarotCardReference }[];
    spread?: string;
    spread_name?: string;
    seed?: number;
    time_factor?: string;
    /** 原文的公共说明：书名与"引的是哪一段"（引擎 `texts` 块） */
    texts?: TarotTextsMeta;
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
 * **只有 `title` / `observe` 是骨架，其余都可以整段没有**：后端按内容取舍，
 * 一张卡可以不写金句、不写张力、不写尝试、不写反思，场景也可以只给一条。
 * 六张卡形状完全一致正是"读起来像套话"的结构性原因，所以这里不能假定字段齐。
 *
 * 数组字段因此声明成可缺——缺了在线上就是 `undefined`，不是 `[]`。
 * 组件里直接 `card.scenes.length` 会当场抛错，把整块解读变成空白页；
 * 组件必须自己兜成"缺就整段不渲染"，也不许拿「暂无」之类的填充词顶上：
 * 宁可不显示，也不编一条出来填版面。
 *
 * `anchors` 是这张卡的溯源：`[体系.字段=值]`。界面上要翻成人话再显示，
 * 否则读者看到的是"一坨方括号"，等于没有溯源。
 */
export interface ReadingCard {
  index: number;
  title: string;
  /** 金句：≤16 字，这张卡的骨头。缺了后端会在自检里记一条 advisory。 */
  takeaway?: string;
  observe: string;
  /** 术语型主命题：本卡唯一绑定的 judgment id（旧卡没有）。 */
  main_claim?: string;
  /** 主命题无原典支持：正文保留，但整卡降级为「盘面推读」。 */
  unsupported?: boolean;
  publication_status?: "source" | "inference" | "unpublished" | "legacy";
  /** 原典支持时的已审定限定短句；inference/legacy 不展示。 */
  source_claim?: string;
  /**
   * 盘面：一句推理（术语 + 一句白话 + 所以），≤40 字。
   *
   * 为什么单独一行：正文刻意说人话，读者容易读成"心理测评"。这一行交代结论从盘面哪来，
   * 又不把正文变回术语堆。缺了不渲染——不摆占位。
   */
  basis_line?: string;
  /**
   * 这张卡用哪套盘（八字/紫微/星盘/塔罗/卦）。生辰测算 = 八字 + 紫微，
   * 前端按它分两栏；缺了就照旧一列排（旧会话没有这个字段）。
   */
  script?: string;
  /** 生活场景。契约保证至少一条；条数跟着内容走，不按模板凑满。 */
  scenes?: string[];
  /** 张力：先给能力再给代价。可以只有一句，也可以整段不写。 */
  tension?: string;
  /** 尝试：一个能落地的小动作。 */
  attempt?: string;
  /** 反思问题。可以整段没有，也可以只有一条。 */
  reflect?: string[];
  /** 传统：适用条件与还需回盘核对的要素。旧卡没有；有它时走术语型版式。 */
  tradition?: string;
  /** 依据锚点 `[体系.字段=值]`（契约保证有）。 */
  anchors?: string[];
  quality?: { kind: string; reason: string }[];
  /** 风格类 finding（篇幅/句式/措辞）：只进统计，不上「待核」标记。 */
  style?: { kind: string; reason: string }[];
  /**
   * 原典判据（后端解析后的原文 + 出处）。空数组 = 本会话没有判据，界面不显示入口。
   *
   * 用 `JudgmentRow` 而不再内联一份：P5-70 之前这里有第二份声明，加 `reading` 时
   * 两处不同步，`tsc` 在 `ThemeCards` 上炸过一次。形状只有 `charttypes.ts` 一处真源。
   */
  judgments?: JudgmentRow[];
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

/* ------------------------------------------------------------------ 起卦（梅花易数） */

/**
 * 三条起卦方式。名字就是后端 `engine/gua/record.py::METHODS` 的取值，
 * 前端不另起一套叫法——它要原样发回去，多一个空格就是 422。
 */
export type GuaMethod = "时间卦" | "数字卦" | "摇卦";

/** 起卦参数：与 `POST /api/gua`、`POST /api/reading` 的 `gua` 字段同一个形状。 */
export interface GuaRequest {
  method: GuaMethod;
  /** 起卦时间 `YYYY-MM-DD HH:MM`（时间卦必填，另两种也要：农历日与时支由它定） */
  when?: string;
  place?: string;
  /** 数字卦：2 或 3 个整数 */
  numbers?: number[];
  /** 摇卦：6 次结果（6/7/8/9），自下而上 */
  throws?: number[];
  true_solar_time?: boolean;
}

/** 六爻中的一爻。`label` 是爻题（初六/六五/上九），由引擎给，前端不拼。 */
export interface GuaLine {
  position?: number;
  label?: string;
  yang?: boolean;
}

/** 八经卦（上下卦各一个）：五行与先天数都在这里，前端不查表。 */
export interface GuaTrigram {
  name?: string;
  element?: string;
  image?: string;
  number?: number;
  bits?: string;
}

export interface GuaHexagram {
  number?: number;
  name?: string;
  /** 通行叫法：上象 + 下象 + 卦名，如「地地坤」「水火既济」 */
  full?: string;
  upper?: GuaTrigram;
  lower?: GuaTrigram;
  /** 六爻串，自下而上（"101010"）。画图不用它——逐爻在 `cast.lines` 里 */
  lines?: string;
}

export interface GuaRelation {
  /** 比和 / 用生体 / 体生用 / 体克用 / 用克体 */
  kind?: string;
  /** 顺势 / 需谨慎 / 适合沟通 / 宜先观察 */
  leaning?: string;
  gloss?: string;
}

export interface GuaBodyUse {
  body?: GuaTrigram;
  use?: GuaTrigram;
  relation?: GuaRelation;
  /** 动爻不专（上下皆动 / 六爻皆静）时为 true，`reason` 必须一起显示 */
  uncertain?: boolean;
  reason?: string;
}

/** 卦的结构：本卦六爻 + 互卦 + 变卦 + 体用。全部是引擎算好的，界面只画。 */
export interface GuaCast {
  primary_text?: string;
  primary?: GuaHexagram;
  moving?: number[];
  moving_labels?: string[];
  mutual?: GuaHexagram | null;
  changed?: GuaHexagram | null;
  lines?: GuaLine[];
  body_use?: GuaBodyUse;
}

export interface GuaWhen {
  civil?: string;
  /** IANA 区名；地点没解析出来时为 null */
  tz?: string | null;
  tz_offset_minutes?: number;
  dst?: boolean;
}

export interface GuaPlace {
  resolved?: boolean;
  /** 用户写的原文；`resolved=false` 时只有它（没有坐标） */
  typed?: string;
  label?: string;
  latitude?: number;
  longitude?: number;
  source?: string;
  tz?: string | null;
  approximate?: boolean;
  reason?: string;
  /** 没解析到受什么影响——必须显示，否则用户以为校正过了 */
  consequence?: string;
}

export interface GuaTrueSolar {
  applied?: boolean;
  /** `applied=false` 时的原因（例如「起卦地未解析到经纬度」） */
  reason?: string;
  civil?: string;
  corrected?: string;
  total_correction_minutes?: number;
  longitude_correction_minutes?: number;
  equation_of_time_minutes?: number;
  accuracy_note?: string;
}

export interface GuaSolarTerm {
  name?: string;
  /** 与交节时刻相差多少分钟（正负由引擎给，界面不取绝对值） */
  minutes?: number;
}

export interface GuaLunar {
  date_label?: string;
  hour_branch?: string;
  /** 时支取自什么：真太阳时 / 钟表时间 */
  hour_from?: string;
  month?: number;
  day?: number;
  month_name?: string;
  day_name?: string;
  year_ganzhi?: string;
  year_branch_seq?: number;
  hour_branch_seq?: number;
  leap_month?: boolean;
  solar_term?: GuaSolarTerm | null;
}

/**
 * 《周易》原文（卦辞/爻辞）。`available=false` 时说明表里没有这一卦。
 * 单一来源、未做第二版本对校：`status==="disputed"` 就必须把差异摆出来。
 */
export interface GuaTexts {
  available?: boolean;
  guaci?: string;
  yaoci?: { position?: number; text?: string }[];
  source?: string;
  fetched?: string;
  status?: string;
  disputed?: string[];
  note?: string;
}

/**
 * 起卦声明卡（`subject` 事件，`system:"gua"`）。
 *
 * 它是 `SubjectCard` 的**兄弟**而不是它的扩展：字段完全不同，
 * 混在一张卡上「起卦时间」会和「出生时间」互相冒充。
 *
 * `label`（体系名）与 `method`（起卦方式）都由后端从卦记录的 `declaration` 取，
 * 前端**没有第二个来源**可读：界面上照抄的那句话与解读提示词里模型看到的是同一字段。
 * `system` 在这张卡上是判别位（恒为 `"gua"`），不是体系名，别把它当体系名显示。
 */
export interface GuaSubject {
  system?: "gua";
  /** 体系名（后端取自 `record.declaration.system`） */
  label?: string;
  /** 起卦方式：时间卦 / 数字卦 / 摇卦（后端取自 `record.declaration.method`） */
  method?: string;
  method_source?: string;
  reading?: string;
  note?: string;
  when?: GuaWhen;
  place?: GuaPlace;
  true_solar?: GuaTrueSolar;
  lunar?: GuaLunar;
  raw?: Record<string, unknown>;
  cast?: GuaCast;
  texts?: GuaTexts;
  /** 这一项不确定：有就必须显示（这是「本盘到底按什么算的」唯一的出口） */
  uncertain?: string[];
  /** 卦原文版本问题（断句/异文/来源单一）：与 uncertain 分开，不表示这张卦不可信。 */
  textual?: string[];
  warnings?: string[];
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
