"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { BookColumns, BookPage } from "@/components/BookPage";
import { loadKnowledge, type KnowledgeItem, type KnowledgePayload } from "@/lib/knowledge";

const ALL = "all";
const contents = [
  { id: "items", title: "条目与筛选" },
  { id: "standards", title: "证据口径" },
  { id: "sources", title: "来源清单" },
  { id: "transparency", title: "未定位条目" },
  { id: "gaps", title: "查证缺口" },
];

export default function KnowledgePage() {
  const [data, setData] = useState<KnowledgePayload | null>(null);
  const [error, setError] = useState("");
  const [system, setSystem] = useState(ALL);
  const [level, setLevel] = useState(ALL);

  useEffect(() => {
    let alive = true;
    loadKnowledge()
      .then((payload) => { if (alive) setData(payload); })
      .catch((reason: Error) => { if (alive) setError(reason.message); });
    return () => { alive = false; };
  }, []);

  // The API can include multiple records for one id. Keep each record and its source details.
  const shown = useMemo(() => (data?.items ?? [])
    .map((item, index) => ({ item, key: `${item.system}:${item.id}:${item.status}:${index}` }))
    .filter(({ item }) => (system === ALL || item.system === system) && (level === ALL || item.level === level)),
  [data, system, level]);

  return (
    <BookPage title="知识库" route="/knowledge">
      <header className="p5-book-intro">
        <h1 className="p5-book-title">知识库</h1>
        <p>逐条查阅读法、出处状态与适用条件，并核对尚待补齐的来源。</p>
      </header>
      {error && <p role="alert" className="p5-book-paper text-seal">{error}</p>}
      {!error && !data && <p role="status" className="p5-book-meta">正在取台账……</p>}
      {data && (
        <BookColumns contents={contents}>
          <section id="items" className="p5-book-section">
            <div className="p5-book-rule">
              <h2 className="p5-book-heading">条目与筛选</h2>
              <p className="p5-book-meta" role="status">显示 {shown.length} / {data.counts.total} 条</p>
            </div>
            <div className="p5-kb-tally p5-book-meta">
              {data.statuses.map((entry) => <span key={entry.value}>{entry.label} <strong>{entry.count}</strong></span>)}
            </div>
            <div className="p5-kb-filter" aria-label="体系" role="group">
              <span className="p5-book-meta">体系</span>
              <Chip active={system === ALL} hook="system:all" onClick={() => setSystem(ALL)}>全部</Chip>
              {data.counts.systems.map((entry) => (
                <Chip key={entry.value} active={system === entry.value} hook={`system:${entry.value}`}
                      onClick={() => setSystem(entry.value)}>{entry.label} {entry.total}</Chip>
              ))}
            </div>
            <div className="p5-kb-filter" aria-label="依据档位" role="group">
              <span className="p5-book-meta">档位</span>
              <Chip active={level === ALL} hook="level:all" onClick={() => setLevel(ALL)}>全部</Chip>
              {data.levels.map((entry) => (
                <Chip key={entry.value} active={level === entry.value} hook={`level:${entry.value}`}
                      onClick={() => setLevel(entry.value)}>{entry.label} {entry.count}</Chip>
              ))}
            </div>
            {shown.length ? (
              <div className="p5-kb-register">
                <div className="p5-kb-register-head" aria-hidden="true">
                  <span>条目</span><span>依据</span><span>出处状态</span>
                </div>
                <ul>{shown.map(({ item, key }) => <KnowledgeEntry key={key} item={item} />)}</ul>
              </div>
            ) : <p className="p5-book-meta mt-4">当前筛选下没有条目。</p>}
          </section>

          <section id="standards" className="p5-book-section">
            <div className="p5-book-rule"><h2 className="p5-book-heading">证据口径</h2></div>
            <div className="p5-kb-standards">
              <div><h3 className="p5-book-label">依据三档</h3><Criteria entries={data.levels} /></div>
              <div><h3 className="p5-book-label">出处四档</h3><Criteria entries={data.statuses} /></div>
            </div>
            <p className="p5-book-meta mt-3">
              能定位到书页段落的条目 {data.gaps.find((gap) => gap.key === "page_locator")?.counts?.with_locator ?? 0} 条。
            </p>
          </section>

          <section id="sources" className="p5-book-section">
            <div className="p5-book-rule">
              <h2 className="p5-book-heading">来源清单</h2>
              <p className="p5-book-meta">{data.sources.length} 个书目，按书名与版本统计</p>
            </div>
            <table className="p5-book-table" data-kb-bibliography>
              <thead><tr><th scope="col">书目与版本</th><th scope="col">段落</th><th scope="col">文本</th></tr></thead>
              <tbody>
                {data.sources.map((row) => (
                  <tr key={`${row.book}|${row.edition}`}>
                    <th scope="row"><span data-quote="">{row.book} · {row.edition}</span><br />被 {row.count} 条引用</th>
                    <td data-quote="">{row.has_paragraph
                      ? `${row.paragraph_count} 段${row.paragraph_is_text ? " · 口诀正文" : ""}` : "无具体落点"}</td>
                    <td>{row.retrieved ? "有可复现的文本" : "仅书名与版本"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section id="transparency" className="p5-book-section" data-kb-transparency>
            <div className="p5-book-rule"><h2 className="p5-book-heading">未定位条目</h2></div>
            {([
              ["本工具推演的条目", data.transparency.derived],
              ["通行说法但没有段落的条目", data.transparency.common_without_locator],
            ] as const).map(([title, block]) => (
              <div className="mt-4" key={title}>
                <h3 className="p5-book-label">{title} · {block.count} 条</h3>
                <p className="p5-book-meta">{block.note}</p>
                <p className="p5-book-meta" data-quote="">{block.ids.join("、") || "无"}</p>
              </div>
            ))}
          </section>

          <section id="gaps" className="p5-book-section">
            <div className="p5-book-rule"><h2 className="p5-book-heading">查证缺口</h2></div>
            <ul className="mt-3 space-y-2">
              {data.gaps.map((gap) => (
                <li key={gap.key} data-kb-gap="" data-kb-gap-key={gap.key} className="p5-book-paper">
                  <h3 className="p5-book-label">{gap.title}</h3>
                  <p>{gap.statement}</p>
                  <p className="p5-book-meta">补法：{gap.need}</p>
                </li>
              ))}
            </ul>
            <p className="mt-4">这一页存在的意义是让人能挑错。条目、出处状态和缺口均来自 <code className="p5-book-meta">GET /api/knowledge</code>。</p>
          </section>
        </BookColumns>
      )}
    </BookPage>
  );
}

function Criteria({ entries }: { entries: KnowledgePayload["levels"] }) {
  return (
    <dl className="p5-book-meta">
      {entries.map((entry) => (
        <div className="p5-kb-criterion" key={entry.value}>
          <dt>{entry.label} · {entry.count} 条{entry.outbound === false && " · 禁止出站"}</dt>
          <dd>{entry.criteria}</dd>
        </div>
      ))}
    </dl>
  );
}

function KnowledgeEntry({ item }: { item: KnowledgeItem }) {
  const [open, setOpen] = useState(false);
  return (
    <li data-kb-item="" data-kb-id={item.id} data-kb-level={item.level} data-kb-status={item.status} className="p5-kb-entry">
      <div className="p5-kb-row">
        <div>
          <p className="p5-book-meta">{item.system_label} · <code>{item.id}</code></p>
          <p className="p5-book-prose" data-quote="">{item.claim}</p>
        </div>
        <p className="p5-book-meta p5-kb-basis">{item.level} · {item.strength}<br /><span data-quote="">{item.book}</span></p>
        <span className="p5-book-stamp p5-kb-status">{item.status_label}</span>
      </div>
      <details data-kb-evidence onToggle={(event) => setOpen(event.currentTarget.open)}>
        <summary className="p5-book-meta cursor-pointer">核对依据 · {item.sources.length} 个来源</summary>
        {open && (
          <div className="p5-book-paper mt-2">
            <p className="p5-book-meta">命中条件：<span data-quote="">{item.when_summary}</span></p>
            <p className="p5-book-meta">不适用：<span data-quote="">{item.counter}</span></p>
            <ul>
              {item.sources.map((source, index) => (
                <li key={`${source.label}:${source.layer}:${index}`} data-kb-source="" data-kb-layer={source.layer}
                    className="mt-3 border-t rule pt-2">
                  {source.quote.trim() ? <blockquote className="whitespace-pre-wrap" data-quote="">{source.quote}</blockquote>
                    : <p className="p5-book-meta">此来源没有可引原文</p>}
                  <p className="p5-book-meta" data-quote="">{source.layer} · {source.book} · {source.edition}</p>
                  <p className="p5-book-meta" data-quote="">
                    {source.paragraph ? `定位：${source.paragraph}` : "无具体落点"}
                    {source.revision && ` · revision ${source.revision}`}
                    {source.collation && ` · ${source.collation}`}
                    {source.lineage && ` · 谱系 ${source.lineage}`}
                  </p>
                  {source.url && <a href={source.url} target="_blank" rel="noreferrer" className="text-note text-seal underline">查看来源</a>}
                </li>
              ))}
            </ul>
          </div>
        )}
      </details>
    </li>
  );
}

function Chip({ active, hook, onClick, children }: {
  active: boolean; hook: string; onClick: () => void; children: ReactNode;
}) {
  return (
    <button type="button" onClick={onClick} data-kb-filter={hook} aria-pressed={active} className="p5-kb-filter-chip">
      {children}
    </button>
  );
}
