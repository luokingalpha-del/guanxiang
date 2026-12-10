"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import AtlasCompass from "@/components/AtlasCompass";
import { BirthEntry, GuaEntry, SignEntry, TarotEntry, type EntryDrafts } from "@/components/Entries";
import { PageFooter, PageFrame, PageHeader, Plate, type PaperMotif } from "@/components/PageFrame";
import ReadingView from "@/components/ReadingView";
import SynastryEntry from "@/components/SynastryEntry";
import SynastryView from "@/components/SynastryView";
import ZodiacSynastryEntry from "@/components/ZodiacSynastryEntry";
import ZodiacSynastryView from "@/components/ZodiacSynastryView";
import { clearHistory, loadHistory, whenLabel, type HistoryItem } from "@/lib/history";
import type { ReadingInput, ReadingMode } from "@/lib/reading";
import type { SynastryResult, ZodiacResult } from "@/lib/synastry";
import { themeOf, useTheme } from "@/lib/theme";

type IntentKey = "person" | "question";

type Stage =
  | { name: "home"; returnTo?: IntentKey }
  | { name: "entry"; mode: ReadingMode; initial?: ReadingInput; restore?: { scrollY: number; focus: string } }
  | { name: "reading"; input: ReadingInput }
  | { name: "synastry-result"; pair: "chart"; result: SynastryResult }
  | { name: "synastry-result"; pair: "zodiac"; result: ZodiacResult };

const METHODS: Record<ReadingMode, { title: string; detail: string }> = {
  chart: { title: "生辰起盘", detail: "八字与紫微" },
  zodiac: { title: "星座观象", detail: "太阳星座" },
  tarot: { title: "塔罗开牌", detail: "" },
  gua: { title: "起卦", detail: "时间、数字或摇卦" },
};

const INTENTS: { key: IntentKey; title: string; methods: ReadingMode[] }[] = [
  { key: "person", title: "看这个人", methods: ["chart", "zodiac"] },
  { key: "question", title: "问这件事", methods: ["tarot", "gua"] },
];

const ENTRY_VERSE: Record<ReadingMode, string> = {
  chart: "以一辰为引，循四柱与十二宫观其形。",
  zodiac: "从太阳所在的星宫，认出这一段黄道。",
  tarot: "将眼前这一问，交给一幅牌阵照见。",
  gua: "一事成问，六爻从下而上。",
};

function intentOf(mode: ReadingMode) {
  return INTENTS.find((intent) => intent.methods.includes(mode)) ?? INTENTS[0];
}

function EntryLayout({ mode, title, motif, restore, onBack, children }: {
  mode: ReadingMode; title: string; motif?: PaperMotif;
  restore?: { scrollY: number; focus: string };
  onBack: () => void; children: ReactNode;
}) {
  useTheme(themeOf(mode));
  const titleRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (!restore) titleRef.current?.focus({ preventScroll: true });
  }, [restore]);
  // 结果页「返回」：先恢复提交前的滚动位置，再把焦点还给发起提交的控件。
  useLayoutEffect(() => {
    if (!restore) return;
    window.scrollTo(0, restore.scrollY);
    const target = restore.focus ? document.querySelector(restore.focus) : null;
    if (target instanceof HTMLElement) target.focus({ preventScroll: true });
    else titleRef.current?.focus({ preventScroll: true });
  }, [restore]);
  return (
    <PageFrame spine="观象" motif={motif} motifContext="entry">
      <PageHeader>
        <button type="button" onClick={onBack} className="page-link min-h-10 text-label">
          ← {intentOf(mode).title}
        </button>
      </PageHeader>
      <main className={`page-shell pb-6 pt-4 sm:pb-9 sm:pt-6 page-settle${restore ? " page-settle--back" : ""}`}>
        <div className="mb-4 border-l-bold border-seal pl-3 sm:mb-5 sm:pl-4">
          <h1 ref={titleRef} tabIndex={-1} className="font-serif text-page focus:outline-none sm:text-display"><span className={`page-title-ink${restore ? " page-title-ink--static" : ""}`}>{title}</span></h1>
          <p className="mt-1 font-serif text-reading text-muted">{ENTRY_VERSE[mode]}</p>
        </div>
        {children}
      </main>
      <PageFooter><p className="text-note">未提交的填写内容仅暂存在当前页面，刷新会清除。</p></PageFooter>
    </PageFrame>
  );
}

export default function Page() {
  const [stage, setStage] = useState<Stage>({ name: "home" });
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [pair, setPair] = useState(false);
  const [astroUpgrade, setAstroUpgrade] = useState(false);
  const drafts = useRef<EntryDrafts>({});
  const pairDrafts = useRef({ chart: false, zodiac: false });
  const returnRef = useRef<{ scrollY: number; focus: string } | null>(null);

  useEffect(() => {
    if (stage.name === "home") {
      setHistory(loadHistory());
      setAstroUpgrade(false);
      if (stage.returnTo) document.getElementById(stage.returnTo)?.focus({ preventScroll: true });
    }
  }, [stage]);

  const start = (input: ReadingInput, source: "entry" | "history" = "entry") => {
    // 入口提交只认稳定的提交控件，不靠 activeElement 猜：Safari 指针点击按钮不聚焦。
    // 历史「再看一次」不是入口提交，不记录/恢复入口滚动。
    returnRef.current = source === "entry"
      ? { scrollY: window.scrollY, focus: "[data-entry-submit]" }
      : null;
    // 结果页从顶端开始：提交时入口往往已经滚到表单中部。
    window.scrollTo(0, 0);
    setStage({ name: "reading", input });
  };
  const home = (returnTo?: IntentKey) => {
    window.scrollTo(0, 0);
    setStage({ name: "home", returnTo });
  };
  const openMethod = (mode: ReadingMode) => {
    returnRef.current = null;
    window.scrollTo(0, 0);
    setAstroUpgrade(false);
    setPair((mode === "chart" || mode === "zodiac") && pairDrafts.current[mode]);
    setStage({ name: "entry", mode });
  };
  const edit = (input: ReadingInput) => {
    const astrology = input.mode === "chart" && Boolean(input.systems?.includes("astro"));
    delete drafts.current[astrology ? "astro" : input.mode];
    setPair(false);
    setAstroUpgrade(astrology);
    const restore = returnRef.current ?? undefined;
    window.scrollTo(0, 0);
    setStage({ name: "entry", mode: input.mode, initial: input, restore });
  };

  if (stage.name === "home") {
    return (
      <PageFrame spine="观象">
        <PageHeader>
          <span className="page-masthead__name text-label">观象</span>
        </PageHeader>

        <main className={`page-shell home-main page-settle${stage.returnTo ? " page-settle--back" : ""}`}>
          <div className="home-guide">
            <div className="home-intro">
              <h1 className="font-serif home-title"><span className={`page-title-ink${stage.returnTo ? " page-title-ink--static" : ""}`}>盘算清楚，<br />再谈选择。</span></h1>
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
                          {METHODS[mode].detail && <span className="text-note home-method__detail">{METHODS[mode].detail}</span>}
                          <span className="home-method__arrow text-control" aria-hidden="true">→</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </nav>
          </div>

          <Plate title="观象罗盘">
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
                      <button type="button" className="page-link" onClick={() => start(item.input, "history")}>再看一次</button>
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
          <div className="home-colophon text-note">
            <p className="home-colophon__edition">
              <span className="font-serif">观象</span>
              <time dateTime="2026">2026</time>
            </p>
            <p>盘由程序算，话由模型说；不预测必然。</p>
          </div>
        </PageFooter>
      </PageFrame>
    );
  }

  if (stage.name === "entry") {
    const { mode, initial } = stage;
    const canPair = mode === "chart" || mode === "zodiac";
    const intent = intentOf(mode);
    const title = mode === "chart" && astroUpgrade ? "出生本命盘" : METHODS[mode].title;
    const shared = { drafts: drafts.current, initial, onSubmit: (input: ReadingInput) => start(input, "entry") };
    return (
      <EntryLayout key={mode === "chart" && astroUpgrade ? "chart-astro" : mode}
                   mode={mode} title={title} restore={stage.restore}
                   motif={mode === "chart" && !astroUpgrade ? "bazi" : mode === "gua" ? "gua" : undefined}
                   onBack={() => home(intent.key)}>
        {canPair && (
          <div role="group" aria-label="选择单人或合盘" className="mb-4 flex flex-wrap items-center gap-2">
            <span className="mr-1 text-note text-muted">含合盘</span>
            {([false, true] as const).map((flag) => (
              <button key={String(flag)} type="button" aria-pressed={pair === flag}
                      onClick={() => { pairDrafts.current[mode] = flag; setPair(flag); }}
                      className={`min-h-8 border-fine px-2 text-label transition-colors hover:border-seal ${pair === flag
                        ? "border-seal bg-surface-inset text-seal" : "border-edge text-muted"}`}>
                {flag ? "合盘 · 两个人" : "单人"}
              </button>
            ))}
          </div>
        )}
        {mode === "chart" && (pair
          ? <SynastryEntry drafts={drafts.current} onDone={(result) => setStage({ name: "synastry-result", pair: "chart", result })} />
          : <BirthEntry key={astroUpgrade ? "astro" : "chart"} {...shared} astrology={astroUpgrade} />)}
        {mode === "zodiac" && (pair
          ? <ZodiacSynastryEntry drafts={drafts.current} onDone={(result) => setStage({ name: "synastry-result", pair: "zodiac", result })} />
          : <SignEntry {...shared} onWantChart={() => {
              returnRef.current = null;
              setPair(false);
              setAstroUpgrade(true);
              window.scrollTo(0, 0);
              setStage({ name: "entry", mode: "chart" });
            }} />)}
        {mode === "tarot" && <TarotEntry {...shared} />}
        {mode === "gua" && <GuaEntry {...shared} />}
      </EntryLayout>
    );
  }

  if (stage.name === "reading") {
    return <ReadingView input={stage.input} onReset={() => home()} onEdit={() => edit(stage.input)} />;
  }

  return (
    <div className="min-h-screen">
      <div aria-hidden className="h-[3px] w-full bg-seal" />
      <header className="mx-auto w-full max-w-[1240px] px-6 py-5 sm:px-10">
        <button type="button" onClick={() => home()} className="seal-solid" aria-label="回到首页">观象</button>
      </header>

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


    </div>
  );
}


