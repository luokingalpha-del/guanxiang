"use client";

/**
 * 能力地图：把"我们会什么、不会什么、为什么"公开成一页。
 *
 * 这一页不是功能列表，是**信任账本**（docs/56 §2）。三件事必须同时可见：
 * ①已实现的格子带口径出处与证据来源；②"可算但无可核来源"的格子标赭色，
 * 提示读者它只能作旁证；③明确不做的格子写清理由——空话（"暂不支持"）由后端
 * `capability.problems()` 拦住，这里不许出现。
 *
 * 数据全部来自 `/api/capability`，前端不复制一份清单。
 */

import { useEffect, useState } from "react";

import { loadCapability, STATE_TONE, type CapabilityPayload } from "@/lib/capability";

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

  return (
    <main className="mx-auto w-full max-w-[1180px] px-6 pb-24 pt-14 sm:px-10">
      <header className="border-b rule pb-10">
        <p className="label">能力地图 · 口径与证据</p>
        <h1 className="mt-4 font-serif text-[1.9rem] leading-[1.5] tracking-[0.04em] text-ink/85">
          我们会什么，不会什么，以及为什么
        </h1>
        <p className="mt-5 max-w-[62ch] text-[13.5px] leading-[2.05] text-ink/60">
          这一页是账本，不是宣传。每一格都写明状态、口径出处和证据来源；
          明确不做的格子会写清理由——因为我们一条影印原文都还没核过，
          所以凡是"通行读法"都只能标未核，不能冒充考据。
        </p>
        <p className="mt-4 max-w-[62ch] text-[13px] leading-[1.95] text-ink/45">
          依据分三档：<span className="text-ink/70">口诀</span>（表由它推出，可复现）／
          <span className="text-ink/70"> 通行说法</span>（有书这么讲，但未核影印原文）／
          <span className="text-ink/70"> 本工具推演</span>（我们自己的结构推论，古籍未必这么讲）。
        </p>
      </header>

      {error && (
        <p className="mt-10 border-l-2 border-[#8f241c]/40 pl-4 text-[13px] leading-relaxed text-[#8f241c]/80">
          {error}——本页数据由后端 /api/capability 提供，服务没起来时不做替代展示。
          <span className="mt-1 block text-ink/45">（宁可空着，也不在前端编一份清单）</span>
        </p>
      )}

      {!error && !data && (
        <p className="mt-10 text-[13px] text-ink/40">正在取账本……</p>
      )}

      {data && (
        <>
          <section className="mt-10 flex flex-wrap items-baseline gap-x-6 gap-y-2 text-[11.5px] tracking-[0.12em] text-ink/45">
            {Object.entries(data.counts).map(([system, row]) => {
              const total = Object.values(row).reduce((sum, value) => sum + value, 0);
              return (
                <span key={system}>
                  <span className="text-ink/60">{system}</span>
                  <span className="ml-1.5 text-ink/35">
                    {row.implemented ?? 0}/{total}
                  </span>
                </span>
              );
            })}
          </section>

          {data.problems.length > 0 && (
            <section className="mt-8 border-l-2 border-[#8f241c]/40 bg-[#fbf7ec]/50 px-5 py-4">
              <p className="text-[12px] tracking-[0.1em] text-[#8f241c]/80">账本自检未通过</p>
              <ul className="mt-2 space-y-1 text-[12.5px] leading-relaxed text-ink/70">
                {data.problems.map((problem) => <li key={problem}>· {problem}</li>)}
              </ul>
            </section>
          )}

          {data.groups.map((group) => (
            <section key={group.system} className="mt-14">
              <div className="flex flex-wrap items-baseline justify-between gap-3 border-b rule pb-3">
                <h2 className="font-serif text-[1.15rem] tracking-[0.06em] text-ink/80">
                  {group.label}
                </h2>
                <span className="text-[11px] tracking-[0.14em] text-ink/35">
                  已实现 {group.items.filter((item) => item.state === "implemented").length}
                  {" / "}
                  {group.items.length}
                </span>
              </div>

              <ul>
                {group.items.map((item) => (
                  <li key={item.id}
                      className="grid grid-cols-[auto_1fr] items-baseline gap-x-5 border-b rule py-4">
                    <span className={`mt-0.5 shrink-0 border px-2 py-0.5 text-[10.5px]
                                      tracking-[0.08em] ${STATE_TONE[item.state]}`}>
                      {item.state_label}
                    </span>
                    <div>
                      <p className="text-[14px] leading-[1.7] text-ink/85">{item.name}</p>

                      {/* 不做的格子：理由就是这一行的正文，不许缩成"暂不支持" */}
                      {item.state === "out_of_scope" || item.state === "deprecated" ? (
                        <p className="mt-1.5 text-[12.5px] leading-[1.9] text-ink/55">
                          为什么不做：{item.reason}
                        </p>
                      ) : (
                        <>
                          {item.spec && (
                            <p className="mt-1.5 text-[12px] leading-[1.85] text-ink/45">
                              口径出处：<span className="text-ink/65">{item.spec}</span>
                            </p>
                          )}
                          {item.state === "computable" && item.reason && (
                            <p className="mt-1 text-[12px] leading-[1.85] text-[#8a6a2a]/80">
                              只能作旁证：{item.reason}
                            </p>
                          )}
                          {item.oracle.length > 0 && (
                            <p className="mt-1 text-[12px] leading-[1.85] text-ink/40">
                              证据：{item.oracle.join("；")}
                            </p>
                          )}
                        </>
                      )}

                      {item.note && (
                        <p className="mt-1.5 text-[12px] leading-[1.9] text-ink/45">
                          已知：{item.note}
                        </p>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ))}

          <footer className="mt-16 border-t rule pt-6">
            <p className="text-[11.5px] leading-[1.95] text-ink/35">
              状态口径：已实现＝有口径出处 + 证据（oracle 或回归测试），可作主证；
              可算 · 无可核来源＝规则确定但命理没有外部真值，只作旁证；
              明确不做＝写清理由（"暂不支持"这类空话会被后端自检拦下）。
            </p>
            <p className="mt-2 text-[11.5px] leading-[1.95] text-ink/35">
              本页由 <code className="text-ink/50">engine/capability.py</code> 的账本生成，
              与线上实现同源；改动技法状态必须同时改那份账本。
            </p>
            <a href="/" className="mt-5 inline-block border-b border-ink/20 pb-px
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
