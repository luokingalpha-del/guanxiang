"use client";

import { useEffect, useState } from "react";
import { BirthEntry, GuaEntry, SignEntry, TarotEntry } from "@/components/Entries";
import SynastryEntry from "@/components/SynastryEntry";
import SynastryView from "@/components/SynastryView";
import ZodiacSynastryEntry from "@/components/ZodiacSynastryEntry";
import ZodiacSynastryView from "@/components/ZodiacSynastryView";
import ReadingView from "@/components/ReadingView";
import Rose from "@/components/Rose";
import { BaguaRing, TarotFan, ZodiacWheel } from "@/components/Watermarks";
import { useInView, usePointerParallax, useScrollParallax } from "@/components/motion";
import { clearHistory, loadHistory, whenLabel, type HistoryItem } from "@/lib/history";
import type { ReadingInput, ReadingMode } from "@/lib/reading";
import type { SynastryResult, ZodiacResult } from "@/lib/synastry";

type Stage =
  | { name: "home" }
  /** 第二层：先选「看这个人 / 问这件事」，再在意图里选方式 */
  | { name: "chooser"; intent: IntentKey }
  /** `initial` 用于"改出生地"：把上次填的东西带回来，不让用户重输一遍 */
  | { name: "entry"; mode: ReadingMode; initial?: ReadingInput }
  | { name: "reading"; input: ReadingInput }
  /**
   * 合盘不再是首页入口，而是三个模块**各自的**下级功能（pair = 双盘模式）。
   * 结果也分两种：生辰合盘有十颗星与宫位，星座合盘只有两个太阳星座，
   * 数据精度差一个量级，所以做成两个互不兼容的结果类型，避免模板里到处判空。
   */
  | { name: "synastry-result"; pair: "chart"; result: SynastryResult }
  | { name: "synastry-result"; pair: "zodiac"; result: ZodiacResult };

/**
 * 入口分两层，这一层是**意图**，不是体系。
 *
 * 为什么改：原先首页并排四张卡（起盘/星座/塔罗/起卦），第三张和第四张其实在问同一件事
 * ——"我这件事会怎样"。用户要懂"塔罗"和"梅花"这两个词，才选得动。而本产品的定位是
 * "选择 + 推荐"，不是"你先挑一个流派"。所以第一层只问一件事：你想看**这个人**，
 * 还是想谈**这件事**？
 *
 * 体系降为第二层（方式）。这不只是排版问题：卦是"一事一占"，把它放在"问这件事"里，
 * 它和塔罗是并列的两种手段；放在"看这个人"里，它就会开始冒充命盘，
 * 而这正是体系混用的起点。
 */
type IntentKey = "person" | "question";

/**
 * 文案分两层，各司其职：
 * - `line`：意象句，四四对仗，和首屏「天垂象，地成文」同一口气，负责立气象；
 * - `desc`：小字说明，负责说清"点进去会得到什么"。
 * 只留意象会让人不知道差别，只留说明就退回成功能列表——两层都写才两全。
 */
const METHODS: Record<ReadingMode, {
  cn: string; title: string; line: string; desc: string; pair?: string;
}> = {
  chart: {
    cn: "一",
    title: "生辰起盘",
    line: "同此一辰，三盘并起。",
    desc: "八字纪气、紫微定位、黄道量度——同一副盘，三个切面互参。",
    pair: "两个人的生辰交叉：日主与地支、跨盘相位、夫妻宫与命宫互看",
  },
  zodiac: {
    cn: "二",
    title: "星座观象",
    line: "时辰未定，先观太阳。",
    desc: "只取日座之象，不谈宫位与相位；先给方向，再决定要不要深排。",
    pair: "两个太阳星座的相对位置：星座距离、元素、形态、阴阳",
  },
  tarot: {
    cn: "一",
    title: "塔罗开牌",
    line: "一问既立，三牌列象。",
    desc: "带一个问题入阵，过去、现在、未来各一张；正逆位与牌义逐张对照，不自由发挥。",
  },
  gua: {
    cn: "二",
    title: "起卦",
    line: "一问既动，六爻成象。",
    desc: "时间起卦、报数起卦、或六次摇卦；按梅花体用读这一件事的走向，一事一卦，不答别的。",
  },
};

const INTENTS: {
  key: IntentKey; cn: string; title: string; line: string; desc: string;
  methods: ReadingMode[]; pair?: string;
}[] = [
  {
    key: "person",
    cn: "一",
    title: "看这个人",
    line: "先立其形，再论其时。",
    desc: "生辰起盘：八字、紫微、黄道三盘互参；或只取太阳星座，不谈宫位相位。"
      + "看的是「你是谁、你怎么运转」——不回答某一件正在发生的事。",
    methods: ["chart", "zodiac"],
    pair: "两个人的生辰交叉：日主与地支、跨盘相位、夫妻宫与命宫互看",
  },
  {
    key: "question",
    cn: "二",
    title: "问这件事",
    line: "一问既立，借象观机。",
    desc: "塔罗开牌或梅花起卦：一次只回答一件正在发生的事。"
      + "它不给「我这一生」，也不替你拍板——只给这一件事的走向与两种代价。",
    methods: ["tarot", "gua"],
  },
];

export default function Page() {
  const [stage, setStage] = useState<Stage>({ name: "home" });
  const [history, setHistory] = useState<HistoryItem[]>([]);
  /** 模块内的「单人 / 合盘」档位。回首页或换模块时归位，避免带着上一档的预期填表。 */
  const [pair, setPair] = useState(false);
  /**
   * 从「星座 → 补生辰算本命盘」进来：这一路填完是**星盘**，不是八字+紫微。
   * 用独立开关而不是塞进 stage：stage 的类型是联合体，多一个字段要在四五处跟着改。
   */
  const [astroUpgrade, setAstroUpgrade] = useState(false);

  // 回到首页时重读一遍：刚做完的那次解读要立刻出现在列表里
  useEffect(() => {
    if (stage.name === "home") {
      setHistory(loadHistory());
      setPair(false);
      // 回首页就把"星盘升级"的意图清掉，免得下次生辰测算莫名其妙只出星盘
      setAstroUpgrade(false);
    }
    if (stage.name === "entry" && !stage.initial) setPair(false);
  }, [stage]);

  const start = (input: ReadingInput) => setStage({ name: "reading", input });
  const home = () => setStage({ name: "home" });
  /** 带着已填的输入回到入口页：出生地写错了才不用从头再填一遍 */
  const edit = (input: ReadingInput) =>
    setStage({ name: "entry", mode: input.mode, initial: input });
  const entry = stage.name === "entry" ? METHODS[stage.mode] : undefined;
  /** 入口页要从哪张意图卡进来（只用于面包屑那一行） */
  const intentOf = (mode: ReadingMode): IntentKey =>
    INTENTS.find((item) => item.methods.includes(mode))?.key ?? "person";

  const compassRef = usePointerParallax<HTMLDivElement>(14);
  const compassScrollRef = useScrollParallax<HTMLDivElement>(46);
  const fanRef = usePointerParallax<HTMLDivElement>(22);
  const bandRef = useScrollParallax<HTMLImageElement>(18);
  const grid = useInView<HTMLDivElement>();

  return (
    <div className="min-h-screen">
      <div aria-hidden className="h-[3px] w-full bg-[#8f241c]" />

      <header className="mx-auto w-full max-w-[1240px] px-6 py-5 sm:px-10">
        <button onClick={home} className="seal-solid" aria-label="回到首页">观象</button>
      </header>

      {stage.name === "home" && (
        <>
          {/* ── 首屏 ───────────────────────────────────────────────
              版式：标题压左下（编辑式海报的落款位），右侧留白给罗盘出血。
              动效：逐行遮罩升起 → 朱线拉伸 → 引文淡入，全部只在进场时跑一次。 */}
          <section className="relative overflow-hidden border-y">
            <div aria-hidden
                 className="pointer-events-none absolute -right-[270px] top-1/2 hidden -translate-y-1/2 lg:block">
              <div ref={compassScrollRef}>
                <div ref={compassRef}>
                  <div className="compass-in">
                    <div className="spin-slower">
                      <Rose size={880} />
                    </div>
                  </div>
                </div>
              </div>
            </div>


            <div className="relative mx-auto flex w-full max-w-[1240px] flex-col justify-end px-6 pb-14 pt-16 sm:px-10 sm:pb-20 lg:min-h-[52vh] lg:pb-14">
              <div className="max-w-[44rem]">
                <h1 className="display text-[clamp(2.9rem,7.2vw,6rem)]">
                  <span className="line"><span>盘算清楚</span></span>
                  <span className="line"><span>再谈选择</span></span>
                </h1>
                <span aria-hidden className="rule-draw mt-8 block h-[3px] w-[92px] bg-[#8f241c]" />
                {/* 这里不放功能说明。首屏要立的是气象，不是"怎么用"——
                    怎么用下面三个入口各自写清了。这句取《易·系辞》"天垂象"的骨架，
                    但把"见吉凶"换成"择其行"：本系统不判宿命，只给可核对的依据与可选的动作。 */}
                <p className="fade-up mt-9 max-w-[42rem] font-serif text-[clamp(1.05rem,1.5vw,1.32rem)] leading-[2.1] tracking-[0.26em] text-ink/70">
                  天垂象，地成文；观其象，择其行。
                </p>
              </div>
            </div>
          </section>

          {/* ── 书影：宋刻本《周易》界栏（公有领域）。两端做渐隐，避免像一块贴图 ── */}
          <div aria-hidden className="relative h-[72px] w-full overflow-hidden border-b">
            <img ref={bandRef}
                 src="/refs/song-page.jpg" alt=""
                 className="h-[136%] w-full object-cover object-[50%_42%] opacity-[0.2] will-change-transform"
                 style={{
                   filter: "sepia(0.35) contrast(1.05)",
                   maskImage: "linear-gradient(90deg, transparent 0%, #000 9%, #000 91%, transparent 100%)",
                   WebkitMaskImage: "linear-gradient(90deg, transparent 0%, #000 9%, #000 91%, transparent 100%)",
                 }} />
            <span className="absolute inset-0 bg-paper/40" />
          </div>

          {/* ── 两条入口：进入视口后逐个落下，hover 时界栏线自左填朱 ──
              只有两条，因为第一层问的是"你想看谁"，不是"你信哪一派"。 */}
          <section className="relative overflow-hidden">
            <div aria-hidden
                 className="float-slow pointer-events-none absolute -right-24 top-1/2 hidden -translate-y-1/2 opacity-[0.10] lg:block">
              <div ref={fanRef}>
                <div className="fan-in">
                  <TarotFan size={460} />
                </div>
              </div>
            </div>
            <div className="relative mx-auto w-full max-w-[1240px] px-6 pb-28 pt-10 sm:px-10 sm:pt-12">
            <div ref={grid.ref}
                 className={`entry-grid grid gap-y-14 sm:grid-cols-2 ${grid.inView ? "in" : ""}`}>
              {INTENTS.map((item) => (
                <button
                  key={item.key}
                  onClick={() => setStage({ name: "chooser", intent: item.key })}
                  className="entry-col group relative pt-7 text-left lg:px-10 lg:first:pl-0 lg:last:pr-0"
                >
                  <span aria-hidden className="entry-fill" />
                  <span className="entry-num" aria-hidden>{item.cn}</span>
                  <span className="entry-title">{item.title}</span>
                  <span className="entry-line">{item.line}</span>
                  <span className="entry-desc">{item.desc}</span>
                  {/* 第二层的两个方式在这里先露一遍名字：进第二层时不必再从零理解 */}
                  <span className="mt-4 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-[11.5px] tracking-[0.16em] text-ink/45">
                    {item.methods.map((mode) => (
                      <span key={mode} className="border-b border-ink/15 pb-[2px]">
                        {METHODS[mode].title}
                      </span>
                    ))}
                  </span>
                  {item.pair && (
                    <span className="entry-pair">
                      <span aria-hidden className="entry-pair-dot" />
                      含合盘
                    </span>
                  )}
                  <span className="entry-go">
                    进入
                    <span aria-hidden className="entry-arrow">→</span>
                  </span>
                </button>
              ))}
            </div>
            {/* 能力地图入口：把"我们会什么、不会什么"放在选之前，
                而不是等读者读到不满再解释（docs/56 §2）。
                知识库清单是同一件事的另一半：能力地图说"会不会"，
                清单说"引的是哪本书、核到哪一步"——想挑错的人从这里进。 */}
            <p className="mt-12 text-center text-[11.5px] tracking-[0.12em] text-ink/35">
              排盘口径、证据与不做的部分 ——{" "}
              <a href="/capability" className="border-b border-ink/20 pb-px hover:text-[#8f241c]">
                能力地图
              </a>
              {" · "}
              <a href="/knowledge" className="border-b border-ink/20 pb-px hover:text-[#8f241c]">
                知识库清单
              </a>
              {" · "}
              {/* 行运入口：这一层只答位置、不预测事件，所以放在"口径与证据"这一行末尾，
                  而不是混进上面的两条主入口（看盘 / 问事）。 */}
              <a href="/transits" className="border-b border-ink/20 pb-px hover:text-[#8f241c]">
                行运位置层
              </a>
            </p>
            </div>
          </section>

          {/* ── 最近的记录：只在本机浏览器里，用来翻回上次那张盘 ── */}
          {history.length > 0 && (
            <section className="relative border-t rule">
              <div className="mx-auto w-full max-w-[1240px] px-6 py-14 sm:px-10">
                <div className="mb-6 flex flex-wrap items-baseline justify-between gap-3">
                  <p className="label">最近的记录</p>
                  <button onClick={() => { clearHistory(); setHistory([]); }}
                          className="text-[11px] tracking-[0.18em] text-ink/30 hover:text-[#8f241c]">
                    清空
                  </button>
                </div>
                <ul className="border-t rule">
                  {history.map((item) => (
                    <li key={item.sessionId}
                        className="grid grid-cols-[auto_1fr_auto] items-baseline gap-x-6 border-b rule py-4">
                      <span className="num text-[11px] text-ink/35">{whenLabel(item.at)}</span>
                      <span className="text-[13.5px] leading-relaxed text-ink/80">
                        {item.label}
                      </span>
                      <span className="flex shrink-0 items-baseline gap-x-5 text-[11px] tracking-[0.16em]">
                        <a href={`/session/${item.sessionId}/report`} target="_blank" rel="noreferrer"
                           className="text-[#8f241c]/80 hover:text-[#8f241c]">
                          看报告
                        </a>
                        <button onClick={() => start(item.input)}
                                className="text-ink/35 hover:text-[#8f241c]">
                          再看一次
                        </button>
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="mt-4 text-[11px] leading-relaxed text-ink/30">
                  记录只存在这台设备的浏览器里，换设备或清缓存就没了；生辰不会因此上传到别处。
                </p>
              </div>
            </section>
          )}
        </>
      )}

      {stage.name === "chooser" && (() => {
        const intent = INTENTS.find((item) => item.key === stage.intent)!;
        return (
          <section className="relative flex min-h-[calc(100vh-92px)] flex-col justify-center overflow-hidden">
            <span aria-hidden className="pointer-events-none absolute -right-[320px] top-1/2 hidden -translate-y-1/2 opacity-[0.14] md:block">
              {/* 意图决定水印：看人 → 八卦静盘；问事 → 牌扇 */}
              {intent.key === "person" ? <BaguaRing size={780} /> : <TarotFan size={620} />}
            </span>
            <div className="relative mx-auto w-full max-w-[1120px] px-6 py-12 sm:px-10">
              <button onClick={home}
                      className="mb-6 block text-[11px] tracking-[0.2em] text-ink/35 transition-colors hover:text-[#8f241c]">
                ← 返回
              </button>
              <h2 className="font-serif text-[2.1rem] tracking-[0.14em]">
                <span className="mr-3 text-[1.4rem] text-[#8f241c]">{intent.cn}</span>
                {intent.title}
              </h2>
              <p className="mt-4 font-serif text-[1.05rem] leading-[2] tracking-[0.2em] text-ink/70">
                {intent.line}
              </p>
              <p className="mt-3 max-w-[46rem] text-[12.5px] leading-[2] text-ink/55">
                {intent.desc}
              </p>
              <p className="mt-2 text-[11px] tracking-[0.18em] text-ink/30">选一种方式</p>

              {/* 与首页同一套入场：entry-grid 要带 `in` 才会从隐藏态升上来
                  （少了 in，卡片会停在 opacity:0 的初始态——snapshot 里看得出来） */}
              <div className="entry-grid in grid gap-y-14 pt-8 sm:grid-cols-2">
                {intent.methods.map((mode) => (
                  <button
                    key={mode}
                    onClick={() => setStage({ name: "entry", mode })}
                    className="entry-col group relative pt-7 text-left lg:px-10 lg:first:pl-0 lg:last:pr-0"
                  >
                    <span aria-hidden className="entry-fill" />
                    <span className="entry-num" aria-hidden>{METHODS[mode].cn}</span>
                    <span className="entry-title">{METHODS[mode].title}</span>
                    <span className="entry-line">{METHODS[mode].line}</span>
                    <span className="entry-desc">{METHODS[mode].desc}</span>
                    {METHODS[mode].pair && (
                      <span className="entry-pair">
                        <span aria-hidden className="entry-pair-dot" />
                        含合盘
                      </span>
                    )}
                    <span className="entry-go">
                      进入
                      <span aria-hidden className="entry-arrow">→</span>
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </section>
        );
      })()}

      {stage.name === "entry" && (
        <section className="relative flex min-h-[calc(100vh-92px)] flex-col justify-center overflow-hidden">
          {/* 水印对应体系：起盘与起卦同属八卦（静），星座用黄道盘（缓转） */}
          <span aria-hidden className="pointer-events-none absolute -right-[320px] top-1/2 hidden -translate-y-1/2 opacity-[0.14] md:block">
            {(stage.mode === "chart" || stage.mode === "gua") && <BaguaRing size={780} />}
            {stage.mode === "zodiac" && (
              <span className="spin-slow block">
                <ZodiacWheel size={780} />
              </span>
            )}
          </span>
          {/* 动态光晕：缓慢明暗，比铺一层星点安静 */}
          {stage.mode === "zodiac" && (
            <span aria-hidden className="halo pointer-events-none absolute inset-0" />
          )}

          {/* 起盘（单人）与塔罗是两列：左填右看。生辰这列放的是实时四柱，
              窄栏（max-w-3xl）塞不下两列，所以这两个模式下放宽到 1120px。 */}
          <div className={`relative mx-auto w-full px-6 py-12 sm:px-10 ${
            stage.mode === "tarot" || (stage.mode === "chart" && !pair)
              ? "max-w-[1120px]"
              : "max-w-3xl"
          }`}>
            <div className={stage.mode === "tarot"
              ? "grid items-center gap-12 lg:grid-cols-[minmax(0,1fr)_340px]"
              : ""}>
              <div>
                {/* 返回一级（回到意图页），不是直接回首页：用户改选方式比回首页更常见 */}
                <button onClick={() => stage.name === "entry"
                                  && setStage({ name: "chooser", intent: intentOf(stage.mode) })}
                        className="mb-6 block text-[11px] tracking-[0.2em] text-ink/35 transition-colors hover:text-[#8f241c]">
                  ← {INTENTS.find((item) => item.key === intentOf(stage.mode))?.title ?? "返回"}
                </button>
                <h2 className="font-serif text-[2.1rem] tracking-[0.14em]">
                  <span className="mr-3 text-[1.4rem] text-[#8f241c]">{entry?.cn}</span>
                  {entry?.title}
                  {pair && <span className="ml-3 text-[0.95rem] tracking-[0.18em] text-[#8f241c]">· 合盘</span>}
                </h2>

                {/* 双人模式是**下级功能**，不是第四个入口：它复用同一个模块的算法与口径，
                    只是把"一副盘"换成"两副盘"。所以做成模块内的一档切换。 */}
                {(stage.mode === "chart" || stage.mode === "zodiac") && (
                  <div className="mt-6 flex flex-wrap items-baseline gap-x-5 gap-y-2">
                    {([false, true] as const).map((flag) => (
                      <button key={String(flag)} type="button"
                              onClick={() => setPair(flag)}
                              className={`border-b pb-1 text-[12.5px] tracking-[0.18em] transition-colors ${
                                pair === flag
                                  ? "border-[#8f241c] text-[#8f241c]"
                                  : "border-transparent text-ink/40 hover:text-ink/75"
                              }`}>
                        {flag ? "合盘 · 两个人" : "单人"}
                      </button>
                    ))}
                    <span className="text-[10.5px] leading-relaxed text-ink/30">
                      {pair ? (entry?.pair ?? "") : "一个人的盘"}
                    </span>
                  </div>
                )}

                <div className="mt-9">
                  {stage.mode === "chart" && !pair && (
                    <BirthEntry onSubmit={start} initial={stage.initial}
                                systems={astroUpgrade ? ["astro"] : ["bazi", "ziwei"]} />
                  )}
                  {stage.mode === "chart" && pair && (
                    <SynastryEntry
                      onDone={(result) => setStage({ name: "synastry-result", pair: "chart", result })} />
                  )}
                  {stage.mode === "zodiac" && !pair && (
                    <SignEntry onSubmit={start} initial={stage.initial}
                               onWantChart={() => { setAstroUpgrade(true);
                                 setStage({ name: "entry", mode: "chart" }); }} />
                  )}
                  {stage.mode === "zodiac" && pair && (
                    <ZodiacSynastryEntry
                      onDone={(result) => setStage({ name: "synastry-result", pair: "zodiac", result })} />
                  )}
                  {stage.mode === "tarot" && (
                    <TarotEntry onSubmit={start} initial={stage.initial} />
                  )}
                  {stage.mode === "gua" && (
                    <GuaEntry onSubmit={start} initial={stage.initial} />
                  )}
                </div>

                {/* 塔罗没有双盘模式，理由写在页面上而不是藏起来：
                    一个人抽三张、另一个人也抽三张，得到的是两组独立抽牌，
                    不是同一张牌阵的两半。硬叫"合盘"等于把两次随机数说成一副牌。 */}
                {stage.mode === "tarot" && (
                  <div className="mt-8 border-t rule pt-5">
                    <p className="text-[11px] tracking-[0.2em] text-ink/35">塔罗没有合盘</p>
                    <p className="mt-2 max-w-[42rem] text-[11.5px] leading-[1.95] text-ink/50">
                      塔罗不是一张"盘"，它是问句落定的那一刻抽出的几张牌。两个人各抽一次，
                      得到的是两组互不相干的抽牌——牌与牌之间没有可以交叉计算的几何关系
                      （生辰合盘能算，是因为两支、两颗星之间有合冲、有角度）。
                      把两次抽牌并排放在一起叫"合盘"，只是给随机数加一层语气。
                    </p>
                    <p className="mt-2 text-[11px] leading-[1.9] text-ink/35">
                      想比较两个人：用「生辰起盘 → 合盘」（有盘可算），或「星座观象 → 合盘」（只有日座，但可算）。
                    </p>
                  </div>
                )}

                {/* 起卦：先声明体系与起卦方式，再谈解读——顺序不能倒过来 */}
                {stage.mode === "gua" && (
                  <div className="mt-8 border-t rule pt-5">
                    <p className="text-[11px] tracking-[0.2em] text-ink/35">这一卦按什么读</p>
                    <p className="mt-2 max-w-[42rem] text-[11.5px] leading-[1.95] text-ink/50">
                      三种起卦方式：时间卦与数字卦是梅花本门，摇卦用的是六爻的记录法。
                      不论哪一种起卦，解读一律按梅花易数的体用生克与互卦/变卦，
                      不引入六亲、六神、世应。起卦之后会把这一卦的取数与不确定项写清在页面上。
                    </p>
                    <p className="mt-2 text-[11px] leading-[1.9] text-ink/35">
                      一卦只回答你写下的那一件事；想再问别的，就再起一卦。
                    </p>
                  </div>
                )}
              </div>

              {/* 塔罗：右侧一组实物牌，不做淡背景——要的就是"牌"本身 */}
              {stage.mode === "tarot" && (
                <div aria-hidden className="float-slow hidden justify-self-center lg:block">
                  <TarotFan size={360} />
                </div>
              )}
            </div>
          </div>
        </section>
      )}

      {stage.name === "synastry-result" && stage.pair === "chart" && (
        <div className="mx-auto w-full max-w-[1080px] px-6 sm:px-10">
          <SynastryView result={stage.result}
                        onReset={() => setStage({ name: "entry", mode: "chart" })} />
        </div>
      )}

      {stage.name === "synastry-result" && stage.pair === "zodiac" && (
        <div className="mx-auto w-full max-w-[1080px] px-6 py-12 sm:px-10">
          <ZodiacSynastryView result={stage.result}
                              onReset={() => setStage({ name: "entry", mode: "zodiac" })} />
        </div>
      )}

      {stage.name === "reading" && (
        <div className="mx-auto w-full max-w-[1240px] px-6 sm:px-10">
          <ReadingView input={stage.input} onReset={home} onEdit={() => edit(stage.input)} />
        </div>
      )}

    </div>
  );
}
