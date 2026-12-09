"use client";

import { MUTAGEN_FULL } from "@/lib/ziweiStyle";
import type { ZiweiFlying, ZiweiFlyingHua } from "@/lib/charttypes";

/**
 * 宫干飞化（飞星派图层）：默认折叠，展开才有内容。
 *
 * 为什么这块必须"难看一点"（默认收着、标题就写明是另一派、口径摆在数据前面）：
 * 飞化与生年四化共用同一批星曜位置，读者一眼扫到"廉贞忌在仆役"这种行，
 * 极容易把它当成三合派那套断语的补充。所以三件红线写在数据之前，不能藏：
 *   ① 这是飞星派图层，与生年四化是两套读法，不得混排；
 *   ② 自化只作几何标记，不判吉凶；
 *   ③ 大限那一层默认取「今日」虚岁，不锁定时随日期变。
 *
 * 数据全部来自 `api/viewmodel.py::_flying_view`（视图层只搬运引擎结果）。
 * 这里**不再算一遍**任何宫位或四化：算第二遍就是第二处真相。
 */
export default function FlyingSihua({
  flying,
  onEnable,
}: {
  /** 请求没带图层开关时是 undefined —— 不是"空数据"，而是"这次没要这一层" */
  flying?: ZiweiFlying | null;
  /** 解读页能重新取盘；报告页的盘是存下的快照，没有这个回调 */
  onEnable?: () => void;
}) {
  const enabled = Boolean(flying);
  return (
    <section
      data-flying-block
      data-flying-state={enabled ? "on" : "off"}
      className="mt-4 rounded-md border border-ink/12 bg-white p-3"
    >
      <details data-flying-details className="group">
        <summary className="flex cursor-pointer list-none flex-wrap items-baseline gap-x-2 text-muted transition-colors hover:text-ink/70">
          <span className="inline-block transition-transform group-open:rotate-90">›</span>
          <span className="label mb-0">宫干飞化</span>
          <span className="text-note text-muted">飞星派图层</span>
          <span className="rounded-[2px] border border-[#8a7442]/50 px-1 text-note leading-[14px] text-seal">
            可选图层
          </span>
          <span className="text-note text-muted">
            与生年四化是两套读法 · 默认收起
          </span>
        </summary>

        <div className="mt-2.5 space-y-2.5 border-t border-ink/10 pt-2.5">
          {flying ? (
            <>
              {/* 口径段固定排在数据之前：读者先知道这是哪一派，再看表。 */}
              <div className="space-y-1 text-note leading-[1.85] text-muted">
                <p data-flying-note="sect">
                  <span className="text-ink/70">派别　</span>
                  {flying.sect_note}
                </p>
                <p data-flying-note="self">
                  <span className="text-ink/70">自化　</span>
                  {flying.self_hua_note}
                </p>
                <p data-flying-note="decadal">
                  <span className="text-ink/70">大限　</span>
                  {flying.decadal_note}
                </p>
                <p data-flying-note="liunian">
                  <span className="text-ink/70">范围　</span>
                  {flying.liunian_note}
                </p>
              </div>

              <FlyingTable rows={flying.rows} />

              {flying.missing_stars.length > 0 && (
                <p className="text-note leading-relaxed text-seal">
                  这些四化星不在本盘星曜表里，落宫留空而不是猜一个：
                  {flying.missing_stars.join("；")}
                </p>
              )}

              <DecadalBlock decadal={flying.decadal} />

              <details className="text-note leading-relaxed text-muted">
                <summary className="cursor-pointer list-none text-muted hover:text-ink/70">
                  口径原文（ruleset）
                </summary>
                <dl className="mt-1 space-y-1 border-l border-ink/10 pl-2.5">
                  {Object.entries(flying.ruleset).map(([key, value]) => (
                    <div key={key}>
                      <dt className="font-mono text-note text-muted">{key}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
              </details>
            </>
          ) : (
            <p data-flying-off className="text-note leading-[1.9] text-muted">
              本次未启用该图层。
              <span className="text-muted">
                它是飞星派的宫干飞化，与三合派的生年四化分属两套读法，所以不默认计算。
              </span>
              {onEnable ? (
                <button
                  type="button"
                  onClick={onEnable}
                  className="ml-1.5 text-note tracking-[0.16em] text-seal underline-offset-4 hover:text-seal hover:underline"
                >
                  启用这一层（重新取盘）
                </button>
              ) : (
                <span className="text-muted">
                  报告里的盘是生成当时存下的快照，不重算，因此这里没有这一层。
                </span>
              )}
            </p>
          )}
        </div>
      </details>
    </section>
  );
}

/** 12 宫 × 禄权科忌：一行一宫，星名 + 落宫；自化只加一个小标签。 */
function FlyingTable({ rows }: { rows: ZiweiFlying["rows"] }) {
  return (
    <div className="-mx-1 overflow-x-auto">
      <table className="w-full min-w-[640px] border-collapse text-left text-note">
        <thead>
          <tr className="text-note tracking-[0.16em] text-muted">
            <th className="w-[104px] border-b border-ink/10 px-1 py-1 font-normal">起化宫</th>
            {(["禄", "权", "科", "忌"] as const).map((kind) => (
              <th key={kind} className="border-b border-ink/10 px-1 py-1 font-normal">
                <span className="p3-mutagen" data-kind={kind}>{kind}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.palace} data-flying-row className="align-top">
              <th scope="row" className="border-b border-ink/[0.07] px-1 py-1 text-left font-normal">
                <span className="text-ink/80">{row.palace}</span>
                <span className="ml-1 text-note tabular-nums text-muted">
                  {row.stem}
                  {row.branch}
                </span>
              </th>
              {row.hua.map((hua) => (
                <td key={hua.kind} className="border-b border-ink/[0.07] px-1 py-1">
                  <HuaCell hua={hua} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function HuaCell({ hua }: { hua: ZiweiFlyingHua }) {
  if (!hua.star) return <span className="text-muted">—</span>;
  return (
    <span className="flex flex-wrap items-baseline gap-x-1">
      <span className="text-ink/80">{hua.star}</span>
      <span className="text-note text-muted">
        {hua.palace ? `${hua.palace}${hua.branch ? `（${hua.branch}）` : ""}` : "未落宫"}
      </span>
      {hua.self_hua && (
        <span
          data-flying-self-hua
          title={`自化${MUTAGEN_FULL[hua.kind] ?? hua.kind}：所化之星落回起化本宫。只是位置标记，不判吉凶`}
          className="rounded-[2px] border border-ink/20 px-1 text-note leading-[13px] text-muted"
        >
          自化
        </span>
      )}
    </span>
  );
}

/** 大限那一层：必须先说清"按哪天、几岁算的"，否则换一天这份表就换了，无法复现。 */
function DecadalBlock({ decadal }: { decadal: ZiweiFlying["decadal"] }) {
  const basis = [
    decadal.target_date ? `目标日期 ${decadal.target_date}` : "",
    decadal.nominal_age !== null && decadal.nominal_age !== undefined
      ? `虚岁 ${decadal.nominal_age}` : "",
    decadal.range.length === 2 ? `大限 ${decadal.range[0]}–${decadal.range[1]}` : "",
  ].filter(Boolean);

  return (
    <div data-flying-decadal className="rounded-[3px] border border-ink/10 bg-[#fdfbf6] px-2 py-1.5">
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <span className="label mb-0">大限四化</span>
        <span className="text-note tabular-nums text-muted">{basis.join(" · ")}</span>
        {decadal.palace && (
          <span className="text-note text-ink/70">
            起限宫 {decadal.palace.palace} {decadal.palace.stem}
            {decadal.palace.branch}
          </span>
        )}
      </div>

      {decadal.hua.some((hua) => hua.star) ? (
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
          {decadal.hua.map((hua) => (
            <span
              key={hua.kind}
              className="inline-flex items-center gap-1 rounded-sm border border-ink/10 px-1.5 py-0.5 text-note text-ink/70"
            >
              <span className="p3-mutagen" data-kind={hua.kind}>
                {hua.kind}
              </span>
              {hua.star}
              <span className="text-muted">{hua.palace || "未落宫"}</span>
              {hua.self_hua && (
                <span data-flying-self-hua className="rounded-sm border border-ink/20 px-1 text-note text-muted">
                  自化
                </span>
              )}
            </span>
          ))}
        </div>
      ) : (
        <p className="mt-1.5 text-note leading-relaxed text-muted">
          {decadal.palace ? "这一限的宫干四化没有可显示的落宫。" : "本盘未排到该大限（起运前属童限），没有宫干可取。"}
        </p>
      )}

      {decadal.warnings.length > 0 && (
        <ul className="mt-1.5 space-y-0.5 text-note leading-relaxed text-seal">
          {decadal.warnings.map((text) => (
            <li key={text}>· {text}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
