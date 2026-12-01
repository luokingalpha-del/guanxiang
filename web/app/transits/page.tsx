"use client";

/**
 * 行运位置层（P3-A）：`/transits`。
 *
 * 这一页存在的理由是"算好了但读者读不到"：`engine/astro/transits.py` 早已能给出
 * 五颗慢行星的位置、与本命点的相位、落本命第几宫，但能力账本里 `surfaces=()`，
 * 也就是说没有任何界面承接它。现在补上，并且**界面自己把边界说清**——
 * 这是位置层，不是"今年会发生什么"。
 *
 * 版面顺序是刻意的，三块不能换位：
 * ① 先声明"只答位置、不预测事件"（读者带着"我今年怎么样"的预期进来，
 *    等结果出来再解释就晚了）；
 * ② 再把后端 `ruleset.not_computed` 全条摊开（不折叠、不缩写成"暂不支持"）；
 * ③ 最后才是数字。数字是被上面两条框住的东西，不是这一页的主张。
 *
 * 数据全部来自 `POST /api/astro/transits`：前端不复制口径、不算相位、不猜方向。
 */

import { useMemo, useState } from "react";

import { BirthFields } from "@/components/Entries";
import { birthEmpty, birthReady, birthSlots, type BirthFieldsValue } from "@/lib/birth";
import {
  TZ_SOURCE_LABEL,
  UNKNOWN_PHASE_NOTE,
  degText,
  offsetText,
  phaseText,
  postTransits,
  sortAspects,
  type AspectSort,
  type TransitAspect,
  type TransitPayload,
  type TransitPlanet,
  type TransitTarget,
} from "@/lib/transits";

/** 行运时刻的说明：与"出生时刻"分开写，免得读者以为它参与排本命盘。 */
const WHEN_HINT =
  "留空＝此刻。填了就从那一刻算（按当地民用时解释）。慢行星一天最多走 0.08°，"
  + "差一天几乎不改变位置，改变的是相位还在不在容许度里。";

const OFFSET_HINT =
  "只在上面填了行运时刻时生效：它解释的是那串钟表时间。例如北京时间 480。"
  + "留空则由引擎按出生地推断——推断不出来会退回出生时的偏移，并给出一条警告。";

export default function TransitsPage() {
  const [birth, setBirth] = useState<BirthFieldsValue>(birthEmpty);
  const [when, setWhen] = useState("");
  const [offset, setOffset] = useState("");
  const [data, setData] = useState<TransitPayload | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sortBy, setSortBy] = useState<AspectSort>("orb");
  const [descending, setDescending] = useState(false);

  const offsetRaw = offset.trim();
  const offsetBad = offsetRaw !== "" && !/^-?\d{1,4}$/.test(offsetRaw);
  const ready = birthReady(birth) && !offsetBad && !busy;

  const aspects = useMemo(
    () => (data ? sortAspects(data.aspects, sortBy, descending) : []),
    [data, sortBy, descending],
  );

  const run = async () => {
    setBusy(true);
    setError("");
    try {
      const typedWhen = when.trim();
      // 偏移只随时刻一起发：没有时刻就没有"哪一串钟表时间"要解释（与后端同一条语义）。
      const payload = await postTransits({
        slots: birthSlots(birth),
        when: typedWhen || undefined,
        tz_offset_minutes: typedWhen && offsetRaw !== "" ? Number(offsetRaw) : undefined,
      });
      setData(payload);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto w-full max-w-[1180px] px-6 pb-24 pt-14 sm:px-10">
      <header className="border-b rule pb-10">
        <p className="label">行运行星 · 位置层</p>
        <h1 className="mt-4 font-serif text-[1.9rem] leading-[1.5] tracking-[0.04em] text-ink/85">
          这一页只答位置：谁在哪、跟谁成相、落第几宫
        </h1>
        <p className="mt-5 max-w-[62ch] text-[13.5px] leading-[2.05] text-ink/60">
          五颗慢行星（木星、土星、天王、海王、冥王）在某一刻的黄经与星座，
          它们与你本命盘上哪些点成了主要相位、容许度多少、在入相还是出相，以及落本命第几宫。
          这三件事都是天文量与几何量，能逐条回到星历与相位表核对。
        </p>
        <p className="mt-4 max-w-[62ch] text-[13.5px] leading-[2.05] text-[#8f241c]/85">
          它<span className="font-serif tracking-[0.06em]">不预测事件</span>：不判吉凶、
          不给发生时间、不预言会发生什么。同一个行运在不同生活里对应什么，是解读的事，
          而且必须回到现实信息去核对——所以这一页一个字都不朝那个方向写。
        </p>
        <p className="mt-4 max-w-[62ch] text-[12.5px] leading-[1.95] text-ink/40">
          下面的完整边界清单——「这一层不算什么」——由后端{" "}
          <code className="text-ink/55">ruleset.not_computed</code> 原样给出，
          前端不复制、不改写，也不折叠。
        </p>
      </header>

      <section className="mt-12">
        <div className="flex flex-wrap items-baseline justify-between gap-3 border-b rule pb-3">
          <h2 className="font-serif text-[1.15rem] tracking-[0.06em] text-ink/80">
            本命盘与行运时刻
          </h2>
          <span className="text-[11px] tracking-[0.12em] text-ink/35">
            行运要挂在一张排好的本命盘上
          </span>
        </div>

        <div className="mt-7 grid gap-x-10 gap-y-8 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
          <div>
            <BirthFields value={birth} onChange={setBirth} idSuffix="transits" />
          </div>

          <div className="grid gap-y-6">
            <label className="block">
              <span className="mb-2 block text-[12px] tracking-[0.16em] text-ink/50">
                行运时刻（可留空）
              </span>
              <span className="block border-b pb-2 transition-colors focus-within:border-[#8f241c]/50">
                <input
                  type="text"
                  value={when}
                  onChange={(e) => setWhen(e.target.value)}
                  placeholder="留空＝此刻，或 2026-03-01 12:00"
                  aria-label="行运时刻"
                  data-field="when"
                  className="w-full bg-transparent text-[15px] tabular-nums outline-none placeholder:text-ink/25"
                />
              </span>
              <span className="mt-2 block text-[11px] leading-[1.75] tracking-[0.04em] text-ink/35">
                {WHEN_HINT}
              </span>
            </label>

            <label className="block">
              <span className="mb-2 block text-[12px] tracking-[0.16em] text-ink/50">
                该时刻的 UTC 偏移（分钟，可留空）
              </span>
              <span className="block border-b pb-2 transition-colors focus-within:border-[#8f241c]/50">
                <input
                  type="text"
                  inputMode="numeric"
                  value={offset}
                  onChange={(e) => setOffset(e.target.value)}
                  placeholder="480"
                  aria-label="行运时刻的 UTC 偏移"
                  data-field="tz-offset"
                  className="w-full bg-transparent text-[15px] tabular-nums outline-none placeholder:text-ink/25"
                />
              </span>
              <span className="mt-2 block text-[11px] leading-[1.75] tracking-[0.04em] text-ink/35">
                {offsetBad ? (
                  <span className="text-[#8f241c]">偏移要写成整数分钟，例如 480、-300、0。</span>
                ) : (
                  OFFSET_HINT
                )}
              </span>
            </label>
          </div>
        </div>

        {error && (
          <p className="mt-7 border-l-2 border-[#8f241c] pl-4 text-[12.5px] leading-relaxed text-[#8f241c]"
             data-block="error">
            {error}
          </p>
        )}

        <div className="mt-8 lg:max-w-[420px]">
          <button
            type="button"
            disabled={!ready}
            onClick={run}
            className={`w-full py-3.5 text-[13px] tracking-[0.42em] text-[#f1e9d8] transition-all ${
              ready
                ? "bg-[#8f241c] hover:bg-[#7c1d16]"
                : "cursor-not-allowed bg-[#17150f]/10 text-[#17150f]/30"
            }`}
          >
            {busy ? "计 算 中" : "看 行 运"}
          </button>
          <p className="mt-3 text-[12px] leading-[1.9] tracking-[0.03em] text-ink/55">
            这一步<span className="text-ink/80">不调模型</span>：位置、相位、落宫都来自本地引擎，
            同输入同输出，可以重算到逐字节相同。
          </p>
        </div>
      </section>

      {!data && !busy && (
        <p className="mt-14 text-[13px] leading-[1.9] text-ink/40">
          还没有结果。填完出生信息（需要准确时刻与出生地）后点「看行运」——
          没有经纬度就没有上升点与宫位，行运的「落第几宫」也就无从谈起，所以这里不做省略版。
        </p>
      )}

      {data && (
        <>
          {/* ── ① 边界：不做的清单原样摊开，放在数字之前 ─────────────── */}
          <section className="mt-14" data-block="boundaries">
            <p className="label">这一层不算什么</p>
            <p className="mt-4 max-w-[62ch] text-[12.5px] leading-[1.95] text-ink/55">
              下面 {data.ruleset.not_computed.length} 条是后端{" "}
              <code className="text-ink/70">ruleset.not_computed</code> 的原样输出。
              它们不是免责声明，是这一层的<span className="text-ink/80">能力边界</span>：
              清单里没有的东西，这里一个都不会给你。
            </p>
            <ol className="mt-5 border-t rule">
              {data.ruleset.not_computed.map((item, index) => (
                <li
                  key={item}
                  className="grid grid-cols-[2.4rem_1fr] items-baseline gap-x-4 border-b rule py-3"
                >
                  <span className="num">{String(index + 1).padStart(2, "0")}</span>
                  <span className="text-[12.5px] leading-[1.9] text-ink/70" data-not-computed="">
                    {item}
                  </span>
                </li>
              ))}
            </ol>
          </section>

          {/* ── ② 时刻口径：这一张截面是按哪个时刻、哪个偏移算的 ─────── */}
          <section className="mt-12" data-block="moment">
            <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 border-b rule pb-3">
              <h2 className="font-serif text-[1.15rem] tracking-[0.06em] text-ink/80">
                这一张截面
              </h2>
              <span className="text-[11px] tracking-[0.12em] text-ink/35">
                时刻口径写在这里，不藏在括号里
              </span>
            </div>
            <div className="mt-5 grid gap-x-10 gap-y-2 text-[12.5px] leading-[1.95] text-ink/60 sm:grid-cols-2">
              <p>
                当地钟表时：
                <span className="ml-2 text-ink/85 tabular-nums">{data.when.local}</span>
              </p>
              <p>
                UT：
                <span className="ml-2 text-ink/85 tabular-nums">{data.when.utc}</span>
              </p>
              <p>
                偏移：
                <span className="ml-2 text-ink/85 tabular-nums">
                  {offsetText(data.when.tz_offset_minutes)}
                </span>
                <span className="ml-2 text-ink/40">
                  （{TZ_SOURCE_LABEL[data.when.tz_source]}）
                </span>
              </p>
              <p>
                本命盘：
                <span className="ml-2 text-ink/85">{data.natal.place ?? "（未收到地名）"}</span>
                <span className="ml-2 text-ink/40">
                  {data.natal.house_system ?? ""}
                  {data.natal.house_system_fallback
                    ? ` → ${data.natal.house_system_fallback}`
                    : ""}
                </span>
              </p>
            </div>
            {data.when.date_only && (
              <p className="mt-2 text-[11.5px] leading-[1.85] text-ink/45">
                你只给了日期：按当地正午 12:00 计算（慢行星一天最多走 0.08°，正午足以代表当日）。
              </p>
            )}
            {data.when.tz_source === "natal" && (
              <p className="mt-2 text-[11.5px] leading-[1.85] text-[#8f241c]/85">
                这一条要留意：行运时刻的偏移是
                <span className="font-serif">沿用出生时</span>
                的，不是按行运日期现算的（本命盘只留了地名与偏移分钟，没有可解析的时区名）。
                若那个地方在那天实行夏令时，实际偏移可能差 1 小时；要精确就在上面填偏移。
              </p>
            )}
          </section>

          {/* ── ③ warnings：朱框，单独一层，不许折叠 ────────────────── */}
          {data.warnings.length > 0 && (
            <section
              className="mt-10 border-l-2 border-[#8f241c] bg-[#8f241c]/[0.04] px-5 py-4"
              data-block="warnings"
            >
              <p className="text-[12px] tracking-[0.1em] text-[#8f241c]/85">
                这些不确定性要跟结果一起读（{data.warnings.length} 条）
              </p>
              <ul className="mt-3 space-y-2">
                {data.warnings.map((item) => (
                  <li key={item} className="text-[12px] leading-[1.9] text-ink/70" data-warning="">
                    {item}
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-[11px] leading-[1.85] text-ink/40">
                它们不是免责套话：每一条都指向这次计算里某个具体不牢的地方。
              </p>
            </section>
          )}

          {/* ── ④ 慢行星表 ─────────────────────────────────────────── */}
          <section className="mt-12" data-block="planets">
            <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 border-b rule pb-3">
              <h2 className="font-serif text-[1.15rem] tracking-[0.06em] text-ink/80">
                五颗慢行星的位置
              </h2>
              <span className="text-[11px] tracking-[0.12em] text-ink/35">
                {data.planets.length} 颗 · 落宫按本命盘的 12 个宫头
              </span>
            </div>
            <table className="mt-4 w-full border-collapse text-[12.5px]">
              <thead>
                <tr className="text-left text-[10.5px] tracking-[0.18em] text-ink/35">
                  <th className="w-[18%] border-b rule pb-2 font-normal">行运行星</th>
                  <th className="w-[14%] border-b rule pb-2 font-normal">星座</th>
                  <th className="w-[16%] border-b rule pb-2 font-normal">度数</th>
                  <th className="w-[16%] border-b rule pb-2 font-normal">落本命宫</th>
                  <th className="border-b rule pb-2 font-normal">顺逆 · 速度</th>
                </tr>
              </thead>
              <tbody>
                {data.planets.map((row: TransitPlanet) => (
                  <tr key={row.name} data-planet={row.name}>
                    <td className="border-b rule py-2.5 text-ink/85">{row.name}</td>
                    <td className="border-b rule py-2.5 text-ink/70">{row.sign}</td>
                    <td className="border-b rule py-2.5 tabular-nums text-ink/70">
                      {degText(row.deg_in_sign)}
                    </td>
                    <td className="border-b rule py-2.5 text-ink/70">第 {row.house} 宫</td>
                    <td className="border-b rule py-2.5 text-ink/50">
                      {row.retrograde ? "逆行" : "顺行"}
                      <span className="ml-2 tabular-nums text-ink/35">
                        {row.speed.toFixed(4)}°/日
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          {/* ── ⑤ 相位表（可按容许度排序）────────────────────────────── */}
          <section className="mt-12" data-block="aspects">
            <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-3 border-b rule pb-3">
              <h2 className="font-serif text-[1.15rem] tracking-[0.06em] text-ink/80">
                行运相位
              </h2>
              <span className="flex flex-wrap items-baseline gap-x-4 gap-y-2 text-[11px] tracking-[0.12em]">
                <span className="text-ink/30">排序</span>
                {([
                  ["orb", "容许度"],
                  ["transit", "行运星"],
                ] as const).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setSortBy(key)}
                    data-sort={key}
                    className={`border-b pb-0.5 transition-colors ${
                      sortBy === key
                        ? "border-[#8f241c] text-[#8f241c]"
                        : "border-transparent text-ink/40 hover:text-ink/80"
                    }`}
                  >
                    {label}
                  </button>
                ))}
                {sortBy === "orb" && (
                  <button
                    type="button"
                    onClick={() => setDescending(!descending)}
                    data-sort-dir={descending ? "desc" : "asc"}
                    className="border-b border-ink/20 pb-0.5 text-ink/45 transition-colors hover:text-[#8f241c]"
                  >
                    {descending ? "松 → 紧" : "紧 → 松"}
                  </button>
                )}
              </span>
            </div>

            {aspects.length === 0 ? (
              <p className="mt-4 text-[12.5px] leading-[1.9] text-ink/40">
                这个时刻没有任何行运相位落进容许度。空表就是空表——不补"弱相位"来凑数。
              </p>
            ) : (
              <table className="mt-4 w-full border-collapse text-[12.5px]">
                <thead>
                  <tr className="text-left text-[10.5px] tracking-[0.18em] text-ink/35">
                    <th className="w-[16%] border-b rule pb-2 font-normal">行运星</th>
                    <th className="w-[12%] border-b rule pb-2 font-normal">相位</th>
                    <th className="w-[16%] border-b rule pb-2 font-normal">本命点</th>
                    <th className="w-[14%] border-b rule pb-2 font-normal">容许度</th>
                    <th className="w-[14%] border-b rule pb-2 font-normal">分离度</th>
                    <th className="border-b rule pb-2 font-normal">入相 / 出相</th>
                  </tr>
                </thead>
                <tbody>
                  {aspects.map((row: TransitAspect) => (
                    <tr key={`${row.transit}-${row.natal}-${row.type}`} data-aspect="">
                      <td className="border-b rule py-2.5 text-ink/85">{row.transit}</td>
                      <td className="border-b rule py-2.5 text-[#8f241c]/85">{row.type}</td>
                      <td className="border-b rule py-2.5 text-ink/70">
                        {row.natal}
                        <span className="ml-1.5 text-[10.5px] text-ink/30">
                          {row.natal_kind === "angle" ? "轴" : row.natal_kind === "node" ? "交点" : ""}
                        </span>
                      </td>
                      <td className="border-b rule py-2.5 tabular-nums text-ink/70">
                        {row.orb.toFixed(2)}°
                        <span className="ml-1 text-[10.5px] text-ink/30">
                          / {row.orb_limit.toFixed(1)}°
                        </span>
                      </td>
                      <td className="border-b rule py-2.5 tabular-nums text-ink/50">
                        {row.separation.toFixed(2)}°
                      </td>
                      <td className="border-b rule py-2.5" data-phase={row.phase}>
                        {row.phase === "unknown" ? (
                          <span className="border border-ink/25 px-1.5 py-0.5 text-[10.5px] tracking-[0.08em] text-ink/45">
                            {phaseText(row)}
                          </span>
                        ) : (
                          <span className={row.phase === "入相" ? "text-[#8f241c]/85" : "text-ink/55"}>
                            {phaseText(row)}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            <p className="mt-3 text-[11px] leading-[1.85] text-ink/40">
              {UNKNOWN_PHASE_NOTE}
              <span className="ml-1 text-ink/30">（依据见下表 ruleset.phase_basis）</span>
            </p>
          </section>

          {/* ── ⑥ 本命关键点：相位表里的"本命点"各在哪 ───────────────── */}
          <section className="mt-12" data-block="targets">
            <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 border-b rule pb-3">
              <h2 className="font-serif text-[1.15rem] tracking-[0.06em] text-ink/80">
                本命关键点
              </h2>
              <span className="text-[11px] tracking-[0.12em] text-ink/35">
                {data.targets.length} 个 · 十行星 + 北交点 + 上升/天顶
              </span>
            </div>
            <table className="mt-4 w-full border-collapse text-[12.5px]">
              <thead>
                <tr className="text-left text-[10.5px] tracking-[0.18em] text-ink/35">
                  <th className="w-[22%] border-b rule pb-2 font-normal">本命点</th>
                  <th className="w-[16%] border-b rule pb-2 font-normal">星座</th>
                  <th className="w-[16%] border-b rule pb-2 font-normal">度数</th>
                  <th className="border-b rule pb-2 font-normal">本命宫</th>
                </tr>
              </thead>
              <tbody>
                {data.targets.map((row: TransitTarget) => (
                  <tr key={row.name} data-target={row.name}>
                    <td className="border-b rule py-2 text-ink/80">
                      {row.name}
                      {row.kind === "angle" && (
                        <span className="ml-1.5 text-[10.5px] text-ink/30">轴点</span>
                      )}
                      {row.kind === "node" && (
                        <span className="ml-1.5 text-[10.5px] text-ink/30">交点</span>
                      )}
                    </td>
                    <td className="border-b rule py-2 text-ink/65">{row.sign}</td>
                    <td className="border-b rule py-2 tabular-nums text-ink/65">
                      {degText(row.deg_in_sign)}
                    </td>
                    <td className="border-b rule py-2 text-ink/65">
                      {row.house === null ? "—" : `第 ${row.house} 宫`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          {/* ── ⑦ 口径：15 个键原样摊开，行家能逐键对 ───────────────── */}
          <section className="mt-12" data-block="ruleset">
            <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 border-b rule pb-3">
              <h2 className="font-serif text-[1.15rem] tracking-[0.06em] text-ink/80">
                口径（ruleset）
              </h2>
              <span className="text-[11px] tracking-[0.12em] text-ink/35">
                {Object.keys(data.ruleset).length} 键 · 后端原样透出
              </span>
            </div>
            <dl className="mt-4 border-t rule">
              {Object.entries(data.ruleset).map(([key, value]) => (
                <div
                  key={key}
                  className="grid gap-y-1 border-b rule py-3 sm:grid-cols-[180px_1fr] sm:gap-x-6"
                >
                  <dt className="text-[11px] tracking-[0.08em] text-ink/40">
                    <code>{key}</code>
                  </dt>
                  <dd className="text-[12px] leading-[1.9] text-ink/65" data-ruleset-key={key}>
                    {rulesetValue(value)}
                  </dd>
                </div>
              ))}
            </dl>
          </section>

          {/* ── ⑧ 引擎自己的 note：与页首两句同源，防止页面文案漂走 ───── */}
          <section className="mt-12 border-l-2 border-ink/20 px-5 py-3" data-block="note">
            <p className="text-[11px] tracking-[0.14em] text-ink/40">引擎对这一层的自述</p>
            <p className="mt-2 text-[12px] leading-[1.95] text-ink/60">{data.note}</p>
            <p className="mt-2 text-[11px] leading-[1.85] text-ink/30">
              引擎版本 {data.ruleset.engine}@{data.ruleset.engine_version} ·
              星历 {data.ruleset.ephemeris}（{data.ruleset.backend}）·
              {data.ruleset.reproduce}
            </p>
          </section>
        </>
      )}

      <footer className="mt-16 border-t rule pt-6">
        <p className="text-[11.5px] leading-[1.95] text-ink/35">
          这一页只承接位置层。行运的<span className="text-ink/55">事件层</span>
          （"这段时间会发生什么"）在能力账本里是明确不做：
          行运与事件之间没有可核对的映射，写出来就是把解读伪装成推算。
        </p>
        <a
          href="/"
          className="mt-5 inline-block border-b border-ink/20 pb-px text-[11.5px] tracking-[0.14em] text-ink/50 hover:text-[#8f241c]"
        >
          回到入口
        </a>
      </footer>
    </main>
  );
}

/** ruleset 的值可能是字符串、数组或 `{相位名: 容许度}`，三种都要能读。 */
function rulesetValue(value: string | number | string[] | Record<string, number>): string {
  if (Array.isArray(value)) return value.join("；");
  if (typeof value === "object" && value !== null) {
    return Object.entries(value)
      .map(([label, orb]) => `${label} ${orb}°`)
      .join("　");
  }
  return String(value);
}
