"use client";

import type { GuaSubject } from "@/lib/reading";

/**
 * 起卦声明卡：**先核对"这一卦是按什么起的"**，再读结论。
 *
 * 它是 `SubjectCard`（出生信息确认卡）的兄弟，不是它的扩展：字段完全不同，
 * 混在一张卡上「起卦时间」会和「出生时间」互相冒充。两件事必须分开写在卡上：
 * 1. 起卦方式（时间卦/数字卦/摇卦）——摇卦其实不是梅花本门的起卦法；
 * 2. 解读体系（梅花体用）——只用梅花术语，不谈六亲六神世应。
 * 这两句由 `declaration` 原样给出，界面**照抄**，不自己改写、不自己概括。
 * 注意本卡的 `system` 字段是判别位（恒 `"gua"`），体系名在 `label`——
 * 两者都由后端从 `record.declaration` 取出，前端不另存一份。
 *
 * 其次是这一卦的**条件与缺口**：起卦时间、地点是否解析到、真太阳时校正了多少、
 * 农历取数、原始输入，以及 `uncertain` 逐条。最后一项最重要——
 * 它是「这一项不确定」的唯一出口，有就必须显示，而且要显眼。
 */
export default function GuaSubjectCard({ data }: { data: GuaSubject }) {
  const when = data.when ?? {};
  const place = data.place ?? {};
  const solar = data.true_solar ?? {};
  const lunar = data.lunar ?? {};
  const uncertain = data.uncertain ?? [];
  // 原文版本问题（断句/异文/来源单一）单列：它不降低这张卦的可信度，
  // 只说明我们引的那份文本不够硬。混进红色"这一项不确定"框会误导读者。
  const textual = data.textual ?? [];
  const warnings = data.warnings ?? [];
  const texts = data.texts;
  const rawInputs = rawRows(data.raw);

  const tzText = typeof when.tz_offset_minutes === "number"
    ? `UTC${when.tz_offset_minutes >= 0 ? "+" : "−"}`
      + `${String(Math.floor(Math.abs(when.tz_offset_minutes) / 60)).padStart(2, "0")}:`
      + `${String(Math.abs(when.tz_offset_minutes) % 60).padStart(2, "0")}`
    : "";
  const coords = typeof place.latitude === "number" && typeof place.longitude === "number"
    ? `${place.latitude.toFixed(2)}, ${place.longitude.toFixed(2)}`
    : "";

  return (
    <section className="rise mt-10 rounded-sm border border-ink/12 bg-white/40 px-5 py-4">
      {/* 体系与起卦方式：原文照抄，改写就等于替用户决定了按哪套读 */}
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1.5">
        <span className="text-[11.5px] tracking-[0.14em] text-ink/40">按这个起卦</span>
        <span className="font-serif text-[14px] tracking-[0.06em] text-ink/85">
          {data.label ?? "—"}
        </span>
        <span className="text-[11.5px] text-ink/30">·</span>
        <span className="text-[13px] text-ink/80">{data.method ?? "—"}</span>
      </div>
      {data.method_source && (
        <p className="mt-1.5 text-[12px] leading-[1.85] text-ink/55">{data.method_source}</p>
      )}
      {data.reading && (
        <p className="mt-1 text-[12px] leading-[1.85] text-ink/45">
          <span className="mr-1.5 text-ink/35">读法</span>
          {data.reading}
        </p>
      )}
      {data.note && (
        <p className="mt-1 text-[12px] leading-[1.85] text-[#8a6a2a]/85">{data.note}</p>
      )}

      {/* 起卦条件：一行一样，缺的写「—」，不拿别的字段顶替 */}
      <dl className="mt-3.5 grid gap-x-6 gap-y-1.5 border-t rule pt-3 text-[12px] leading-[1.8] sm:grid-cols-2">
        <Row label="起卦时间">
          {when.civil ?? "—"}
          {tzText && <span className="ml-1.5 text-ink/35">{tzText}</span>}
          {when.dst && <span className="ml-1.5 text-[#8a6a2a]">含夏令时</span>}
        </Row>
        <Row label="起卦地点">
          {place.resolved === false ? (
            <span className="text-[#8f241c]/85">
              {place.typed || "（未填）"}：{place.reason ?? "查不到可用坐标"}
            </span>
          ) : (
            <>
              {place.label || place.typed || "—"}
              {coords && <span className="ml-1.5 text-ink/35">{coords}</span>}
              {place.approximate && <span className="ml-1.5 text-[#8a6a2a]">按上级驻地估算</span>}
            </>
          )}
        </Row>
        <Row label="真太阳时">
          {solar.applied ? (
            <>
              {solar.corrected ?? "—"}
              {typeof solar.total_correction_minutes === "number" && (
                <span className="ml-1.5 text-ink/35">
                  {solar.total_correction_minutes > 0 ? "+" : ""}
                  {solar.total_correction_minutes.toFixed(1)} 分钟
                </span>
              )}
            </>
          ) : (
            <span className="text-[#8f241c]/85">未校正：{solar.reason ?? "—"}</span>
          )}
        </Row>
        <Row label="农历取数">
          {lunar.date_label ?? "—"}
          {lunar.hour_branch && (
            <span className="ml-1.5 text-ink/60">
              {lunar.hour_branch}时
              {lunar.hour_from && <span className="text-ink/35">（{lunar.hour_from}）</span>}
            </span>
          )}
          {lunar.solar_term?.name && (
            <span className="ml-1.5 text-ink/35">
              近节气 {lunar.solar_term.name}
              {typeof lunar.solar_term.minutes === "number"
                && `（相差 ${lunar.solar_term.minutes.toFixed(0)} 分钟）`}
            </span>
          )}
        </Row>
      </dl>

      {/* 地点没解析出来 → 后果那句话必须显示：用户以为校正过了，其实没有 */}
      {place.resolved === false && place.consequence && (
        <p className="mt-2.5 border-l-2 border-[#8f241c]/45 pl-3 text-[11.5px] leading-[1.9] text-[#8f241c]/85">
          {place.consequence}
        </p>
      )}

      {solar.applied && solar.accuracy_note && (
        <p className="mt-2 text-[11px] leading-[1.8] text-ink/40">{solar.accuracy_note}</p>
      )}

      {/* 原始输入：数字卦的报数 / 摇卦的六次记录 / 时间卦的四个取数。
          键名由引擎给（`record.raw`），这里只翻成人话，不改值 */}
      {rawInputs.length > 0 && (
        <div className="mt-3 flex flex-wrap items-baseline gap-x-5 gap-y-1.5 border-t rule pt-3">
          <span className="text-[11px] tracking-[0.14em] text-ink/40">原始输入</span>
          {rawInputs.map((row) => (
            <span key={row.label} className="text-[12px] text-ink/65">
              <span className="mr-1.5 text-ink/35">{row.label}</span>
              {row.value}
            </span>
          ))}
        </div>
      )}

      {/* 《周易》原文：默认折叠（读者先要生活语言），但原文与来源必须能被看到 */}
      {texts?.available && (
        <details className="mt-3 border-t rule pt-3">
          <summary className="cursor-pointer text-[11.5px] tracking-[0.1em] text-[#8f241c]/70 outline-none hover:text-[#8f241c]">
            卦辞原文与来源
          </summary>
          <div className="mt-2.5 space-y-2">
            {texts.guaci && (
              <p className="font-serif text-[13px] leading-[1.95] text-ink/80">
                <span className="mr-2 text-[11px] tracking-[0.1em] text-ink/35">卦辞</span>
                {texts.guaci}
              </p>
            )}
            {(texts.yaoci ?? []).map((item, index) => (
              <p key={`${item.position ?? index}-${index}`}
                 className="font-serif text-[13px] leading-[1.95] text-ink/80">
                <span className="mr-2 text-[11px] tracking-[0.1em] text-ink/35">
                  第 {item.position ?? "—"} 爻
                </span>
                {item.text ?? "—"}
              </p>
            ))}
            {texts.status === "disputed" && (texts.disputed?.length ?? 0) > 0 && (
              <div className="border-l-2 border-[#8f241c]/45 pl-3">
                <p className="text-[11.5px] leading-[1.85] text-[#8f241c]/85">
                  这卦的字句各本略有出入，这里照来源未改：
                </p>
                <ul className="mt-1 space-y-1">
                  {(texts.disputed ?? []).map((item, index) => (
                    <li key={index} className="text-[11.5px] leading-[1.85] text-ink/55">
                      · {item}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {(texts.source || texts.note) && (
              <p className="text-[10.5px] leading-[1.8] text-ink/35">
                {[texts.source, texts.fetched && `抓取于 ${texts.fetched}`, texts.note]
                  .filter(Boolean).join(" · ")}
              </p>
            )}
          </div>
        </details>
      )}

      {/* 不确定项：这一项的出口。有就显眼，没有就不占位 */}
      {uncertain.length > 0 && (
        <div className="mt-3.5 border-l-[3px] border-[#8f241c] bg-[#8f241c]/[0.04] px-4 py-3">
          <p className="text-[11px] tracking-[0.14em] text-[#8f241c]">这一项不确定</p>
          <ul className="mt-1.5 space-y-1">
            {uncertain.map((item, index) => (
              <li key={index} className="flex gap-2 text-[12px] leading-[1.9] text-ink/75">
                <span className="text-[#8f241c]/60">·</span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {textual.length > 0 && (
        <div className="mt-3 border-l-[3px] border-ink/20 px-4 py-2.5">
          <p className="text-[11px] tracking-[0.14em] text-ink/45">原文版本说明</p>
          <ul className="mt-1 space-y-1">
            {textual.map((item, index) => (
              <li key={index} className="flex gap-2 text-[11.5px] leading-[1.9] text-ink/55">
                <span className="text-ink/25">·</span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {warnings.length > 0 && (
        <ul className="mt-2.5 space-y-1">
          {warnings.map((item, index) => (
            <li key={index} className="flex gap-2 text-[11.5px] leading-[1.9] text-[#8a6a2a]/85">
              <span className="text-[#8a6a2a]/50">·</span>
              <span>{item}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-wrap items-baseline gap-x-2">
      <dt className="shrink-0 text-[11px] tracking-[0.1em] text-ink/35">{label}</dt>
      <dd className="min-w-0 flex-1 text-ink/75">{children}</dd>
    </div>
  );
}

/** `raw` 的键是引擎给的（`record._raw()`）：只把常见键翻成中文，取值原样。 */
const RAW_LABEL: Record<string, string> = {
  numbers: "报数",
  throws: "摇卦记录",
  lunar_month: "农历月",
  lunar_day: "农历日",
  year_branch_seq: "年支序",
  hour_branch_seq: "时支序",
};

function rawRows(raw?: Record<string, unknown>): { label: string; value: string }[] {
  if (!raw) return [];
  return Object.entries(raw)
    .map(([key, value]) => ({
      label: RAW_LABEL[key] ?? key,
      value: Array.isArray(value) ? value.join("、") : String(value ?? "—"),
    }))
    .filter((row) => row.value !== "");
}
