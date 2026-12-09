"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import ConstellationArt from "@/components/ConstellationArt";
import LiveBazi, { useLivePreview } from "@/components/LiveBazi";
import { Plate } from "@/components/PageFrame";
import PlacePicker from "@/components/PlacePicker";
import { TarotBackArt } from "@/components/Watermarks";
import YaoLine from "@/components/YaoLine";
import { API_BASE, VERDICT_LABEL, fetchCarryover, type Carryover } from "@/lib/api";
import {
  birthEmpty, birthMissing, birthReady, birthSlots, parseBirthDate, withTime, withUnknownHour,
  type BirthFieldsValue,
} from "@/lib/birth";
import { clientId } from "@/lib/client";
import {
  GUA_METHODS, LINE_POSITIONS, THROW_OPTIONS, guaFormEmpty, guaMissing, guaMissingText,
  guaPayload, guaWhenText, nowStamp, tossValue, type GuaForm,
} from "@/lib/gua";
import {
  FOCUS_OPTIONS, FOCUS_LABEL, SPREAD_LABEL, TAROT_QUESTIONS_URL,
  type Focus, type GuaCast, type GuaRequest, type ReadingInput, type TarotQuestions, type TierOption,
} from "@/lib/reading";

type Tier = TierOption["value"];
type Paired<T> = [{ label: string; value: T }, { label: string; value: T }];
type BirthDraft = { value: BirthFieldsValue; focus: Focus };
type DraftValues = {
  chart: BirthDraft;
  astro: BirthDraft;
  zodiac: { sign: string | null; birthday: string; focus: Focus };
  tarot: { tier: Tier; focus: Focus; cardId: string | null; note: string };
  gua: { form: GuaForm; tossed: boolean[] };
  birthPair: Paired<BirthFieldsValue>;
  signPair: Paired<string | null>;
};

export type EntryDrafts = Partial<DraftValues>;
export type { BirthFieldsValue };
export { birthEmpty, birthMissing, birthReady, birthSlots };

export function useEntryDraft<K extends keyof DraftValues>(
  drafts: EntryDrafts, key: K, initialize: () => DraftValues[K],
) {
  const [value, setValue] = useState<DraftValues[K]>(() => drafts[key] ?? initialize());
  useEffect(() => { drafts[key] = value; }, [drafts, key, value]);
  return [value, setValue] as const;
}

type EntryProps = { drafts: EntryDrafts; initial?: ReadingInput; onSubmit: (input: ReadingInput) => void };

export const SIGNS = [
  { name: "白羊", glyph: "♈", range: "03.21–04.19", element: "火" },
  { name: "金牛", glyph: "♉", range: "04.20–05.20", element: "土" },
  { name: "双子", glyph: "♊", range: "05.21–06.21", element: "风" },
  { name: "巨蟹", glyph: "♋", range: "06.22–07.22", element: "水" },
  { name: "狮子", glyph: "♌", range: "07.23–08.22", element: "火" },
  { name: "处女", glyph: "♍", range: "08.23–09.22", element: "土" },
  { name: "天秤", glyph: "♎", range: "09.23–10.23", element: "风" },
  { name: "天蝎", glyph: "♏", range: "10.24–11.22", element: "水" },
  { name: "射手", glyph: "♐", range: "11.23–12.21", element: "火" },
  { name: "摩羯", glyph: "♑", range: "12.22–01.19", element: "土" },
  { name: "水瓶", glyph: "♒", range: "01.20–02.18", element: "风" },
  { name: "双鱼", glyph: "♓", range: "02.19–03.20", element: "水" },
] as const;

const ELEMENT_COLOR = {
  火: "text-element-fire", 土: "text-element-earth", 风: "text-silver", 水: "text-element-water",
};

const TIER_FALLBACK: TierOption[] = [
  { value: "quick", label: "单张 · 直给", note: "一张牌，看此刻最紧的那件事" },
  { value: "standard", label: "三张 · 过去现在未来", note: "时间线，看趋势怎么走到现在" },
  { value: "deep", label: "更深一层", note: "" },
];

export const entryInput =
  "block min-h-10 w-full min-w-0 rounded-none border-0 border-b-strong border-edge bg-ink/[.045] px-2 py-1.5 font-sans text-control text-ink placeholder:text-muted focus:border-seal";

function Field({ label, children, htmlFor }: { label: string; children: ReactNode; htmlFor?: string }) {
  return (
    <div className="min-w-0 space-y-1">
      {htmlFor ? <label htmlFor={htmlFor} className="block text-label text-ink">{label}</label>
        : <span className="block text-label text-ink">{label}</span>}
      {children}
    </div>
  );
}

function Choice({ active, children, onClick }: { active: boolean; children: ReactNode; onClick: () => void }) {
  return (
    <button type="button" aria-pressed={active} onClick={onClick}
            className={`min-h-8 border-b-fine px-1 text-label transition-colors hover:text-seal ${active
              ? "border-seal bg-surface-inset text-seal" : "border-transparent text-muted"}`}>
      {children}
    </button>
  );
}

export function EntryPlates({ fields, preview, caption }: {
  fields: ReactNode; preview: ReactNode; caption: ReactNode;
}) {
  return (
    <div className="grid min-w-0 items-start gap-4 lg:grid-cols-[minmax(0,1.24fr)_minmax(0,1fr)] lg:gap-6
                    [&>.atlas-plate]:px-3 [&>.atlas-plate]:py-3 sm:[&>.atlas-plate]:px-5 sm:[&>.atlas-plate]:py-4">
      <Plate title="填写" number="一" caption="返回首页后，可继续本次填写。">
        <div className="space-y-4 py-4 font-sans">{fields}</div>
      </Plate>
      <Plate title="样张" number="二" caption={caption}>
        <div className="space-y-4 py-4">{preview}</div>
      </Plate>
    </div>
  );
}

export function EntrySubmit({ disabled, onClick, children, note, boundary }: {
  disabled: boolean; onClick: () => void; children: ReactNode; note: string; boundary?: string;
}) {
  return (
    <div className="space-y-2">
      <button type="button" data-entry-submit disabled={disabled} onClick={onClick}
              className="min-h-11 w-full border-strong border-seal bg-seal px-3 py-2 font-brush text-control text-seal-ink
                         shadow-[inset_0_0_0_2px_rgb(var(--seal-rgb)),inset_0_0_0_3px_rgb(var(--seal-ink-rgb))]
                         transition-colors hover:bg-surface-inset hover:text-seal
                         disabled:cursor-not-allowed disabled:border-edge disabled:bg-surface-inset disabled:text-muted disabled:shadow-none">
        {children}
      </button>
      <p className="text-note text-muted">{note}</p>
      {boundary && <p className="text-note text-muted">{boundary}</p>}
    </div>
  );
}

/** 三级联动与搜索沿用 PlacePicker，入口统一控件外观。 */
function EntryPlace({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <div className="[&_select]:min-w-0 [&_select]:border-0 [&_select]:border-b-strong [&_select]:border-edge
                    [&_select]:bg-ink/[.045] [&_select]:px-1.5 [&_select]:py-1.5 [&_select]:text-label [&_select]:text-ink
                    [&_select:disabled]:text-muted [&_select:disabled]:opacity-100
                    [&_input]:min-h-9 [&_input]:border-b-strong [&_input]:border-edge [&_input]:bg-ink/[.045]
                    [&_input]:px-2 [&_input]:text-control [&_input]:placeholder:text-muted
                    [&_p]:text-note [&_p]:text-muted [&_p_span]:text-muted
                    [&_button]:text-note [&_button]:text-seal [&_button_span]:text-note [&_button_span]:text-ink">
      <PlacePicker value={value} onChange={onChange} />
    </div>
  );
}

export function BirthFields({ value, onChange, idSuffix }: {
  value: BirthFieldsValue; onChange: (next: BirthFieldsValue) => void; idSuffix: string;
}) {
  const patch = (next: Partial<BirthFieldsValue>) => onChange({ ...value, ...next });
  const dateId = `birth-date-${idSuffix}`;
  const timeId = `birth-time-${idSuffix}`;

  return (
    <div className="grid min-w-0 gap-3 sm:grid-cols-2">
      <Field label="出生日期" htmlFor={dateId}>
        <DateField id={dateId} value={value.date} onChange={(date) => patch({ date })} />
        <div className="flex flex-wrap gap-1.5">
          <Choice active={value.calendar === "solar"} onClick={() => patch({ calendar: "solar" })}>公历</Choice>
          <Choice active={value.calendar === "lunar"} onClick={() => patch({ calendar: "lunar" })}>农历</Choice>
          {value.calendar === "lunar" && (
            <Choice active={value.leap} onClick={() => patch({ leap: !value.leap })}>闰月</Choice>
          )}
        </div>
      </Field>
      <Field label="出生时刻" htmlFor={timeId}>
        <input id={timeId} type="time" value={value.time}
               onChange={(event) => onChange(withTime(value, event.target.value))} className={entryInput} />
        <Choice active={value.unknownHour} onClick={() => onChange(withUnknownHour(value))}>时辰未知</Choice>
      </Field>
      <Field label="性别">
        <div role="group" aria-label="性别" className="flex gap-3">
          <Choice active={value.gender === "male"} onClick={() => patch({ gender: "male" })}>男</Choice>
          <Choice active={value.gender === "female"} onClick={() => patch({ gender: "female" })}>女</Choice>
        </div>
      </Field>
      <div className="sm:col-span-2">
        <Field label="出生地（省 · 市 · 区县）">
          <EntryPlace value={value.city} onChange={(city) => patch({ city })} />
        </Field>
      </div>
      <p className="text-note text-muted sm:col-span-2">出生地用于真太阳时校正；缺少地点时按钟表时间排盘。</p>
    </div>
  );
}

function DateField({ id, value, onChange }: { id: string; value: string; onChange: (value: string) => void }) {
  const [invalid, setInvalid] = useState(false);
  return (
    <>
      <input id={id} type="text" inputMode="numeric" value={value} placeholder="1990-05-20"
             aria-invalid={invalid} aria-describedby={invalid ? `${id}-hint` : undefined}
             className={`${entryInput} tabular-nums`}
             onChange={(event) => { setInvalid(false); onChange(event.target.value); }}
             onBlur={() => {
               const parsed = parseBirthDate(value);
               setInvalid(Boolean(value.trim()) && !parsed);
               if (parsed && parsed !== value) onChange(parsed);
             }} />
      {invalid && <p id={`${id}-hint`} className="text-note text-seal">请输入可读的日期，例如 1990-05-20。</p>}
    </>
  );
}

function FocusRow({ value, onChange }: { value: Focus; onChange: (value: Focus) => void }) {
  return (
    <Field label="解读方向">
      <div role="group" aria-label="解读方向" className="flex flex-wrap gap-x-2 gap-y-1">
        {FOCUS_OPTIONS.map((item) => (
          <Choice key={item.value} active={value === item.value} onClick={() => onChange(item.value)}>{item.label}</Choice>
        ))}
      </div>
    </Field>
  );
}

function CarryoverCard({ onPickFocus }: { onPickFocus: (focus: Focus) => void }) {
  const [data, setData] = useState<Carryover | null>(null);
  useEffect(() => {
    const id = clientId();
    if (!id) return;
    let alive = true;
    fetchCarryover(id).then(
      (payload) => { if (alive) setData(payload); },
      () => { if (alive) setData(null); },
    );
    return () => { alive = false; };
  }, []);

  if (!data?.has_data || !data.advice.length) return null;
  const marked = data.advice.filter((item) => item.verdict);
  const next = data.next_focus as Focus;
  return (
    <div className="space-y-2 border-l-strong border-seal pl-3 text-note text-muted">
      <p className="text-label text-seal">承接上次</p>
      <p>上次（{FOCUS_LABEL[data.last_session?.focus as Focus] ?? "整体"}）给了 {data.advice.length} 条建议，已标记 {marked.length} 条。</p>
      <ul>
        {data.advice.slice(0, 3).map((item) => (
          <li key={item.index}>{item.do}{item.verdict && ` · ${VERDICT_LABEL[item.verdict]}`}</li>
        ))}
      </ul>
      {next && (
        <p>{data.ranking[0]?.reason} <button type="button" onClick={() => onPickFocus(next)} className="page-link">改为先看{FOCUS_LABEL[next]}</button></p>
      )}
    </div>
  );
}

function birthSeed(initial?: ReadingInput): BirthDraft {
  const seed = initial?.slots ?? {};
  const hour = typeof seed.hour === "number" ? seed.hour : null;
  return {
    value: {
      date: typeof seed.birth_date === "string" ? seed.birth_date : "",
      time: hour === null ? ""
        : `${String(hour).padStart(2, "0")}:${String(seed.minute ?? 0).padStart(2, "0")}`,
      unknownHour: Boolean(initial && hour === null),
      gender: seed.gender === "male" || seed.gender === "female" ? seed.gender : "",
      city: typeof seed.birthplace === "string" ? seed.birthplace : "",
      calendar: seed.calendar_type === "lunar" ? "lunar" : "solar",
      leap: Boolean(seed.is_leap_month),
    },
    focus: initial?.focus ?? "overall",
  };
}

export function BirthEntry({ drafts, onSubmit, initial, astrology }: EntryProps & { astrology: boolean }) {
  const [{ value, focus }, setDraft] = useEntryDraft(drafts, astrology ? "astro" : "chart", () => birthSeed(initial));
  const missing = birthMissing(value);
  const slots = missing.length === 0 ? birthSlots(value) : null;
  return (
    <EntryPlates
      fields={
        <>
          <BirthFields value={value} onChange={(next) => setDraft({ value: next, focus })} idSuffix="self" />
          <CarryoverCard onPickFocus={(next) => setDraft({ value, focus: next })} />
          <FocusRow value={focus} onChange={(next) => setDraft({ value, focus: next })} />
          <EntrySubmit disabled={!birthReady(value)} note="解读时，含生辰盘面发给模型服务商，无法匿名。"
                       onClick={() => onSubmit({
                         mode: "chart", focus, slots: birthSlots(value), systems: astrology ? ["astro"] : ["bazi", "ziwei"],
                       })}>
            起盘
          </EntrySubmit>
        </>
      }
      preview={<LiveBazi slots={slots} missing={missing} astrology={astrology} />}
      caption={astrology ? "出生资料齐后由本地引擎排盘。" : "本地引擎排四柱与十二宫，随出生资料更新。"}
    />
  );
}

export function SignChoices({ active, onPick, label }: {
  active: string | null; onPick: (sign: string) => void; label: string;
}) {
  return (
    <div role="group" aria-label={label} className="grid grid-cols-3 gap-1.5 sm:grid-cols-4">
      {SIGNS.map((sign) => (
        <button type="button" key={sign.name} aria-pressed={active === sign.name} onClick={() => onPick(sign.name)}
                className={`grid min-w-0 justify-items-center gap-0.5 border-fine px-1 py-1.5 transition-colors hover:border-accent
                  ${active === sign.name ? "border-seal bg-surface-inset" : "border-edge bg-paper"}`}>
          <span aria-hidden="true" className={`glyph p2-zodiac-glyph text-section ${ELEMENT_COLOR[sign.element]}`}>
            {`${sign.glyph}\uFE0E`}
          </span>
          <span className="text-note text-ink">{sign.name}</span>
          <span className={`text-note ${ELEMENT_COLOR[sign.element]}`}>{sign.element}</span>
        </button>
      ))}
    </div>
  );
}

export function SignPreview({ sign }: { sign: string | null }) {
  const item = SIGNS.find((candidate) => candidate.name === sign);
  return (
    <figure className="relative isolate overflow-hidden border-fine border-edge bg-paper px-4 pt-4
                       bg-[radial-gradient(ellipse_at_center,rgb(var(--surface-inset-rgb)),transparent_78%)]">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <span className="text-label">{item ? `${item.name} · ${item.element}` : "黄道示意 · 金牛"}</span>
        <span className="text-note text-muted">{item?.range ?? "选择星座后更新"}</span>
      </div>
      <ConstellationArt sign={sign ?? "金牛"} className="mx-auto block h-auto w-full max-w-[25rem]" />
    </figure>
  );
}

function guessSign(iso: string | null): string | null {
  if (!iso) return null;
  const day = iso.slice(5).replace("-", ".");
  for (const { name, range } of SIGNS) {
    const [from, to] = range.split("–");
    if (from <= to ? day >= from && day <= to : day >= from || day <= to) return name;
  }
  return null;
}

export function SignEntry({ drafts, onSubmit, onWantChart, initial }: EntryProps & { onWantChart: () => void }) {
  const [{ sign, birthday, focus }, setDraft] = useEntryDraft(drafts, "zodiac", () => ({
    sign: initial?.zodiac_sign ?? null,
    birthday: typeof initial?.slots?.birth_date === "string" ? initial.slots.birth_date : "",
    focus: initial?.focus ?? "overall",
  }));
  const active = guessSign(parseBirthDate(birthday)) ?? sign;
  return (
    <EntryPlates
      fields={
        <>
          <Field label="太阳星座">
            <SignChoices label="太阳星座" active={active} onPick={(next) => setDraft({ sign: next, birthday: "", focus })} />
          </Field>
          <Field label="或填出生日期" htmlFor="sign-date">
            <DateField id="sign-date" value={birthday} onChange={(next) => setDraft({ sign: null, birthday: next, focus })} />
          </Field>
          <FocusRow value={focus} onChange={(next) => setDraft({ sign, birthday, focus: next })} />
          <EntrySubmit disabled={!active} note="生成解读时，星座与所选方向会发送给模型服务商。"
                       onClick={() => onSubmit({ mode: "zodiac", focus, zodiac_sign: active, slots: birthday ? { birth_date: birthday } : {} })}>
            观象
          </EntrySubmit>
          <p className="text-note text-muted">太阳星座只看出生日期。 <button type="button" onClick={onWantChart} className="page-link">补出生时辰算本命盘</button></p>
        </>
      }
      preview={<SignPreview sign={active} />}
      caption="星点间的连线勾勒所选太阳星座，图中方位为示意。"
    />
  );
}

export function TarotEntry({ drafts, onSubmit, initial }: EntryProps) {
  const [{ tier, focus, cardId, note }, setDraft] = useEntryDraft(drafts, "tarot", () => ({
    tier: initial?.tier ?? "standard", focus: initial?.focus ?? "overall",
    cardId: initial?.card_id ?? null, note: initial?.question ?? "",
  }));
  const [data, setData] = useState<TarotQuestions | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const noteRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch(TAROT_QUESTIONS_URL, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(String(response.status));
        return response.json();
      })
      .then((payload: TarotQuestions) => { if (!controller.signal.aborted) setData(payload); })
      .catch(() => { if (!controller.signal.aborted) setLoadFailed(true); });
    return () => controller.abort();
  }, []);

  const cards = data?.cards.filter((card) => card.focus === focus) ?? [];
  const tiers = data?.tiers ?? TIER_FALLBACK;
  const card = cards.find((item) => item.id === cardId);
  const tierNote = tier === "deep" ? "" : tiers.find((item) => item.value === tier)?.note;
  const patch = (next: Partial<DraftValues["tarot"]>) => setDraft({ tier, focus, cardId, note, ...next });
  const positions = tier === "quick" ? ["此刻"] : tier === "standard" ? ["过去", "现在", "未来"] : [];
  const spread = SPREAD_LABEL[card?.deep_spread ?? "diamond"];

  return (
    <EntryPlates
      fields={
        <>
          <FocusRow value={focus} onChange={(next) => patch({ focus: next, cardId: null })} />
          <Field label="你在问什么">
            <div className="grid gap-2 sm:grid-cols-3">
              {cards.map((item) => (
                <button type="button" key={item.id} aria-pressed={cardId === item.id}
                        onClick={() => patch({ cardId: item.id })}
                        className={`min-w-0 border-fine px-2 py-2 text-left transition-colors hover:border-seal
                          ${cardId === item.id ? "border-seal bg-surface-inset" : "border-edge bg-paper"}`}>
                  <span className="block text-label text-ink">{item.text}</span>
                  <span className="mt-1 block text-note text-muted">{item.hint}</span>
                </button>
              ))}
            </div>
            {!data && <p role="status" className="text-note text-muted">{loadFailed ? "问题卡暂不可用，可以直接写下你的问题。" : "正在取问题卡…"}</p>}
          </Field>
          <Field label={cardId ? "补充问题（可留空）" : "你的问题"} htmlFor="tarot-question">
            <textarea id="tarot-question" ref={noteRef} value={note} rows={2}
                      placeholder={cardId ? "例如时间、对象或已发生的关键一件事" : "要不要接下这个新项目？"}
                      onChange={(event) => patch({ note: event.target.value })} className={`${entryInput} resize-y`} />
            {cardId && <button type="button" className="page-link text-note" onClick={() => { patch({ cardId: null }); noteRef.current?.focus(); }}>自己写一个</button>}
          </Field>
          <Field label="看多深">
            <div role="group" aria-label="看多深" className="flex flex-wrap gap-x-2 gap-y-1">
              {tiers.map((item) => <Choice key={item.value} active={tier === item.value} onClick={() => patch({ tier: item.value })}>{item.label}</Choice>)}
            </div>
            {tierNote && <p className="text-note text-muted">{tierNote}</p>}
          </Field>
          <EntrySubmit disabled={cardId === null && !note.trim()}
                       note="生成解读时，牌阵与所问之事会发送给模型服务商。"
                       boundary="牌阵提供观察角度，不替你做决定。"
                       onClick={() => onSubmit({ mode: "tarot", focus, tier, card_id: cardId, question: note.trim() })}>
            洗牌 · 抽牌
          </EntrySubmit>
        </>
      }
      preview={
        <>
          {positions.length ? (
            <div className="flex justify-center gap-2 sm:gap-3">
              {positions.map((position) => (
                <figure key={position} className="min-w-0 max-w-32 flex-1 text-center">
                  <TarotBackArt />
                  <figcaption className="mt-2 text-note text-muted">{position}</figcaption>
                </figure>
              ))}
            </div>
          ) : (
            <figure className="mx-auto max-w-32 text-center">
              <TarotBackArt />
              <figcaption className="mt-2 text-label text-accent">{spread}</figcaption>
            </figure>
          )}
          {card && <p className="border-t border-divider pt-3 text-label text-muted">{card.text}</p>}
        </>
      }
      caption="牌背标示所选牌阵，抽牌后才揭牌。"
    />
  );
}

const GUA_PRIVACY_NOTE = "解读时，卦象、问题、时间与地点发给模型服务商。";

async function loadGuaPreview(key: string, signal: AbortSignal): Promise<GuaCast> {
  const response = await fetch(`${API_BASE}/api/gua`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: key, signal,
  });
  const data = await response.json() as { record?: { cast: GuaCast }; detail?: string; message?: string };
  if (!response.ok || !data.record) throw new Error(data.message ?? data.detail ?? "卦象预览暂不可用");
  return data.record.cast;
}

function LineArt({ value }: { value: number | null }) {
  if (value === null) return <div aria-hidden className="mx-1 h-1 border-b-fine border-dashed border-edge" />;
  return (
    <div className="[&_span]:text-note">
      <YaoLine yang={value === 7 || value === 9} moving={value === 6 || value === 9} />
    </div>
  );
}

function GuaPreview({ form, payload }: { form: GuaForm; payload: GuaRequest | null }) {
  const key = payload ? JSON.stringify(payload) : "";
  const { data, error } = useLivePreview(key, loadGuaPreview);
  const writingThrows = form.method === "摇卦";
  const filled = form.throws.filter((value) => value !== null).length;
  const status = error ?? (data ? "时刻或起卦条件改变后会重新排卦。"
    : writingThrows ? `已记录 ${filled} 爻，共 6 爻。` : key ? "正在排卦…" : "填齐起卦条件后显示六爻。");
  return (
    <div data-preview={data ? "ready" : "empty"} className="space-y-3">
      <div className="border-fine border-edge bg-paper px-4 py-4 sm:px-7">
        <h3 className="mb-3 font-brush text-section">{data?.primary?.name || form.method}</h3>
        <ol aria-label="本卦六爻，自下而上" className="grid gap-3">
          {[...LINE_POSITIONS].reverse().map((position) => {
            const line = data?.lines?.find((item) => item.position === position);
            const value = line?.yang === undefined ? (writingThrows ? form.throws[position - 1] : null)
              : line.yang ? (data?.moving?.includes(position) ? 9 : 7) : (data?.moving?.includes(position) ? 6 : 8);
            return (
              <li key={position} className="grid grid-cols-[3.4rem_minmax(0,1fr)] items-center gap-1.5">
                <span className="text-note text-muted">{line?.label ?? `第 ${position} 爻`}</span>
                <LineArt value={value} />
              </li>
            );
          })}
        </ol>
      </div>
      <p role="status" className={`text-note ${error ? "text-seal" : "text-muted"}`}>{status}</p>
    </div>
  );
}

export function GuaEntry({ drafts, onSubmit, initial }: EntryProps) {
  const seed = initial?.gua;
  const [{ form, tossed }, setDraft] = useEntryDraft(drafts, "gua", () => ({
    form: {
      ...guaFormEmpty(seed?.method),
      when: seed?.when ?? "", place: seed?.place ?? "", question: initial?.question ?? "",
      numbers: [0, 1, 2].map((index) => String(seed?.numbers?.[index] ?? "")) as GuaForm["numbers"],
      throws: seed?.throws?.length === 6 ? [...seed.throws] : guaFormEmpty().throws,
    },
    tossed: Array(6).fill(false),
  }));
  const [tossError, setTossError] = useState("");
  useEffect(() => {
    setDraft((previous) => previous.form.when ? previous : { ...previous, form: { ...previous.form, when: nowStamp() } });
  }, [setDraft]);

  const patch = (next: Partial<GuaForm>) => setDraft((previous) => ({ ...previous, form: { ...previous.form, ...next } }));
  const nextEmpty = form.throws.indexOf(null);
  const payload = guaPayload(form);
  const missing = guaMissing(form);
  const question = form.question.trim();
  const method = GUA_METHODS.find((item) => item.value === form.method);

  const record = (index: number, value: number, local: boolean) => {
    setDraft((previous) => ({
      form: { ...previous.form, throws: previous.form.throws.map((entry, i) => i === index ? value : entry) },
      tossed: previous.tossed.map((mark, i) => i === index ? local : mark),
    }));
  };
  const toss = () => {
    if (nextEmpty < 0) return;
    try {
      record(nextEmpty, tossValue(), true);
      setTossError("");
    } catch (error) { setTossError((error as Error).message); }
  };

  return (
    <EntryPlates
      fields={
        <>
          <Field label="怎么起卦">
            <div className="flex flex-wrap gap-2">
              {GUA_METHODS.map((item) => <Choice key={item.value} active={form.method === item.value} onClick={() => patch({ method: item.value })}>{item.label}</Choice>)}
            </div>
            <p className="text-note text-muted">{method?.note}</p>
          </Field>
          <Field label="起卦时间" htmlFor="gua-when">
            <input id="gua-when" type="datetime-local" value={form.when.replace(" ", "T")} className={entryInput}
                   onChange={(event) => patch({ when: event.target.value.replace("T", " ") })} />
            {form.when && !guaWhenText(form.when) && <p className="text-note text-seal">请输入有效的日期和时刻。</p>}
          </Field>
          <Field label="起卦地点（用于真太阳时）">
            <EntryPlace value={form.place} onChange={(place) => patch({ place })} />
            <p className="text-note text-muted">地点用于真太阳时校正；未提供时以钟表时间取数。</p>
          </Field>

          {form.method === "数字卦" && (
            <div className="grid grid-cols-3 gap-2">
              {(["第一个数", "第二个数", "第三个数（可选）"] as const).map((label, index) => (
                <Field key={label} label={label} htmlFor={`gua-number-${index}`}>
                  <input id={`gua-number-${index}`} type="text" inputMode="numeric" className={entryInput}
                         value={form.numbers[index]} onChange={(event) => {
                           const numbers = [...form.numbers] as GuaForm["numbers"];
                           numbers[index] = event.target.value;
                           patch({ numbers });
                         }} />
                </Field>
              ))}
            </div>
          )}

          {form.method === "摇卦" && (
            <Field label="六次摇卦记录 · 自下而上">
              <div className="flex flex-wrap gap-3 text-label">
                <button type="button" className="page-link disabled:text-muted" onClick={toss} disabled={nextEmpty < 0}>
                  {nextEmpty < 0 ? "六爻已满" : `掷一次（第 ${nextEmpty + 1} 爻）`}
                </button>
                <button type="button" className="page-link" onClick={() => {
                  setTossError("");
                  setDraft((previous) => ({ form: { ...previous.form, throws: guaFormEmpty().throws }, tossed: Array(6).fill(false) }));
                }}>全部重来</button>
              </div>
              <ol className="border-t border-divider">
                {[...LINE_POSITIONS].reverse().map((position) => {
                  const index = position - 1;
                  const value = form.throws[index];
                  return (
                    <li key={position} className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-2 border-b border-divider py-1">
                      <div className="flex flex-wrap items-baseline gap-1.5">
                        <label htmlFor={`gua-line-${position}`} className="text-note text-muted">第 {position} 爻</label>
                        <select id={`gua-line-${position}`} value={value ?? ""} aria-label={`第 ${position} 爻`}
                                className={`${entryInput} !w-auto !text-label`}
                                onChange={(event) => record(index, Number(event.target.value), false)}>
                          <option value="" disabled>未录</option>
                          {THROW_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label} {item.value}</option>)}
                        </select>
                      </div>
                      <LineArt value={value} />
                      {tossed[index] && <span className="text-note text-seal">本地掷出</span>}
                    </li>
                  );
                })}
              </ol>
              <p className="text-note text-muted">本机随机掷三枚硬币；也可录入自己摇出的爻值。</p>
              {tossError && <p role="alert" className="text-note text-seal">{tossError}</p>}
            </Field>
          )}

          <Field label="所问之事（一卦一事）" htmlFor="gua-question">
            <textarea id="gua-question" rows={2} className={`${entryInput} resize-y`}
                      value={form.question} placeholder="这份工作要不要接"
                      onChange={(event) => patch({ question: event.target.value })} />
          </Field>
          {missing.length > 0 && <p className="text-note text-muted">{guaMissingText(missing)}</p>}
          <EntrySubmit disabled={!payload || !question} note={GUA_PRIVACY_NOTE}
                       boundary="卦象提供观察角度，不替你做决定。"
                       onClick={() => {
                         if (payload && question) onSubmit({ mode: "gua", focus: "overall", question, gua: payload });
                       }}>起卦</EntrySubmit>
        </>
      }
      preview={<GuaPreview form={form} payload={payload} />}
      caption="六爻自下而上。摇卦逐爻记录，朱线标动爻。"
    />
  );
}
