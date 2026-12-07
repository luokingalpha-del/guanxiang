/** 视图模型类型：由后端 api/viewmodel.py 产出，前端只负责画。 */
export interface ZiweiStar {
  name: string;
  mutagen: string; // 禄 / 权 / 科 / 忌 / ""
  /** 亮度：庙/旺/得/利/平/不/陷；辅星多为空串（不是每颗都安亮度） */
  brightness: string;
}

/**
 * 知识库条目（传统读法）。**不是盘面数据**——界面必须与星曜分开画，
 * 否则读者会把"这一系通常这么看"当成"这张盘算出了这个"。
 */
export interface ChartKnowledge {
  id: string;
  claim: string;
  /** 这条读法的失效条件；与 claim 同权重，不许省略 */
  counter: string;
  strength: string;  // 主证 / 旁证
  topic: string;
  level: string;     // 口诀 / 通行说法 / 本工具推演
  book: string;
}

export interface ZiweiCell {
  row: number;
  col: number;
  palace: string;
  stem: string;
  branch: string;
  major: ZiweiStar[];
  minor: ZiweiStar[];
  /** 38 杂曜（年/月/日/时四系），不参与四化 */
  adjective: string[];
  /** 长生十二神，每宫一颗 */
  changsheng: string;
  /** 博士十二神，每宫一颗 */
  boshi: string;
  /** 将前十二神，每宫一颗（只按生年支定，与性别时辰无关） */
  jiangqian: string;
  /** 岁前十二神，每宫一颗（只按生年支定；大耗一体，中州派作岁破） */
  suiqian: string;
  decadal: number[];
  is_body: boolean;
  is_soul: boolean;
  sanfang: boolean;
}

export interface ZiweiLiunian {
  year_ganzhi: string;
  solar: string;
  lunar: string;
  nominal_age: number | null;
  daxian: { range: number[]; label: string };
  soul: { branch: string; natal_palace: string; major: string[] };
  sihua: { kind: string; star: string; palace: string; branch: string }[];
  /** 流曜 11 颗：只随流年干支变，与生年、性别、时辰无关 */
  flow_stars: { name: string; branch: string; palace: string }[];
  warnings: string[];
  note: string;
}

/**
 * 宫干飞化（飞星派图层，`api/viewmodel.py::_flying_view`）。
 *
 * 这是**另一个派别**的读法：三合派看生年四化落在哪一宫，飞星派看某宫宫干把四化飞到哪一宫。
 * 两层共用同一批星曜位置，但不得拼成一套断语，所以界面上单独一块、默认折叠。
 * 这一块只在请求带了 `?flying=1` 时存在——`flying` 为 undefined 就是"本次未启用"。
 */
export interface ZiweiFlyingHua {
  kind: string;        // 禄 / 权 / 科 / 忌
  star: string;
  /** 落宫名（按本命盘十二宫取，不按大限十二宫重排）；空串表示星不在盘上 */
  palace: string;
  branch: string;
  /** 只作几何标记：所化之星落回起化本宫。未区分向心/离心，不判吉凶 */
  self_hua: boolean;
}

export interface ZiweiFlyingRow {
  /** 起化宫（哪一宫的天干在起四化） */
  palace: string;
  branch: string;
  stem: string;
  palace_index: number | null;
  hua: ZiweiFlyingHua[];
}

/**
 * 大限四化层。`target_date` / `nominal_age` 必须显示：
 * 不锁 limit 时引擎取「今日」虚岁所属大限，换一天再看这一块就变了。
 */
export interface ZiweiFlyingDecadal {
  mode: string;                       // current / nominal_age / range
  target_date: string | null;
  nominal_age: number | null;
  range: number[];                    // 空数组＝本盘没排到该限（起运前属童限）
  palace: { palace: string; branch: string; stem: string } | null;
  hua: ZiweiFlyingHua[];
  warnings: string[];
}

export interface ZiweiFlying {
  rows: ZiweiFlyingRow[];
  missing_stars: string[];
  decadal: ZiweiFlyingDecadal;
  /** 界面口径句（视图层写的，不是 ruleset 原文） */
  sect_note: string;
  self_hua_note: string;
  decadal_note: string;
  liunian_note: string;
  /** `ruleset.flying_sihua_*` 原文，整段透出，不加工 */
  ruleset: Record<string, string>;
}

export interface ZiweiView {
  cells: ZiweiCell[];
  center: {
    soul_branch: string;
    body_branch: string;
    five_elements: string;
    soul_palace_ganzhi: string;
    ziwei_branch: string;
    tianfu_branch: string;
    /** 命主 / 身主（按命宫支与生年支定） */
    soul_star: string;
    body_star: string;
    /** 命宫纳音，如「天河水」 */
    soul_palace_nayin: string;
    /** 命宫的三方四正：地支串 + 宫名串（引擎 palace.surrounded 原文） */
    soul_four: { branches: string; names: string };
    sihua: Record<string, string>;
  };
  knowledge: ChartKnowledge[];
  /** 流年块：盘面补了流年才有（`/api/chart` 会给紫微盘补）；没有则为 null */
  liunian: ZiweiLiunian | null;
  /**
   * 宫干飞化（飞星派图层）：只有请求带 `?flying=1` 才出现。
   * **缺席不是空数据，而是"这次没请求这一层"**——界面要明说，不能留空白。
   */
  flying?: ZiweiFlying | null;
  /** 本盘命中的原典判据（`api/viewmodel.py::view_for` 统一挂）；没有就不出现 */
  judgments?: JudgmentRow[];
}

export interface AstroPlanet {
  name: string;
  lon: number;
  sign: string;
  deg: number;
  house: number | null;
  retrograde: boolean;
}

export interface AstroView {
  angles: Record<string, { sign: string; deg: number; lon: number }>;
  cusps: { house: number; lon: number; sign: string }[];
  planets: AstroPlanet[];
  /** 相位：容许度 orb 越小越紧；applying=true 表示入相（还在靠近） */
  aspects: { a: string; b: string; type: string; angle: number; orb: number;
             applying?: boolean; separation?: number | null }[];
}

/**
 * 一张牌的韦特原文块（`engine/tarot/reference.py::card_text`）。
 *
 * 字段由后端算好，前端只排版：`quote` 是**逐字英文原句**，不许截断或改写；
 * 中文只出现在 `our_reading`（对外的名字是「我们的概括」，不是译文）。
 * `provenance` 是三档里的一档（原典直引 / 原典部分支持 / 本工具推演），
 * 非空 `provenance_scope` 说明这一档只覆盖哪一层（抽到逆位时是"正位"）。
 */
export interface TarotCardReference {
  card?: string;
  orientation?: string;
  /** 有原文才 true；false 时 `no_quote_reason` 说明为什么没有（不许拿通行说法顶替） */
  available?: boolean;
  quote?: string;
  page?: string;
  section?: string;
  english_support?: string;
  provenance?: string;
  provenance_why?: string;
  provenance_scope?: string;
  our_reading?: string;
  note?: string;
  no_quote_reason?: string;
  reversed_note?: string;
}

/** 原文的公共说明（引擎 `texts` 块里除了逐张引文的那几项）。 */
export interface TarotTextsMeta {
  source?: string;
  what_is_quoted?: string;
  doctrine?: string;
}

/** 塔罗：`api/viewmodel.py::tarot_view`。阅读页与报告页共用（TarotSpread）。 */
export interface TarotCard {
  position: string;
  name: string;
  reversed: boolean;
  is_major: boolean;
  asks?: string;
  watch?: string;
  /** 这张牌的韦特原文；老盘/报告页视图可能没有这个键（那时整块不渲染） */
  reference?: TarotCardReference;
}

export interface TarotView {
  cards: TarotCard[];
  spread?: string;
  spread_name?: string;
  seed?: number | null;
  time_factor?: string;
  question?: string;
  major_ratio?: number | null;
  major_verdict?: string;
  reversed_verdict?: string;
  element_count?: Record<string, number>;
  absent_suits?: string[];
  absent_note?: string;
  /** 相邻两牌之间的相性提示（引擎算好的，不是模型推的） */
  adjacent?: { code: string; label: string; evidence: string }[][];
  reproduce?: Record<string, unknown>;
  warnings?: string[];
  /** 原文的公共说明（书名、引的是哪一段、逆位口径）；与 `cards[].reference` 配套 */
  texts?: TarotTextsMeta;
}

/** 太阳星座：一个位置、一条属性带（ZodiacPanel）。 */
export interface ZodiacView {
  sign: string;
  range?: string;
  element?: string;
  modality?: string;
  ruler?: string;
  season?: string;
  traits: string[];
  blindspot?: string;
  disclaimer?: string;
  /** 交界日提示：非空说明这天太阳可能已经换座（换座时刻逐年不同，通用表可能偏一天） */
  boundary?: string;
}

export interface BaziPillar {
  label: string;
  ganzhi: string;
  gan: string;
  zhi: string;
  gan_wuxing: string;
  zhi_wuxing: string;
  shishen: string;
  hide: string[];
  nayin: string;
}

/** 四柱之间的一条关系（天干五合/相冲，地支六合/三合/三会/六冲/六害/刑） */
export interface BaziRelation {
  group: "天干" | "地支" | string;
  kind: string;          // he / chong / liuhe / sanhe / sanhui / hai / xing（配色用）
  kind_label: string;    // 五合 / 相冲 / 六合 / 三会…（显示用，由后端给，前端不自建术语表）
  /** 落在哪几柱：`[{pillar, label, char}]` */
  at: { pillar: string; label: string; char: string }[];
  pair: string[];
  group_members: string[];
  hua: string;
  text: string;
}

/** 神煞：命中的逐颗列出，未命中的只给名单（证明"查过没中"） */
export interface BaziShensha {
  hits: {
    name: string;
    basis: string;
    at: { pillar?: string; label?: string; char?: string }[] | unknown;
    positions: unknown[];
    source: string;
    confidence: string;
  }[];
  absent: string[];
  note: string;
}

/**
 * 取用一法（`engine/orchestrator/summary.py::yongshen_methods`）。
 *
 * `favorable` / `basis` / `scope` 是引擎原文（`engine/bazi/strength.py`），
 * 界面**只排版、不概括**：把"取印生身、比劫帮身"缩成"用水木"就是把依据丢了。
 *
 * `available: false` 表示**引擎判过、这一法本盘不出**（不是"没算"）：
 * 调候只论冬暖夏润、通关只覆盖「身弱叠官杀最重取印」一格，条件写在 `scope` 里。
 * 那时候 `favorable` 为空、`basis` 为空串——不补造一个用神。
 */
export interface YongshenMethod {
  method: string;        // 扶抑 / 调候 / 通关
  available: boolean;
  favorable: string[];
  basis: string;
  scope: string;
}

/**
 * 取用三法并列（P5-41）。**不给"最终用神"**：谁主谁从是流派主张，
 * 报告只并列、不裁决（`verdict_note` 就是这句产品口径，前端不许改写）。
 *
 * 界面判断"要不要写分歧段"看的是 `divergence` 有没有字，**不是** `agrees`：
 * 旧盘 `agrees` 为 null（引擎那时还没跑过并列取法），拿它判会凭空多出一段分歧。
 * `verdict_note` 按 `agrees` 分档（多法主用神一致 / 只有一法 / 日主中和 / 有分歧），
 * 每一档都是后端算好的一句话，前端原样显示、不拼接不改写。
 */
export interface YongshenMethods {
  rows: YongshenMethod[];
  /** true/false = 引擎判过各法**主用神**（`favorable[0]`）是否重合；null = 旧盘，无从判断 */
  agrees: boolean | null;
  /** 分歧说明（引擎原文），一致时为空串 */
  divergence: string;
  /** 月令所属季节：春/夏/秋/冬（调候只论冬暖夏润，读者需要知道月令属哪季） */
  season: string;
  /** 引擎口径：三种取法各自到哪一层、哪些格未判 */
  note: string;
  /** 产品口径：不替你裁定 / 本次一致。无分歧与旧盘时为相应的那一句 */
  verdict_note: string;
}

/**
 * 一条原典判据（`engine/reading/judgment_cards.py::resolve` 的展示形状）。
 *
 * `quote` 是**原典原文，一字不改**；`source` 是「书名·卷次」；
 * `verdict` 同向性（支持/弱支持/反向/无对应），`grade` 档位（原典部分支持/反证入仓…）。
 * 解读页的「原典依据（N）」与报告页的「原典判据」用的是同一个形状、同一份数据。
 */
export interface JudgmentRow {
  id: string;
  claim?: string;
  /**
   * **原书逐字原文**。不许截断、不许改写、不许拿我们的读法顶替它。
   * 它与 `reading` 是两件事，界面必须分开画：引文块里放 `quote`，
   * `reading` 只作一行小字标注"这是我们的读法"。两者不许混在一处。
   */
  quote: string;
  /**
   * 我们的读法／主表述（对这条原文的概括）。
   * **不是原文**，也不许被当成原文：它只作 `quote` 旁边的一行辅助说明。
   * 缺省或与 `quote` 相同时不显示（那时再摆一遍等于重复）。
   */
  reading?: string;
  /**
   * 这条引文是中文底本还是外文底本（`zh` / `en`）。
   *
   * 为什么要标出来：§10 第 1 错就是"英文原文进中文正文"。星盘底本是英文，
   * 版面按中文读法展示、原文留在数据里供核对——前端不靠"看起来有没有汉字"猜。
   */
  lang?: string;
  source: string;
  verdict: string;
  grade?: string;
}

export interface BaziView {
  pillars: BaziPillar[];
  missing_hour: boolean;
  strength: string;
  pattern: string;
  /**
   * 定格存疑项（P5-73）：月令被合/冲、或出现从/化/专旺特征时的"可能"级提示。
   *
   * 后端只在**非空**时下发这个键（空列表会让界面画出一个空的"存疑"块，
   * 看起来像没判完）。措辞是引擎原文——界面不许把它概括成结论。
   */
  pattern_caveats?: string[];
  yongshen: Record<string, unknown>;
  dayun: { ganzhi: string; start_age: number | null; range: number[] }[];
  dayun_direction: string;
  relations: BaziRelation[];
  shensha: BaziShensha;
  knowledge: ChartKnowledge[];
  /** 取用三法并列（扶抑/调候/通关）。盘里没有取用数据的老会话没有这个键 */
  yongshen_methods?: YongshenMethods;
  /** 本盘命中的原典判据；没有就不出现（不画空抽屉） */
  judgments?: JudgmentRow[];
}

/**
 * 出生地解析结果（后端 api/routes/chart.py:_place_note）。
 * 三种状态都必须显示：解析成功 / 按上级估算 / 查不到。
 * 静默的坐标错误是这类 bug 最伤人的地方——盘算得出来，只是算的是另一个地方。
 */
export interface PlaceNote {
  resolved: boolean;
  typed: string;
  label?: string;
  latitude?: number;
  longitude?: number;
  source?: string;
  approximate?: boolean;
  ambiguous?: number;
  alternatives?: string[];
  reason?: string;
  consequence?: string;
}

export interface ChartOut {
  kind: string;
  summary: string;
  chart: Record<string, unknown>;
  view: ZiweiView | AstroView | BaziView | null;
  place?: PlaceNote | null;
  /** 引擎产出的注意事项：晚子时口径、闰月归属、真太阳时精度… 不显示等于没算 */
  warnings?: string[];
}
