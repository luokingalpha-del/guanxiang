"use client";

import { useEffect, useState } from "react";
import { BookColumns, BookPage } from "@/components/BookPage";
import { loadCapability, type CapabilityPayload } from "@/lib/capability";

function reasonText(reason: string) {
  return reason.replace("不许一律写成「典籍原文」", "引文须标明实际查证的档位");
}

export default function CapabilityPage() {
  const [data, setData] = useState<CapabilityPayload | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    loadCapability()
      .then((payload) => { if (alive) setData(payload); })
      .catch((reason: Error) => { if (alive) setError(reason.message); });
    return () => { alive = false; };
  }, []);

  const contents = data ? [
    { id: "matrix", title: "能力矩阵" },
    ...data.groups.map(({ system, label }) => ({ id: `cap-${system}`, title: label })),
    { id: "standards", title: "状态口径" },
  ] : [];

  return (
    <BookPage title="能力地图" route="/capability">
      <header className="p5-book-intro">
        <h1 className="p5-book-title">能力地图</h1>
        <p>查看各体系已实现的技法、可用证据，以及明确留在范围外的能力。</p>
      </header>
      {error && <p role="alert" className="p5-book-paper text-seal">{error}</p>}
      {!error && !data && <p role="status" className="p5-book-meta">正在取账本……</p>}
      {data && (
        <BookColumns contents={contents}>
          <section id="matrix" className="p5-book-section">
            <div className="p5-book-rule">
              <h2 className="p5-book-heading">能力矩阵</h2>
              <p className="p5-book-meta">{data.groups.reduce((sum, group) => sum + group.items.length, 0)} 个技法格</p>
            </div>
            <table className="p5-book-table" data-capability-matrix>
              <thead>
                <tr>
                  <th scope="col">体系</th>
                  {data.states.map((state) => <th scope="col" key={state.value}>{state.label}</th>)}
                </tr>
              </thead>
              <tbody>
                {data.groups.map((group) => (
                  <tr key={group.system}>
                    <th scope="row"><a href={`#cap-${group.system}`} className="text-seal underline">{group.label}</a></th>
                    {data.states.map((state) => (
                      <td key={state.value}>{data.counts[group.system]?.[state.value] ?? 0}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {data.problems.length > 0 && (
              <div className="p5-book-paper mt-3">
                <h3 className="p5-book-label text-seal">账本自检未通过</h3>
                <ul className="p5-book-meta">{data.problems.map((problem, index) => <li key={index}>{problem}</li>)}</ul>
              </div>
            )}
          </section>

          {data.groups.map((group) => (
            <section key={group.system} id={`cap-${group.system}`} className="p5-book-section">
              <div className="p5-book-rule">
                <h2 className="p5-book-heading">{group.label}</h2>
                <p className="p5-book-meta">已实现 {data.counts[group.system]?.implemented ?? 0} / {group.items.length}</p>
              </div>
              <ul>
                {group.items.map((item) => (
                  <li key={item.id} data-capability-item={item.id} data-capability-state={item.state} className="p5-capability-row">
                    <h3 className="p5-book-label">{item.name}</h3>
                    <span className="p5-book-stamp p5-capability-state" data-state-label>{item.state_label}</span>
                    <div className="p5-capability-evidence">
                      {item.state === "out_of_scope" || item.state === "deprecated" ? (
                        <p className="p5-book-meta" data-capability-reason>为什么不做：{item.reason}</p>
                      ) : (
                        <>
                          {item.spec && <p className="p5-book-meta">口径出处：{item.spec}</p>}
                          {item.state === "computable" && item.reason && <p className="p5-book-meta">只能作旁证：{reasonText(item.reason)}</p>}
                          {item.oracle.length > 0 && <p className="p5-book-meta">证据：{item.oracle.join("；")}</p>}
                        </>
                      )}
                      {item.note && <p className="p5-book-meta">已知：{item.note}</p>}
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ))}

          <section id="standards" className="p5-book-section">
            <div className="p5-book-rule"><h2 className="p5-book-heading">状态口径</h2></div>
            <p className="mt-3">已实现的技法有口径出处和可核证据。可算而缺可核来源的技法只作旁证。明确不做的技法逐条列出理由。</p>
            <p className="p5-book-meta mt-2">本页由 <code>engine/capability.py</code> 的能力账本生成。</p>
          </section>
        </BookColumns>
      )}
    </BookPage>
  );
}
