"use client";

import SynastryReading from "@/components/SynastryReading";
import type { BranchRelation, Slots, SynastryResult } from "@/lib/synastry";

/** 从结果里的双方摘要复原入参：解读接口要**服务端重算**，所以只传原始输入。 */
function slotsOf(party: SynastryResult["parties"]["a"]): Slots {
  const birth = party.birth ?? {};
  const pad = (value: number | undefined) => String(value ?? 0).padStart(2, "0");
  return {
    birth_date: `${birth.year}-${pad(birth.month)}-${pad(birth.day)}`,
    hour: birth.hour ?? null,
    minute: birth.minute ?? 0,
    time_precision: party.time_precision === "L3" ? "L3" : "L0",
    gender: (party.gender as "male" | "female") ?? "male",
    birthplace: party.place ?? null,
    calendar_type: "solar",
  };
}

/**
 * 合盘结果：只有可核对的行，没有一句话的结论。
 *
 * 版面顺序刻意是「先声明不给什么 → 再给能对上的东西」：
 * 用户带着"我们合不合"的预期进来，先看到"这里没有分数"才不会一路往下找。
 * 每一块都标了它用的口径（`basis` / `ruleset`），因为合盘的分歧几乎全在口径上。
 */

function Relations({ rows }: { rows: BranchRelation[] }) {
  if (!rows.length) {
    return <span className="text-[12.5px] text-ink/35">两支无关系</span>;
  }
  return (
    <span className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
      {rows.map((row) => (
        <span key={`${row.type}-${row.pair}`}
              className="border-b border-[#8f241c]/25 pb-0.5 text-[12.5px] text-ink/75">
          {row.text}
        </span>
      ))}
    </span>
  );
}

function Section({ title, note, children }: {
  title: string; note?: string; children: React.ReactNode;
}) {
  return (
    <section className="border-t rule pt-7">
      <div className="mb-5 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h3 className="text-[13px] tracking-[0.26em] text-ink/80">{title}</h3>
        {note && <span className="text-[10.5px] leading-relaxed text-ink/30">{note}</span>}
      </div>
      {children}
    </section>
  );
}

export default function SynastryView({ result, onReset }: {
  result: SynastryResult;
  onReset: () => void;
}) {
  const { a, b } = result.parties;
  const bazi = result.bazi;
  const astro = result.astro;
  const ziwei = result.ziwei;

  return (
    <div className="space-y-10 py-12">
      <header className="flex flex-wrap items-baseline justify-between gap-x-8 gap-y-3">
        <div>
          <h2 className="font-serif text-[1.9rem] tracking-[0.14em]">
            <span className="text-[#8f241c]">{a.label}</span>
            <span className="mx-3 text-[1.1rem] text-ink/25">×</span>
            {b.label}
          </h2>
          <p className="mt-2 text-[11px] tracking-[0.14em] text-ink/35">
            {a.birth.year}.{String(a.birth.month).padStart(2, "0")}.{String(a.birth.day).padStart(2, "0")}
            {a.place ? ` · ${a.place}` : ""} ／{" "}
            {b.birth.year}.{String(b.birth.month).padStart(2, "0")}.{String(b.birth.day).padStart(2, "0")}
            {b.place ? ` · ${b.place}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-baseline gap-x-4 text-[11px] tracking-[0.16em] text-ink/40">
          {result.systems_computed.map((system) => (
            <span key={system} className="border-b border-ink/20 pb-0.5">
              {{ bazi: "八字", astro: "星盘", ziwei: "紫微" }[system] ?? system}
            </span>
          ))}
          <button onClick={onReset} className="text-[#8f241c]/80 hover:text-[#8f241c]">再算一对</button>
        </div>
      </header>

      {/* 先声明不给什么。这个块不许折叠也不许灰掉：它是这一页最容易被跳过、
          又最影响理解的一句（用户会一路往下找那个分数）。 */}
      <div className="border-l-2 border-[#8f241c]/60 bg-[#8f241c]/[0.04] px-5 py-4">
        <p className="text-[12.5px] leading-[1.9] text-ink/75">
          这里没有匹配度。{result.score_absent_reason}
        </p>
        <p className="mt-1.5 text-[11px] leading-[1.9] text-ink/40">
          下面每一行都是两人盘交叉算出来的；口径版本{" "}
          <span className="num">{result.ruleset.engine}@{result.ruleset.engine_version}</span>。
        </p>
        <details className="mt-2">
          <summary className="cursor-pointer text-[11px] tracking-[0.16em] text-ink/40 hover:text-[#8f241c]">
            这份合盘不做什么（{result.absent.length} 项）
          </summary>
          <ul className="mt-2 space-y-1 pl-4 text-[11.5px] leading-relaxed text-ink/50">
            {result.absent.map((item) => <li key={item} className="list-disc">{item}</li>)}
          </ul>
        </details>
      </div>

      <SynastryReading a={slotsOf(a)} b={slotsOf(b)} labels={[a.label, b.label]} />

      {result.unavailable.length > 0 && (
        <div className="border-l-2 border-ink/20 px-5 py-3">
          <p className="text-[11px] tracking-[0.16em] text-ink/40">有体系没算</p>
          <ul className="mt-2 space-y-1 text-[12px] leading-relaxed text-ink/60">
            {result.unavailable.map((item) => (
              <li key={item.system}>
                {{ bazi: "八字", astro: "星盘", ziwei: "紫微" }[item.system] ?? item.system}：{item.reason}
              </li>
            ))}
          </ul>
        </div>
      )}

      {result.warnings.length > 0 && (
        <ul className="space-y-1 text-[12px] leading-relaxed text-ink/55">
          {result.warnings.map((item) => <li key={item} className="border-b rule pb-2">{item}</li>)}
        </ul>
      )}

      {/* ── 差异表：整页的主干，先给这个，再给分体系的明细 ── */}
      <Section title="差异表" note="同一维度上两个人各是什么">
        <table className="w-full border-collapse text-[12.5px]">
          <thead>
            <tr className="text-left text-[10.5px] tracking-[0.18em] text-ink/35">
              <th className="w-[15%] border-b rule pb-2 font-normal">维度</th>
              <th className="w-[24%] border-b rule pb-2 font-normal">{a.label}</th>
              <th className="w-[24%] border-b rule pb-2 font-normal">{b.label}</th>
              <th className="border-b rule pb-2 font-normal">说明</th>
            </tr>
          </thead>
          <tbody>
            {result.differences.map((row) => (
              <tr key={row.dimension} className="align-baseline">
                <td className="border-b rule py-2.5 text-ink/45">{row.dimension}</td>
                <td className="border-b rule py-2.5 pr-4 text-ink/80">{String(row.a)}</td>
                <td className="border-b rule py-2.5 pr-4 text-ink/80">{String(row.b)}</td>
                <td className="border-b rule py-2.5 text-[11.5px] leading-relaxed text-ink/50">
                  {row.note}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      {bazi && (
        <Section title="八字" note={bazi.wuxing.basis}>
          <div className="grid gap-x-10 gap-y-6 sm:grid-cols-2">
            <div className="space-y-2">
              <p className="text-[11px] tracking-[0.18em] text-ink/35">日主</p>
              <p className="text-[14px] text-ink/80">
                {bazi.day_master.a.day_gan}（{bazi.day_master.a.day_wuxing}
                {bazi.day_master.a.verdict ? ` · ${bazi.day_master.a.verdict}` : ""}）
                <span className="mx-2 text-ink/25">×</span>
                {bazi.day_master.b.day_gan}（{bazi.day_master.b.day_wuxing}
                {bazi.day_master.b.verdict ? ` · ${bazi.day_master.b.verdict}` : ""}）
              </p>
              <p className="text-[12.5px] text-[#8f241c]/85">
                {bazi.day_master.relation?.label ?? "五行缺失，未判"}
              </p>
            </div>
            <div className="space-y-3">
              <div>
                <p className="mb-1.5 text-[11px] tracking-[0.18em] text-ink/35">
                  日支 {bazi.day_branch.a} × {bazi.day_branch.b}
                </p>
                <Relations rows={bazi.day_branch.relations} />
              </div>
              <div>
                <p className="mb-1.5 text-[11px] tracking-[0.18em] text-ink/35">
                  年支 {bazi.year_branch.a} × {bazi.year_branch.b}
                </p>
                <Relations rows={bazi.year_branch.relations} />
              </div>
            </div>
          </div>

          <div className="mt-6 grid gap-x-10 gap-y-4 sm:grid-cols-2">
            <div>
              <p className="mb-1.5 text-[11px] tracking-[0.18em] text-ink/35">喜用重叠</p>
              <p className="text-[12.5px] leading-relaxed text-ink/70">
                共同喜用：
                <span className="text-ink/85">{bazi.yongshen.shared_favorable.join("、") || "无"}</span>
              </p>
              {(bazi.yongshen.a_needs_what_b_avoids.length > 0
                || bazi.yongshen.b_needs_what_a_avoids.length > 0) && (
                <p className="mt-1 text-[11.5px] leading-relaxed text-ink/45">
                  {bazi.yongshen.a_needs_what_b_avoids.length > 0 && (
                    <>{a.label}所需正是{b.label}所忌：{bazi.yongshen.a_needs_what_b_avoids.join("、")}　</>
                  )}
                  {bazi.yongshen.b_needs_what_a_avoids.length > 0 && (
                    <>{b.label}所需正是{a.label}所忌：{bazi.yongshen.b_needs_what_a_avoids.join("、")}</>
                  )}
                </p>
              )}
            </div>
            <div>
              <p className="mb-1.5 text-[11px] tracking-[0.18em] text-ink/35">
                五行分布差（{a.label} − {b.label}，加权值）
              </p>
              <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 text-[12px]">
                {Object.entries(bazi.wuxing.delta).map(([element, delta]) => (
                  <span key={element} className="text-ink/70">
                    {element}
                    <span className={`num ml-1 ${delta > 0 ? "text-[#8f241c]/80" : "text-ink/45"}`}>
                      {delta > 0 ? "+" : ""}{delta}
                    </span>
                  </span>
                ))}
              </div>
            </div>
          </div>
        </Section>
      )}

      {astro && (
        <Section title="星盘" note={astro.aspect_basis}>
          <div className="grid gap-x-10 gap-y-4 sm:grid-cols-2">
            {(["sun", "moon"] as const).map((key) => {
              const block = astro[key];
              const name = key === "sun" ? "太阳" : "月亮";
              return (
                <div key={key}>
                  <p className="mb-1.5 text-[11px] tracking-[0.18em] text-ink/35">{name}星座</p>
                  <p className="text-[13.5px] text-ink/80">
                    {block.a.sign}（{block.a.element}）
                    <span className="mx-2 text-ink/25">×</span>
                    {block.b.sign}（{block.b.element}）
                  </p>
                  <p className="mt-1 text-[11.5px] leading-relaxed text-ink/50">
                    {block.element_relation.text}
                    <span className="ml-1 text-ink/30">
                      〔{block.element_relation.code}｜{block.element_relation.disputed ? "传统口径，非计算结论" : ""}〕
                    </span>
                  </p>
                </div>
              );
            })}
          </div>

          <p className="mt-6 mb-2 text-[11px] tracking-[0.18em] text-ink/35">
            跨盘相位 {astro.cross_aspects_total} 条
            {Object.keys(astro.aspect_counts).length > 0 && (
              <span className="ml-2 text-ink/30">
                {Object.entries(astro.aspect_counts).map(([k, v]) => `${k} ${v}`).join(" · ")}
              </span>
            )}
          </p>
          {astro.cross_aspects.length === 0 ? (
            <p className="text-[12.5px] text-ink/35">没有相位落进容许度</p>
          ) : (
            <table className="w-full border-collapse text-[12px]">
              <tbody>
                {astro.cross_aspects.slice(0, 14).map((row) => (
                  <tr key={`${row.a_planet}-${row.b_planet}-${row.type}`}>
                    <td className="border-b rule py-1.5 text-ink/75">
                      {a.label} {row.a_planet}（{row.a_sign}）
                    </td>
                    <td className="border-b rule py-1.5 text-[#8f241c]/80">
                      {row.type}
                    </td>
                    <td className="border-b rule py-1.5 text-ink/75">
                      {b.label} {row.b_planet}（{row.b_sign}）
                    </td>
                    <td className="border-b rule py-1.5 text-right text-ink/45">
                      orb <span className="num">{row.orb}</span>｜
                      {row.family === "hard" ? "硬相位" : row.family === "soft" ? "软相位" : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {astro.cross_aspects.length > 14 && (
            <p className="mt-2 text-[11px] text-ink/30">
              只显示最紧的 14 条（共 {astro.cross_aspects_total} 条，按 orb 升序）。
            </p>
          )}
          <p className="mt-3 text-[11px] leading-relaxed text-ink/30">{astro.applying_note}</p>
        </Section>
      )}

      {ziwei && (
        <Section title="紫微" note={ziwei.basis}>
          <div className="grid gap-x-10 gap-y-6 sm:grid-cols-2">
            {(["a", "b"] as const).map((side) => (
              <div key={side} className="space-y-2">
                <p className="text-[11px] tracking-[0.18em] text-ink/35">
                  {result.parties[side].label}
                </p>
                <p className="text-[13px] text-ink/75">
                  命宫 {ziwei.soul[side].branch} · {ziwei.soul[side].major_stars.join("、") || "空宫"}
                </p>
                <p className="text-[13px] text-ink/75">
                  夫妻宫 {ziwei.spouse[side].branch} · {ziwei.spouse[side].major_stars.join("、") || "空宫"}
                </p>
              </div>
            ))}
          </div>

          <div className="mt-6 space-y-3">
            {ziwei.spouse_vs_soul.map((row) => (
              <div key={row.pair} className="border-b rule pb-3">
                <p className="text-[11px] tracking-[0.16em] text-ink/35">{row.pair}</p>
                <p className="mt-1 text-[12.5px] text-ink/70">
                  {row.a_branch} × {row.b_branch}：
                  <span className="ml-2"><Relations rows={row.branch_relations} /></span>
                </p>
                {row.shared_major_stars.length > 0 && (
                  <p className="mt-1 text-[11.5px] text-ink/45">
                    同主星：{row.shared_major_stars.join("、")}
                  </p>
                )}
              </div>
            ))}
          </div>

          {ziwei.mutagens.length > 0 && (
            <div className="mt-4 space-y-1">
              {ziwei.mutagens.map((item) => (
                <p key={`${item.side}-${item.star}-${item.mutagen}`}
                   className="text-[12px] leading-relaxed text-ink/55">
                  {item.text}
                </p>
              ))}
            </div>
          )}
        </Section>
      )}

      <footer className="border-t rule pt-6">
        <p className="text-[11px] leading-[1.95] text-ink/35">
          {result.ruleset.scope}
        </p>
        <p className="mt-1 text-[11px] leading-[1.95] text-ink/35">
          {result.ruleset.reproduce}
        </p>
        <p className="mt-1 text-[11px] leading-[1.95] text-ink/30">
          口径说明见 docs/35-合盘.md；同一对出生数据重算，结果逐字节相同。
        </p>
      </footer>
    </div>
  );
}