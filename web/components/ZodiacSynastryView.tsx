"use client";

import type { ZodiacResult } from "@/lib/synastry";

/**
 * 星座合盘结果页。
 *
 * 排版照生辰合盘那一页的三段：先说"这里没有匹配度"，再列能核对的事实，
 * 最后把"没算的那几项"摆出来。顺序不是审美问题——
 * 先说事实再谈边界，读者会把边界当成诚实；先谈边界，读者会当成免责。
 */
export default function ZodiacSynastryView({ result, onReset }: {
  result: ZodiacResult;
  onReset: () => void;
}) {
  const [a, b] = result.parties;

  return (
    <div className="space-y-12 pb-24">
      <header className="border-b rule pb-7">
        <button onClick={onReset}
                className="mb-5 block text-[11px] tracking-[0.2em] text-ink/35 transition-colors hover:text-[#8f241c]">
          ← 换一对
        </button>
        <p className="label">星座合盘</p>
        <h1 className="mt-3 font-serif text-[1.9rem] leading-[1.5] tracking-[0.1em]">
          {a.label} {a.sign}
          <span className="mx-4 text-[1.1rem] text-ink/30">×</span>
          {b.label} {b.sign}
        </h1>
        <p className="mt-3 text-[12px] leading-[1.9] tracking-[0.05em] text-ink/45">
          {result.distance.steps} 格 · 相距 {result.distance.separation}° ·{" "}
          <span className="text-[#8f241c]/80">{result.distance.aspect}</span>
          {"　"}元素 {result.element.relation}
          {"　"}形态 {result.modality.relation}
          {"　"}阴阳 {result.polarity.relation}
        </p>
      </header>

      {/* 这句必须放在最前，且不能折叠：页面标题里写着"合盘"两个字，
          用户带着"给我个结论"的预期进来，晚一步解释就已经被误读了 */}
      <section className="border-l-[3px] border-[#8f241c] bg-[#8f241c]/[0.03] px-5 py-4">
        <p className="text-[13px] leading-[2] tracking-[0.04em] text-ink/75">
          这里<span className="text-[#8f241c]">没有匹配度</span>，也没有&quot;合不合&quot;的结论。
        </p>
        <p className="mt-2 text-[11.5px] leading-[1.95] text-ink/50">
          {result.score_absent_reason}
        </p>
      </section>

      <section>
        <h2 className="mb-4 text-[13px] tracking-[0.26em] text-ink/80">两人各自的座</h2>
        <div className="grid gap-6 sm:grid-cols-2">
          {[a, b].map((party) => (
            <div key={party.label} className="border-t rule pt-4">
              <p className="text-[11px] tracking-[0.2em] text-ink/35">{party.label}</p>
              <p className="mt-1.5 font-serif text-[1.15rem] tracking-[0.1em]">
                {party.sign}
                <span className="ml-3 text-[11px] tracking-normal text-ink/40">{party.season}</span>
              </p>
              <p className="mt-2 text-[11.5px] leading-[1.9] text-ink/50">
                {party.element}象 · {party.modality} · {party.polarity} · 守护 {party.ruler}
              </p>
            </div>
          ))}
        </div>
      </section>

      <section>
        <h2 className="mb-4 text-[13px] tracking-[0.26em] text-ink/80">差异表</h2>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[38rem] border-collapse text-[12px]">
            <thead>
              <tr className="border-b rule text-left text-[10.5px] tracking-[0.18em] text-ink/40">
                <th className="py-2 pr-4 font-normal">项</th>
                <th className="py-2 pr-4 font-normal">{a.label}</th>
                <th className="py-2 pr-4 font-normal">{b.label}</th>
                <th className="py-2 pr-4 font-normal">关系</th>
                <th className="py-2 font-normal">说明</th>
              </tr>
            </thead>
            <tbody>
              {result.differences.map((row) => (
                <tr key={row.item} className="border-b rule align-top">
                  <td className="py-2.5 pr-4 text-ink/50">{row.item}</td>
                  <td className="py-2.5 pr-4 text-ink/85">{row.a_value}</td>
                  <td className="py-2.5 pr-4 text-ink/85">{row.b_value}</td>
                  <td className="py-2.5 pr-4 text-[#8f241c]/85">{row.relation}</td>
                  <td className="py-2.5 leading-[1.85] text-ink/50">{row.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-[10.5px] leading-[1.9] text-ink/35">
          元素依据：{result.element.basis}。相位按整格算（30° 一格），所以没有容许度。
        </p>
      </section>

      <section>
        <h2 className="mb-4 text-[13px] tracking-[0.26em] text-ink/80">这一页没算的</h2>
        <ul className="space-y-1.5">
          {result.ruleset.not_computed.map((item) => (
            <li key={item} className="border-l border-[#8a7442]/40 pl-3 text-[11.5px] leading-[1.9] text-ink/50">
              {item}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-[11px] leading-[1.9] text-ink/40">
          要算上面这些，走「生辰起盘」里的合盘：那一层有十颗行星、十二宫与跨盘相位。
        </p>
      </section>

      {result.warnings.length > 0 && (
        <section>
          <h2 className="mb-3 text-[13px] tracking-[0.26em] text-ink/80">边界</h2>
          {result.warnings.map((line) => (
            <p key={line} className="text-[11.5px] leading-[1.95] text-ink/45">{line}</p>
          ))}
        </section>
      )}

      <footer className="border-t rule pt-5 text-[10.5px] leading-[1.9] text-ink/30">
        <p>{result.ruleset.scope}</p>
        <p className="mt-1">
          口径 {result.ruleset.engine} v{result.ruleset.engine_version}　·　可复现：
          <code className="ml-1 text-ink/45">{result.ruleset.reproduce}</code>
        </p>
      </footer>
    </div>
  );
}