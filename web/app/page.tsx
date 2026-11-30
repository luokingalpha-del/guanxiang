"use client";

import { useEffect, useState } from "react";
import { BirthEntry, SignEntry, TarotEntry } from "@/components/Entries";
import SynastryEntry from "@/components/SynastryEntry";
import SynastryView from "@/components/SynastryView";
import ReadingView from "@/components/ReadingView";
import Rose from "@/components/Rose";
import { BaguaRing, TarotFan, ZodiacWheel } from "@/components/Watermarks";
import { useInView, usePointerParallax, useScrollParallax } from "@/components/motion";
import { clearHistory, loadHistory, whenLabel, type HistoryItem } from "@/lib/history";
import type { ReadingInput, ReadingMode } from "@/lib/reading";
import type { SynastryResult } from "@/lib/synastry";

type Stage =
  | { name: "home" }
  /** `initial` 用于"改出生地"：把上次填的东西带回来，不让用户重输一遍 */
  | { name: "entry"; mode: ReadingMode; initial?: ReadingInput }
  | { name: "reading"; input: ReadingInput }
  /** 合盘不进 `reading`：它没有会话、没有四段、没有可回看的 URL，混进同一条流程会误导 */
  | { name: "synastry" }
  | { name: "synastry-result"; result: SynastryResult };

/**
 * 入口文案分两层，各司其职：
 * - `line`：意象句，四四对仗，和首屏「天垂象，地成文」同一口气，负责立气象；
 * - `desc`：小字说明，负责说清"点进去会得到什么"。
 * 只留意象会让人不知道差别，只留说明就退回成功能列表——两层都写才两全。
 * 三句各自贴自己的体系：起盘是"三盘并起"，星座是"无时辰只观日"，塔罗是"问既出口已成阵"。
 */
const ENTRIES: { mode: ReadingMode | "synastry"; cn: string; title: string; line: string;
                 desc: string }[] = [
  {
    mode: "chart",
    cn: "一",
    title: "生辰起盘",
    line: "同此一辰，三盘并起。",
    desc: "八字纪气、紫微定位、黄道量度——同一副盘，三个切面互参。",
  },
  {
    mode: "zodiac",
    cn: "二",
    title: "星座观象",
    line: "时辰未定，先观太阳。",
    desc: "只取日座之象，不谈宫位与相位；先给方向，再决定要不要深排。",
  },
  {
    mode: "tarot",
    cn: "三",
    title: "塔罗开牌",
    line: "一问既立，三牌列象。",
    desc: "带一个问题入阵，过去、现在、未来各一张；正逆位与牌义逐张对照，不自由发挥。",
  },
  {
    mode: "synastry",
    cn: "四",
    title: "合盘比对",
    line: "两盘相照，各见其形。",
    desc: "填两个人的生辰，交叉算出哪些关系成立、哪些相反；不给匹配度，也不下断语。",
  },
];

export default function Page() {
  const [stage, setStage] = useState<Stage>({ name: "home" });
  const [history, setHistory] = useState<HistoryItem[]>([]);

  // 回到首页时重读一遍：刚做完的那次解读要立刻出现在列表里
  useEffect(() => {
    if (stage.name === "home") setHistory(loadHistory());
  }, [stage]);

  const start = (input: ReadingInput) => setStage({ name: "reading", input });
  const home = () => setStage({ name: "home" });
  /** 带着已填的输入回到入口页：出生地写错了才不用从头再填一遍 */
  const edit = (input: ReadingInput) =>
    setStage({ name: "entry", mode: input.mode, initial: input });
  const entry = ENTRIES.find((item) =>
    item.mode === (stage.name === "entry" ? stage.mode : ""));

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

          {/* ── 四条入口：进入视口后逐个落下，hover 时界栏线自左填朱 ── */}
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
                 className={`entry-grid grid gap-y-14 sm:grid-cols-2 lg:grid-cols-4 ${grid.inView ? "in" : ""}`}>
              {ENTRIES.map((item, index) => (
                <button
                  key={item.mode}
                  onClick={() => setStage(item.mode === "synastry"
                    ? { name: "synastry" }
                    : { name: "entry", mode: item.mode })}
                  className="entry-col group relative pt-7 text-left lg:px-10 lg:first:pl-0 lg:last:pr-0"
                >
                  <span aria-hidden className="entry-fill" />
                  <span className="entry-num" aria-hidden>{item.cn}</span>
                  <span className="entry-title">{item.title}</span>
                  <span className="entry-line">{item.line}</span>
                  <span className="entry-desc">{item.desc}</span>
                  <span className="entry-go">
                    进入
                    <span aria-hidden className="entry-arrow">→</span>
                  </span>
                </button>
              ))}
            </div>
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

      {stage.name === "entry" && (
        <section className="relative flex min-h-[calc(100vh-92px)] flex-col justify-center overflow-hidden">
          {/* 水印对应体系：起盘=八卦生肖（静），星座=黄道盘（缓转） */}
          <span aria-hidden className="pointer-events-none absolute -right-[320px] top-1/2 hidden -translate-y-1/2 opacity-[0.14] md:block">
            {stage.mode === "chart" && <BaguaRing size={780} />}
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

          <div className={`relative mx-auto w-full px-6 py-12 sm:px-10 ${
            stage.mode === "tarot" ? "max-w-[1120px]" : "max-w-3xl"
          }`}>
            <div className={stage.mode === "tarot"
              ? "grid items-center gap-12 lg:grid-cols-[minmax(0,1fr)_340px]"
              : ""}>
              <div>
                <button onClick={home}
                        className="mb-6 block text-[11px] tracking-[0.2em] text-ink/35 transition-colors hover:text-[#8f241c]">
                  ← 换一个
                </button>
                <h2 className="font-serif text-[2.1rem] tracking-[0.14em]">
                  <span className="mr-3 text-[1.4rem] text-[#8f241c]">{entry?.cn}</span>
                  {entry?.title}
                </h2>

                <div className="mt-9">
                  {stage.mode === "chart" && (
                    <BirthEntry onSubmit={start} initial={stage.initial} />
                  )}
                  {stage.mode === "zodiac" && (
                    <SignEntry onSubmit={start} initial={stage.initial}
                               onWantChart={() => setStage({ name: "entry", mode: "chart" })} />
                  )}
                  {stage.mode === "tarot" && (
                    <TarotEntry onSubmit={start} initial={stage.initial} />
                  )}
                </div>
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

      {stage.name === "synastry" && (
        <section className="mx-auto w-full max-w-[1080px] px-6 py-14 sm:px-10">
          <button onClick={home}
                  className="mb-6 block text-[11px] tracking-[0.2em] text-ink/35 transition-colors hover:text-[#8f241c]">
            ← 换一个
          </button>
          <h2 className="font-serif text-[2.1rem] tracking-[0.14em]">
            <span className="mr-3 text-[1.4rem] text-[#8f241c]">四</span>
            合盘比对
          </h2>
          <p className="mt-3 max-w-[46rem] text-[12.5px] leading-[2] text-ink/45">
            两个人的盘各自排好之后交叉计算：日主生克、地支的合冲害刑、跨盘相位、夫妻宫与命宫的互看。
            这一页不追问"合不合适"，只把成立的关系摆出来，由你判断它对你的意义。
          </p>
          <div className="mt-10">
            <SynastryEntry onDone={(result) => setStage({ name: "synastry-result", result })} />
          </div>
        </section>
      )}

      {stage.name === "synastry-result" && (
        <div className="mx-auto w-full max-w-[1080px] px-6 sm:px-10">
          <SynastryView result={stage.result} onReset={() => setStage({ name: "synastry" })} />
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
