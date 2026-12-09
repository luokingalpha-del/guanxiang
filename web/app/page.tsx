"use client";

import { useEffect, useState } from "react";
import AtlasCompass from "@/components/AtlasCompass";
import BirthDial from "@/components/BirthDial";
import { BirthEntry, GuaEntry, SignEntry, TarotEntry } from "@/components/Entries";
import { PageFooter, PageFrame, PageHeader, Plate, Seal } from "@/components/PageFrame";
import ReadingView from "@/components/ReadingView";
import SynastryEntry from "@/components/SynastryEntry";
import SynastryView from "@/components/SynastryView";
import { BaguaRing, ZodiacWheel } from "@/components/Watermarks";
import ZodiacSynastryEntry from "@/components/ZodiacSynastryEntry";
import ZodiacSynastryView from "@/components/ZodiacSynastryView";
import { clearHistory, loadHistory, whenLabel, type HistoryItem } from "@/lib/history";
import type { ReadingInput, ReadingMode } from "@/lib/reading";
import type { SynastryResult, ZodiacResult } from "@/lib/synastry";

type IntentKey = "person" | "question";

type Stage =
  | { name: "home"; returnTo?: IntentKey }
  | { name: "entry"; mode: ReadingMode; initial?: ReadingInput }
  | { name: "reading"; input: ReadingInput }
  | { name: "synastry-result"; pair: "chart"; result: SynastryResult }
  | { name: "synastry-result"; pair: "zodiac"; result: ZodiacResult };

const METHODS: Record<ReadingMode, { title: string; detail: string }> = {
  chart: { title: "生辰起盘", detail: "八字与紫微" },
  zodiac: { title: "星座观象", detail: "太阳星座" },
  tarot: { title: "塔罗开牌", detail: "牌阵解读" },
  gua: { title: "起卦", detail: "时间、数字或摇卦" },
};

const INTENTS: { key: IntentKey; title: string; methods: ReadingMode[] }[] = [
  { key: "person", title: "看这个人", methods: ["chart", "zodiac"] },
  { key: "question", title: "问这件事", methods: ["tarot", "gua"] },
];

function intentOf(mode: ReadingMode) {
  return INTENTS.find((intent) => intent.methods.includes(mode)) ?? INTENTS[0];
}

export default function Page() {
  const [stage, setStage] = useState<Stage>({ name: "home" });
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [pair, setPair] = useState(false);
  const [astroUpgrade, setAstroUpgrade] = useState(false);

  useEffect(() => {
    if (stage.name === "home") {
      setHistory(loadHistory());
      setPair(false);
      setAstroUpgrade(false);
      if (stage.returnTo) document.getElementById(stage.returnTo)?.focus();
    }
    if (stage.name === "entry" && !stage.initial) setPair(false);
  }, [stage]);

  const start = (input: ReadingInput) => setStage({ name: "reading", input });
  const home = (returnTo?: IntentKey) => {
    if (!returnTo) window.scrollTo(0, 0);
    setStage({ name: "home", returnTo });
  };
  const openMethod = (mode: ReadingMode) => {
    window.scrollTo(0, 0);
    setStage({ name: "entry", mode });
  };
  const edit = (input: ReadingInput) =>
    setStage({ name: "entry", mode: input.mode, initial: input });

  if (stage.name === "home") {
    return (
      <PageFrame spine="观象 · 图谱">
        <PageHeader>
          <span className="page-masthead__name text-label">观象</span>
          <Seal outline>朱记</Seal>
        </PageHeader>

        <main className="page-shell home-main">
          <div className="home-guide">
            <div className="home-intro">
              <h1 className="font-serif home-title">盘算清楚，<br />再谈选择。</h1>
              <p className="font-serif text-reading home-motto">天垂象，地成文。观其象，择其行。</p>
            </div>

            <nav className="home-index" aria-label="选择解读方式">
              {INTENTS.map(({ key, title, methods }) => (
                <section key={key} className="home-intent" aria-labelledby={key}>
                  <h2 id={key} tabIndex={-1} className="font-serif text-section">{title}</h2>
                  <ul className="home-methods">
                    {methods.map((mode) => (
                      <li key={mode}>
                        <button type="button" className="home-method" onClick={() => openMethod(mode)}>
                          <span className="text-control">{METHODS[mode].title}</span>
                          <span className="text-note home-method__detail">{METHODS[mode].detail}</span>
                          <span className="home-method__arrow text-control" aria-hidden="true">→</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </nav>
          </div>

          <Plate title="观象罗盘" number="一" caption="外圈黄道，中圈二十四向，内圈十二支。">
            <AtlasCompass />
          </Plate>
        </main>

        <PageFooter>
          {history.length > 0 && (
            <section className="home-history" aria-labelledby="recent">
              <div className="home-history__header">
                <h2 id="recent" className="font-serif text-section">最近的记录</h2>
                <button type="button" className="page-link text-label" onClick={() => { clearHistory(); setHistory([]); }}>
                  清空
                </button>
              </div>
              <ul>
                {history.map((item) => (
                  <li key={item.sessionId} className="home-history__item">
                    <time dateTime={item.at} className="text-note">{whenLabel(item.at)}</time>
                    <span className="text-control">{item.label}</span>
                    <span className="home-history__actions text-label">
                      <a href={`/session/${item.sessionId}/report`} target="_blank" rel="noreferrer" className="page-link">
                        看报告
                      </a>
                      <button type="button" className="page-link" onClick={() => start(item.input)}>再看一次</button>
                    </span>
                  </li>
                ))}
              </ul>
              <p className="text-note">记录只保存在本机浏览器。</p>
            </section>
          )}
          <nav className="home-references text-label" aria-label="查证入口">
            <a href="/capability" className="page-link">能力地图</a>
            <a href="/knowledge" className="page-link">知识库清单</a>
            <a href="/transits" className="page-link">行运位置层</a>
          </nav>
        </PageFooter>
      </PageFrame>
    );
  }

  return (
    <div className="min-h-screen">
      <div aria-hidden className="h-[3px] w-full bg-seal" />
      <header className="mx-auto w-full max-w-[1240px] px-6 py-5 sm:px-10">
        <button type="button" onClick={() => home()} className="seal-solid" aria-label="回到首页">观象</button>
      </header>

      {stage.name === "entry" && (
        <section className="relative flex min-h-[calc(100vh-92px)] flex-col justify-center overflow-hidden">
          {stage.mode === "chart" && (
            <BirthDial className="pointer-events-none absolute bottom-0 right-0 w-[min(680px,100vw)] translate-x-[28%] translate-y-1/4 text-ink opacity-[0.06]" />
          )}
          {stage.mode === "gua" && (
            <span aria-hidden="true" className="pointer-events-none absolute bottom-0 right-0 w-[min(780px,110vw)] translate-x-1/2 text-ink opacity-[0.07]">
              <BaguaRing size={780} monochrome className="block h-auto w-full" />
            </span>
          )}
          {stage.mode === "zodiac" && (
            <>
              <span aria-hidden="true" className="halo pointer-events-none absolute inset-0" />
              <span aria-hidden="true" className="pointer-events-none absolute -right-10 top-1/2 w-[clamp(320px,60vw,780px)] -translate-y-1/2 text-accent sm:-right-16">
                <ZodiacWheel size={780} className="spin-slow block h-auto w-full" />
              </span>
            </>
          )}

          <div className={`relative mx-auto w-full px-6 py-12 sm:px-10 ${
            stage.mode === "tarot"
              || ((stage.mode === "chart" || stage.mode === "zodiac") && !pair)
              ? "max-w-[1120px]"
              : "max-w-3xl"
          }`}>
            <button type="button" onClick={() => home(intentOf(stage.mode).key)}
                    className="mb-6 block font-sans text-label text-muted transition-colors hover:text-seal">
              ← {intentOf(stage.mode).title}
            </button>
            <h2 className="font-serif text-[2.1rem] tracking-[0.14em]">
              {METHODS[stage.mode].title}
              {pair && <span className="ml-3 text-[0.95rem] tracking-[0.18em] text-seal">· 合盘</span>}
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
                              ? "border-seal text-seal"
                              : "border-transparent text-ink/40 hover:text-ink/75"
                          }`}>
                    {flag ? "合盘 · 两个人" : "单人"}
                  </button>
                ))}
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
          <ReadingView input={stage.input} onReset={() => home()} onEdit={() => edit(stage.input)} />
        </div>
      )}

    </div>
  );
}


