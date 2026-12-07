"use client";

/**
 * 知识库可核清单：把"我们引的是什么、核到哪一步、缺什么"公开成一页。
 *
 * 这一页不是知识展示，是**证据台账**。所以三件事按顺序排：
 * ① 口径（三档依据 / 四档状态各自的门槛）——先说清"够格"是什么意思；
 * ② 现状与来源清单——再说清这些条目现在各停在哪一档、挂在哪本书上、那本书在不在手上；
 * ③ 逐条 + 缺口——最后把 id、命中条件、失效条件、缺什么才能升档全部摊开。
 *
 * 数据全部来自 `GET /api/knowledge`：条目、计数、来源去重、缺口都在后端由条目表现算。
 * 前端不复制任何一条清单或数字——一旦复制，这一页就会从台账变成宣传页
 * （它与 `/capability` 是同一个道理，见 docs/56 §2）。
 *
 * 关于页面文案：docs/22 定的三个禁用词一律不出现（它们的共同点是宣称核过原书）。
 * 唯一例外是**数据自己带的免责句**——`Source.edition` 里写着「本仓库的结构推论，非…原文」，
 * 那是条目表里的字段，不是我们在这页上的措辞，所以它只出现在带 `data-quote` 的数据片段里，
 * `_tools/browser_check_knowledge.mjs` 对这两层分别断言。
 */

import { useEffect, useMemo, useState, type ReactNode } from "react";

import {
  LEVEL_TONE,
  loadKnowledge,
  STATUS_TONE,
  type KnowledgePayload,
} from "@/lib/knowledge";

const ALL = "all";

export default function KnowledgePage() {
  const [data, setData] = useState<KnowledgePayload | null>(null);
  const [error, setError] = useState("");
  /** 筛选只在本机 state 里做：全量才几十条，服务端分页会把"就这么多"这个事实藏起来。 */
  const [system, setSystem] = useState(ALL);
  const [level, setLevel] = useState(ALL);

  useEffect(() => {
    let alive = true;
    loadKnowledge()
      .then((payload) => { if (alive) setData(payload); })
      .catch((reason: Error) => { if (alive) setError(reason.message); });
    return () => { alive = false; };
  }, []);

  const shown = useMemo(
    () => (data?.items ?? []).filter((item) => (system === ALL || item.system === system)
      && (level === ALL || item.level === level)),
    [data, system, level],
  );

  const statusCount = (value: string) =>
    data?.statuses.find((entry) => entry.value === value)?.count ?? 0;
  const gapOf = (key: string) => data?.gaps.find((entry) => entry.key === key);

  /**
   * 现状那一行要说的三件事都由数据决定，不写成固定句：
   * 若哪天真的把某条核到段落，页面必须跟着改口，而不是继续说"我们只有书名"。
   */
  const allCited = statusCount("cited") === (data?.counts.total ?? 0);
  const locators = gapOf("page_locator")?.counts?.with_locator ?? 0;
  const uncharted = locators === 0
    && statusCount("corroborated") === 0 && statusCount("verified") === 0;

  return (
    <main className="mx-auto w-full max-w-[1180px] px-6 pb-24 pt-14 sm:px-10">
      <header className="border-b rule pb-10">
        <p className="label">知识库清单 · 证据台账</p>
        <h1 className="mt-4 font-serif text-[1.9rem] leading-[1.5] tracking-[0.04em] text-ink/85">
          我们引了哪本书，核到哪一步，还缺什么
        </h1>
        <p className="mt-5 max-w-[62ch] text-[13.5px] leading-[2.05] text-ink/60">
          这一页不是知识展示，是台账。每一条读法都写明它引的书、出处停在哪一档、
          缺什么才能升档，以及它在盘上什么时候不成立。你不需要相信我们，
          只需要能顺着书名与条目 id 去挑错。
        </p>
        <p className="mt-4 max-w-[62ch] text-[13px] leading-[1.95] text-ink/45">
          依据分三档：<span className="text-ink/70">口诀</span>（表由它推出，可复现）／
          <span className="text-ink/70"> 通行说法</span>（有书这么讲，但没核过影印本）／
          <span className="text-ink/70"> 本工具推演</span>（我们自己的结构推论，古籍未必这么讲）。
        </p>
      </header>

      {error && (
        <p className="mt-10 border-l-2 border-[#8f241c]/40 pl-4 text-[13px] leading-relaxed text-[#8f241c]/80">
          {error}——本页数据由后端 /api/knowledge 提供，服务没起来时不做替代展示。
          <span className="mt-1 block text-ink/45">（宁可空着，也不在前端编一份台账）</span>
        </p>
      )}

      {!error && !data && (
        <p className="mt-10 text-[13px] text-ink/40">正在取台账……</p>
      )}

      {data && (
        <>
          {/* ── 口径：先说清"够格"是什么意思 ───────────────────────── */}
          <section className="mt-12">
            <p className="label">口径</p>
            <div className="mt-6 grid gap-x-12 gap-y-8 sm:grid-cols-2">
              <div>
                <h2 className="font-serif text-[1.05rem] tracking-[0.06em] text-ink/80">依据三档</h2>
                <ul className="mt-3">
                  {data.levels.map((entry) => (
                    <li key={entry.value}
                        className="grid grid-cols-[auto_1fr] items-baseline gap-x-4 border-t rule py-3">
                      <span className={`shrink-0 border px-2 py-0.5 text-[10.5px]
                                        tracking-[0.08em] ${LEVEL_TONE}`}>
                        {entry.label}
                      </span>
                      <div>
                        <p className="text-[12.5px] leading-[1.9] text-ink/60">{entry.criteria}</p>
                        <p className="mt-1 text-[11px] tracking-[0.1em] text-ink/35">
                          {entry.count} 条在表
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>

              <div>
                <h2 className="font-serif text-[1.05rem] tracking-[0.06em] text-ink/80">
                  出处四档 · 各需什么条件
                </h2>
                <ul className="mt-3">
                  {data.statuses.map((entry) => (
                    <li key={entry.value}
                        className="grid grid-cols-[auto_1fr] items-baseline gap-x-4 border-t rule py-3">
                      <span className={`shrink-0 border px-2 py-0.5 text-[10.5px]
                                        tracking-[0.08em]
                                        ${STATUS_TONE[entry.value] ?? LEVEL_TONE}`}>
                        {entry.label}
                      </span>
                      <div>
                        <p className="text-[12.5px] leading-[1.9] text-ink/60">{entry.criteria}</p>
                        <p className="mt-1 text-[11px] tracking-[0.1em] text-ink/35">
                          {entry.count} 条 · <code className="text-ink/40">{entry.value}</code>
                          {entry.outbound === false && " · 不许出站"}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </section>

          {/* ── 现状：一行事实，数字全来自接口 ─────────────────────── */}
          <section className="mt-10 border-l-2 border-[#8f241c]/40 bg-[#fbf7ec]/50 px-5 py-4">
            <p className="text-[12px] tracking-[0.1em] text-[#8f241c]/80">现状</p>
            <p className="mt-2 text-[13px] leading-[2] text-ink/70">
              共 {data.counts.total} 条：已引（cited）{statusCount("cited")} 条、
              已互校（corroborated）{statusCount("corroborated")} 条、
              已核原文（verified）{statusCount("verified")} 条
              {allCited && "——也就是一条都没有越过第一档"}。
              能指到书页段落的 {locators} 条。
              {uncharted
                ? "所以这一页现在能提供的，是书名与失效条件，不是考据。"
                : "这几条已经能对到段落，其余仍只有书名。"}
            </p>
          </section>

          {/* ── 来源清单：每本书给了什么、有没有段落、在不在手上 ───── */}
          <section className="mt-14">
            <div className="flex flex-wrap items-baseline justify-between gap-3 border-b rule pb-3">
              <p className="label">来源清单</p>
              <span className="text-[11px] tracking-[0.14em] text-ink/35">
                {data.sources.length} 个书目 · 已按书名＋版本去重
              </span>
            </div>
            <ul>
              {data.sources.map((row) => (
                <li key={`${row.book}|${row.edition}`}
                    className="grid gap-y-3 border-b rule py-5 sm:grid-cols-[1.5fr_1fr_1fr] sm:gap-x-8">
                  <div>
                    <p className="font-serif text-[14px] leading-[1.7] text-ink/85" data-quote="">
                      {row.book}
                    </p>
                    <p className="mt-1 text-[11.5px] leading-[1.8] text-ink/45" data-quote="">
                      版本：{row.edition}
                    </p>
                    <p className="mt-1 text-[11px] tracking-[0.1em] text-ink/35">
                      被 {row.count} 条引用
                    </p>
                  </div>
                  <div>
                    <p className="text-[10.5px] tracking-[0.14em] text-ink/40">段落</p>
                    <p className="mt-1 text-[12px] leading-[1.9] text-ink/65" data-quote="">
                      {row.has_paragraph
                        ? row.paragraph_is_text
                          ? `${row.paragraph_count} 段 · 就是正文本身（口诀韵文），不是书页落点`
                          : `${row.paragraph_count} 段`
                        : "无 · 只知道有这本书，不知道落点在哪"}
                    </p>
                  </div>
                  <div>
                    <p className="text-[10.5px] tracking-[0.14em] text-ink/40">文本是否在手上</p>
                    <p className={`mt-1 text-[12px] leading-[1.9] ${
                      row.retrieved ? "text-ink/65" : "text-[#8f241c]/80"}`}>
                      {row.retrieved ? "在 · 仓库内有可复现的文本" : "不在 · 只有书名与版本印象"}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[11px] leading-[1.95] text-ink/35">
              段落为空不是省略：写不出落点就说明没核到那一页，而一张"某书某卷这么说"的
              空头标称，正是这一页要杜绝的东西。
            </p>
          </section>

          {/* ── 逐条透明：自撰与无落点条目点名（K6，不许平均成一个数） ── */}
          <section className="mt-14" data-kb-transparency="">
            <div className="flex flex-wrap items-baseline justify-between gap-3 border-b rule pb-3">
              <p className="label">逐条透明</p>
              <span className="text-[11px] tracking-[0.14em] text-ink/35">
                共 {data.transparency.derived.count + data.transparency.common_without_locator.count} 条需要读者单独留意
              </span>
            </div>
            {([
              ["本工具推演的条目", data.transparency.derived],
              ["通行说法但没有段落的条目", data.transparency.common_without_locator],
            ] as const).map(([title, block]) => (
              <div key={title} className="mt-6">
                <p className="text-[12px] tracking-[0.08em] text-ink/70">
                  {title} · {block.count} 条
                </p>
                <p className="mt-1 max-w-[70ch] text-[11.5px] leading-[1.9] text-ink/45">
                  {block.note}
                </p>
                <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1 font-mono text-[10.5px]
                              leading-[1.9] text-ink/40" data-quote="">
                  {block.ids.length === 0
                    ? "（没有）"
                    : block.ids.map((id) => <span key={id}>{id}</span>)}
                </p>
              </div>
            ))}
          </section>

          {/* ── 逐条：可按体系与档位筛，筛选只在本机 ───────────────── */}
          <section className="mt-14">
            <div className="flex flex-wrap items-baseline justify-between gap-3 border-b rule pb-3">
              <p className="label">逐条</p>
              <span className="text-[11px] tracking-[0.14em] text-ink/35">
                显示 {shown.length} / {data.counts.total}
              </span>
            </div>

            <div className="mt-5 flex flex-wrap items-baseline gap-x-4 gap-y-3">
              <span className="text-[10.5px] tracking-[0.16em] text-ink/35">体系</span>
              <Chip active={system === ALL} hook="system:all" onClick={() => setSystem(ALL)}>
                全部
              </Chip>
              {data.counts.systems.map((entry) => (
                <Chip key={entry.value} active={system === entry.value}
                      hook={`system:${entry.value}`}
                      onClick={() => setSystem(entry.value)}>
                  {entry.label} {entry.total}
                </Chip>
              ))}
            </div>

            <div className="mt-3 flex flex-wrap items-baseline gap-x-4 gap-y-3">
              <span className="text-[10.5px] tracking-[0.16em] text-ink/35">档位</span>
              <Chip active={level === ALL} hook="level:all" onClick={() => setLevel(ALL)}>
                全部
              </Chip>
              {data.levels.map((entry) => (
                <Chip key={entry.value} active={level === entry.value}
                      hook={`level:${entry.value}`}
                      onClick={() => setLevel(entry.value)}>
                  {entry.label} {entry.count}
                </Chip>
              ))}
            </div>

            {shown.length === 0 && (
              <p className="mt-8 text-[12.5px] text-ink/40">
                这一档没有条目——不是加载失败，是表里确实没有。
              </p>
            )}

            <ul className="mt-6">
              {shown.map((item) => (
                <li key={item.id} data-kb-item="" data-kb-status={item.status}
                    data-kb-level={item.level}
                    className="grid grid-cols-[auto_1fr] items-baseline gap-x-5 border-b rule py-5">
                  <span className={`mt-0.5 shrink-0 border px-2 py-0.5 text-[10.5px]
                                    tracking-[0.08em]
                                    ${STATUS_TONE[item.status] ?? LEVEL_TONE}`}>
                    {item.status_label}
                  </span>
                  <div>
                    {/* 这一段是**我们的话**（对这条依据的读法），不是书里的原话：
                        书里的原话排在下面每个来源行里，两者不许混成一团。 */}
                    <p className="text-[10.5px] tracking-[0.14em] text-ink/40">我们的读法</p>
                    <p className="mt-1 font-serif text-[14px] leading-[1.85] text-ink/85" data-quote="">
                      {item.claim}
                    </p>
                    <p className="mt-2 flex flex-wrap items-baseline gap-x-3 gap-y-1
                                  text-[10.5px] tracking-[0.1em] text-ink/40">
                      <span className="rounded-sm bg-ink/[0.06] px-1 py-0.5 text-ink/55">
                        {item.level}
                      </span>
                      <span>{item.strength}</span>
                      <span data-quote="">{item.book}</span>
                      <code className="text-ink/30">{item.id}</code>
                    </p>
                    <p className="mt-2 text-[12px] leading-[1.9] text-ink/50">
                      命中条件：<span data-quote="">{item.when_summary}</span>
                    </p>
                    <p className="mt-1 text-[12px] leading-[1.9] text-ink/45">
                      不适用：<span data-quote="">{item.counter}</span>
                    </p>
                    <ul className="mt-3 space-y-2">
                      {item.sources.map((source) => (
                        <li key={`${item.id}|${source.label}`}
                            data-kb-source="" data-kb-layer={source.layer}
                            className="border-l border-ink/10 pl-3">
                          {/* 先原文、后书名：这一行是**这本书怎么说**，书名只说明是哪一版。
                              quote 由接口原样下发（`Source.to_dict()`），这里不截断、不改写、
                              也不做"摘要"——截断就是把证据变成摘要。空的来源不静默留白，
                              明写一句"没有可引原文"，更不拿 claim 顶替。 */}
                          {source.quote.trim() ? (
                            <p className="mb-1.5 whitespace-pre-wrap font-serif text-[12.5px]
                                          leading-[1.95] text-ink/75" data-quote="">
                              {source.quote}
                            </p>
                          ) : (
                            <p className="mb-1.5 text-[11px] leading-[1.9] text-ink/35">
                              此来源没有可引原文
                            </p>
                          )}
                          <p className="flex flex-wrap items-baseline gap-x-2 text-[11.5px]
                                        leading-[1.9] text-ink/55">
                            <span className="border border-ink/15 px-1.5 py-px text-[10px]
                                             tracking-[0.06em] text-ink/45">
                              {source.layer}
                            </span>
                            <span data-quote="">{source.book}</span>
                            <span className="text-ink/35">{source.edition}</span>
                          </p>
                          <p className="mt-0.5 text-[11px] leading-[1.85] text-ink/40">
                            {source.paragraph
                              ? `定位：${source.paragraph}`
                              : "定位：无 —— 只知道有这本书，指不到具体段落"}
                            {source.revision && ` · revision ${source.revision}`}
                            {source.collation && ` · ${source.collation}`}
                            {source.lineage && ` · 谱系 ${source.lineage}`}
                          </p>
                          {source.url && (
                            <a href={source.url} target="_blank" rel="noreferrer"
                               className="mt-0.5 inline-block border-b border-ink/15 pb-px
                                          text-[10.5px] tracking-[0.08em] text-ink/40
                                          hover:text-[#8f241c]">
                              按 url + revision 重取这一段
                            </a>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                </li>
              ))}
            </ul>
          </section>

          {/* ── 缺口：这一页最重要的地方 ───────────────────────────── */}
          <footer className="mt-16 border-t rule pt-8">
            <p className="label">缺口 · 缺什么才能升档</p>
            <ul className="mt-5 space-y-5">
              {data.gaps.map((gap) => (
                <li key={gap.key} data-kb-gap="" data-kb-gap-key={gap.key}
                    className="border-l-2 border-[#8f241c]/35 pl-4">
                  <p className="text-[12px] tracking-[0.1em] text-[#8f241c]/85">{gap.title}</p>
                  <p className="mt-1.5 text-[12.5px] leading-[1.95] text-ink/65">{gap.statement}</p>
                  <p className="mt-1 text-[11.5px] leading-[1.9] text-ink/45">补法：{gap.need}</p>
                </li>
              ))}
            </ul>

            <p className="mt-10 max-w-[62ch] font-serif text-[13px] leading-[2.05] tracking-[0.04em] text-ink/55">
              这一页存在的意义是让人能挑错：书名、条目 id、命中条件、失效条件都摆在明面上，
              任何一条不对，都能拿这张表去对。
            </p>
            <p className="mt-4 max-w-[62ch] text-[11.5px] leading-[1.95] text-ink/35">
              上面的条目、计数与缺口都来自 <code className="text-ink/50">GET /api/knowledge</code>，
              由 <code className="text-ink/50">engine/knowledge</code> 的条目表现算；
              本页不写死任何一个数字。改一条条目的出处状态，缺口与分布会跟着变。
            </p>
            <a href="/" className="mt-6 inline-block border-b border-ink/20 pb-px
                                     text-[11.5px] tracking-[0.14em] text-ink/50
                                     hover:text-[#8f241c]">
              回到入口
            </a>
          </footer>
        </>
      )}
    </main>
  );
}

/** 筛选项：朱色下划线表示选中，与首页「单人/合盘」那一档同一套视觉。 */
function Chip({
  active, hook, onClick, children,
}: {
  active: boolean;
  hook: string;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button type="button" onClick={onClick} data-kb-filter={hook}
            className={`border-b pb-1 text-[12px] tracking-[0.14em] transition-colors ${
              active
                ? "border-[#8f241c] text-[#8f241c]"
                : "border-transparent text-ink/40 hover:text-ink/75"
            }`}>
      {children}
    </button>
  );
}
