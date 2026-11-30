"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  FOCUS_OPTIONS, FOCUS_LABEL, PRIVACY_NOTE, TAROT_QUESTIONS_URL,
  type Focus, type ReadingInput, type TarotQuestions, type TierOption,
} from "@/lib/reading";
import { VERDICT_LABEL, fetchCarryover, type Carryover } from "@/lib/api";
import { clientId } from "@/lib/client";
import { parseBirthDate, searchPlaces, type Place } from "@/lib/places";

/* 符号取 Unicode 黄道十二宫标准符号；元素与宫位类型与 engine/zodiac/knowledge.py 同一口径 */
export const SIGNS: { name: string; glyph: string; range: string; element: string; modality: string }[] = [
  { name: "白羊", glyph: "♈", range: "03.21–04.19", element: "火", modality: "基本" },
  { name: "金牛", glyph: "♉", range: "04.20–05.20", element: "土", modality: "固定" },
  { name: "双子", glyph: "♊", range: "05.21–06.21", element: "风", modality: "变动" },
  { name: "巨蟹", glyph: "♋", range: "06.22–07.22", element: "水", modality: "基本" },
  { name: "狮子", glyph: "♌", range: "07.23–08.22", element: "火", modality: "固定" },
  { name: "处女", glyph: "♍", range: "08.23–09.22", element: "土", modality: "变动" },
  { name: "天秤", glyph: "♎", range: "09.23–10.23", element: "风", modality: "基本" },
  { name: "天蝎", glyph: "♏", range: "10.24–11.22", element: "水", modality: "固定" },
  { name: "射手", glyph: "♐", range: "11.23–12.21", element: "火", modality: "变动" },
  { name: "摩羯", glyph: "♑", range: "12.22–01.19", element: "土", modality: "基本" },
  { name: "水瓶", glyph: "♒", range: "01.20–02.18", element: "风", modality: "固定" },
  { name: "双鱼", glyph: "♓", range: "02.19–03.20", element: "水", modality: "变动" },
];
/** 问题卡取不到时的兜底档位：只影响标签，牌阵仍由后端定（前端不决定抽几张）。 */
const TIER_FALLBACK: TierOption[] = [
  { value: "quick", label: "单张 · 直给", note: "一张牌，看此刻最紧的那件事" },
  { value: "standard", label: "三张 · 过去现在未来", note: "时间线，看趋势怎么走到现在" },
  { value: "deep", label: "更深一层", note: "按问题自动换牌阵，张数更多" },
];

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-2 block text-[11px] tracking-[0.24em] text-ink/45">{label}</span>
      <span className="block border-b pb-2 transition-colors focus-within:border-[#8f241c]/50">
        {children}
      </span>
    </label>
  );
}

/**
 * 生辰四件套的值。
 *
 * 单独成组件不是为了复用代码，而是因为**合盘要填两份**：一份是"我"，一份是"对方"。
 * 如果两份表单各自实现，日期/时间/时辰未知的换算规则就会有两套，
 * 迟早出现"甲方的时辰未知被当成 00:00、乙方的没有"——那是最难发现的那类错。
 */
export interface BirthFieldsValue {
  date: string;
  time: string;
  unknownHour: boolean;
  gender: "male" | "female" | "";
  city: string;
}

export function birthEmpty(): BirthFieldsValue {
  return { date: "", time: "12:00", unknownHour: false, gender: "", city: "" };
}

export function birthReady(v: BirthFieldsValue): boolean {
  return Boolean(parseBirthDate(v.date) && v.gender && (v.unknownHour || v.time));
}

/** 与 `/api/chart`、`/api/synastry` 同形的 slots：时辰未知 → L3，且不带小时。 */
export function birthSlots(v: BirthFieldsValue) {
  return {
    birth_date: parseBirthDate(v.date) ?? v.date,
    hour: v.unknownHour ? null : Number(v.time.slice(0, 2)),
    minute: v.unknownHour ? 0 : Number(v.time.slice(3, 5) || 0),
    time_precision: v.unknownHour ? "L3" : "L0",
    gender: v.gender,
    birthplace: v.city || null,
    calendar_type: "solar",
  };
}

export function BirthFields({ value, onChange, idSuffix }: {
  value: BirthFieldsValue;
  onChange: (next: BirthFieldsValue) => void;
  /** 保留这个参数：同一页出现两份表单时，联想框需要不同的锚点（历史原因，现由组件内部处理） */
  idSuffix: string;
}) {
  const patch = (part: Partial<BirthFieldsValue>) => onChange({ ...value, ...part });
  return (
    <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
      <Field label="出生日期">
        <DateField value={value.date} onChange={(date) => patch({ date })} />
      </Field>
      <Field label="出生时刻">
        <span className="flex items-baseline gap-3">
          <input type="time" value={value.time} disabled={value.unknownHour}
                 onChange={(e) => patch({ time: e.target.value })}
                 className="w-full bg-transparent text-[15px] outline-none disabled:opacity-30" />
          <button type="button"
                  onClick={() => patch({ unknownHour: !value.unknownHour })}
                  className={`shrink-0 border-b pb-0.5 text-[11px] tracking-wide transition-colors ${
                    value.unknownHour
                      ? "border-[#8f241c] text-[#8f241c]"
                      : "border-transparent text-ink/35 hover:text-ink/70"
                  }`}>
            时辰未知
          </button>
        </span>
      </Field>
      <Field label="性别">
        <span className="flex items-baseline gap-7">
          {([["male", "男"], ["female", "女"]] as const).map(([key, label]) => (
            <button key={key} type="button" onClick={() => patch({ gender: key })}
                    className={`border-b pb-0.5 text-[15px] tracking-[0.2em] transition-colors ${
                      value.gender === key
                        ? "border-[#8f241c] text-[#8f241c]"
                        : "border-transparent text-ink/45 hover:text-ink/80"
                    }`}>
              {label}
            </button>
          ))}
        </span>
      </Field>
      <Field label="出生地（到县）">
        <PlaceField value={value.city} onChange={(city) => patch({ city })} />
      </Field>
    </div>
  );
}

/**
 * 出生日期：手填。
 *
 * 不用 `<input type="date">`：桌面端填 1990 年要翻几百下日历，手机端弹成全屏滚轮。
 * 用户手上多半有一张写着「1990年5月20日」的纸，那就该能照着敲。
 * 解析不出来的**不猜**（日期错一天，四柱可能错一柱），就地标错并保留原文。
 */
function DateField({ value, onChange }: {
  value: string;
  onChange: (next: string) => void;
}) {
  const [error, setError] = useState(false);
  const commit = () => {
    const iso = parseBirthDate(value);
    if (value.trim() && !iso) { setError(true); return; }
    setError(false);
    if (iso && iso !== value) onChange(iso);
  };
  return (
    <>
      <input type="text" inputMode="numeric" value={value} placeholder="1990-05-20"
             onChange={(e) => { setError(false); onChange(e.target.value); }}
             onBlur={commit}
             className="w-full bg-transparent text-[15px] tabular-nums outline-none placeholder:text-ink/25" />
      {error && (
        <span className="mt-1.5 block text-[10.5px] leading-relaxed text-[#8f241c]">
          这个日期读不出来。写成 1990-05-20、1990/5/20 或 1990年5月20日都行。
        </span>
      )}
    </>
  );
}

/**
 * 出生地：联想 + 可以自由填写。
 *
 * 表在后端（5285 条，含县级驻地），前端不打第二份：两份表迟早不一致，
 * 会出现「界面写着昆山、排盘用了另一个昆山」——这种错没人看得出来。
 *
 * 说清一个已知缺口：GeoNames 对少数县级市没有中文名（例如寿光、常熟只有罗马字），
 * 那几个地方要输拼音（shouguang）才查得到。查不到不等于不能用——直接写「山东 寿光」这类
 * 带省名的写法由后端按省筛，仍查不到时会明确报"查不到这个地名"，而不是拿最近的城市顶上。
 */
function PlaceField({ value, onChange }: {
  value: string;
  onChange: (next: string) => void;
}) {
  const [items, setItems] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState(false);
  const timer = useRef<number | null>(null);
  const seq = useRef(0);

  useEffect(() => () => {
    if (timer.current) window.clearTimeout(timer.current);
  }, []);

  const run = (text: string) => {
    const id = ++seq.current;
    searchPlaces(text)
      .then((list) => {
        if (id !== seq.current) return;
        setItems(list);
        setFailed(false);
      })
      .catch(() => {
        if (id !== seq.current) return;
        setItems([]);
        setFailed(true);
      });
  };

  const onInput = (text: string) => {
    onChange(text);
    setOpen(true);
    if (timer.current) window.clearTimeout(timer.current);
    if (!text.trim()) { setItems([]); return; }
    timer.current = window.setTimeout(() => run(text), 180);
  };

  return (
    <span className="relative block">
      <input type="text" value={value} placeholder="县/市名，如 昆山、义乌"
             onChange={(e) => onInput(e.target.value)}
             onFocus={() => setOpen(true)}
             onBlur={() => window.setTimeout(() => setOpen(false), 120)}
             className="w-full bg-transparent text-[15px] outline-none placeholder:text-ink/25" />
      {open && (items.length > 0 || failed) && (
        <span className="absolute left-0 right-0 top-[calc(100%+10px)] z-20 block border border-[#8a7442]/30 bg-paper shadow-[0_18px_40px_-24px_rgba(23,21,15,0.55)]">
          {failed && (
            <span className="block px-3 py-2 text-[11px] text-[#8f241c]">
              地名服务没连上，可以直接手填。
            </span>
          )}
          {items.map((item, index) => (
            <button key={`${item.label}-${index}`} type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => { onChange(`${item.province} ${item.name}`.trim()); setOpen(false); }}
                    className="flex w-full items-baseline justify-between gap-3 px-3 py-2 text-left transition-colors hover:bg-[#8f241c]/[0.06]">
              <span className="text-[13.5px] text-ink/85">
                <span className="mr-2 text-[10.5px] tracking-[0.1em] text-ink/40">{item.province}</span>
                {item.name}
              </span>
              <span className="num shrink-0 text-[10px] text-ink/30">
                {item.lat.toFixed(2)}, {item.lon.toFixed(2)}
              </span>
            </button>
          ))}
        </span>
      )}
    </span>
  );
}

function FocusRow({ value, onChange }: { value: Focus; onChange: (f: Focus) => void }) {
  return (
    <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
      {FOCUS_OPTIONS.map((item) => (
        <button
          key={item.value}
          type="button"
          onClick={() => onChange(item.value)}
          className={`border-b pb-1 text-[13.5px] tracking-[0.14em] transition-colors ${
            value === item.value
              ? "border-[#8f241c] text-[#8f241c]"
              : "border-transparent text-ink/45 hover:text-ink/80"
          }`}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

function Submit({ disabled, onClick, children, tone = "cinnabar" }: {
  disabled: boolean;
  onClick: () => void;
  children: React.ReactNode;
  tone?: "cinnabar" | "ink";
}) {
  return (
    <div>
      <button
        type="button"
        disabled={disabled}
        onClick={onClick}
        className={`w-full py-3.5 text-[13px] tracking-[0.42em] text-[#f1e9d8] transition-all ${
          disabled
            ? "cursor-not-allowed bg-[#17150f]/10 text-[#17150f]/30"
            : tone === "cinnabar"
              ? "bg-[#8f241c] hover:bg-[#7c1d16]"
              : "bg-[#17150f] hover:bg-[#2a271f]"
        }`}
      >
        {children}
      </button>
      {/* 按下之前就该知道什么会被发出去，而不是藏在免责声明里。
          字号/对比度按"读得清"调：看不清的告知等于没告知（ink/35 时截图里几乎空白）。 */}
      <p className="mt-3 text-[11px] leading-[1.9] tracking-[0.05em] text-ink/55">
        {PRIVACY_NOTE}
      </p>
    </div>
  );
}

/** 入口一：生辰 → 八字 + 紫微 + 本命盘 */
/**
 * 「承接上次」：上次那几条建议 + 你标的落地情况 + 这次先看哪块。
 *
 * 只有一处允许"因人而异"的地方，所以规则也写在这里给用户看：
 * 反馈只决定**先看哪一块**，不会改盘面、不会改已经生成的字、不会把凶的说轻。
 * 没有历史时整块不渲染——空壳会让人以为系统记住了什么。
 */
function CarryoverCard({ onPickFocus }: { onPickFocus: (focus: Focus) => void }) {
  const [data, setData] = useState<Carryover | null>(null);

  useEffect(() => {
    const id = clientId();
    if (!id) return;                       // 隐私模式：拿不到 id 就不假装有历史
    let alive = true;
    fetchCarryover(id).then((payload) => {
      if (alive) setData(payload);
    });
    return () => { alive = false; };
  }, []);

  if (!data?.has_data || !data.advice.length) return null;
  const marked = data.advice.filter((item) => item.verdict);
  const next = data.next_focus as Focus;

  return (
    <div className="border-l-[3px] border-[#8f241c]/50 pl-5">
      <p className="label">承接上次</p>
      <p className="mt-2 text-[12.5px] leading-[1.9] text-ink/60">
        上次（{FOCUS_LABEL[data.last_session?.focus as Focus] ?? "整体"}）给了
        {data.advice.length} 条建议，你标了 {marked.length} 条落地情况。
        {marked.length === 0 && " 这次会按原顺序来，标一下就能调整。"}
      </p>
      <ul className="mt-3 space-y-1.5">
        {data.advice.slice(0, 3).map((item) => (
          <li key={item.index} className="text-[11.5px] leading-[1.85] text-ink/50">
            <span className="text-ink/70">{item.do}</span>
            {item.verdict && (
              <span className="ml-2 text-[10px] tracking-[0.1em] text-[#8f241c]/80">
                {VERDICT_LABEL[item.verdict]}
              </span>
            )}
          </li>
        ))}
      </ul>
      {next && (
        <p className="mt-3 text-[11px] leading-[1.9] text-ink/40">
          {data.ranking[0]?.reason}
          <button type="button" onClick={() => onPickFocus(next)}
                  className="ml-2 border-b border-[#8f241c]/40 pb-0.5 text-[11px] tracking-[0.08em] text-[#8f241c] hover:border-[#8f241c]">
            改为先看{FOCUS_LABEL[next]}
          </button>
        </p>
      )}
    </div>
  );
}

export function BirthEntry({ onSubmit, initial }: {
  onSubmit: (input: ReadingInput) => void;
  /** 「改出生地」回来时带回上次填的内容：只改错的那一格，其余不用重填 */
  initial?: ReadingInput;
}) {
  const seed = (initial?.slots ?? {}) as Record<string, unknown>;
  const seedDate = typeof seed.birth_date === "string" ? seed.birth_date : "";
  const seedHour = typeof seed.hour === "number" ? seed.hour : null;
  const seedMinute = typeof seed.minute === "number" ? seed.minute : 0;
  const seedUnknown = initial ? seedHour === null : false;
  const seedTime = seedHour === null
    ? ""
    : `${String(seedHour).padStart(2, "0")}:${String(seedMinute).padStart(2, "0")}`;

  const [value, setValue] = useState<BirthFieldsValue>(() => ({
    date: seedDate, time: seedTime, unknownHour: seedUnknown,
    gender: (seed.gender as "male" | "female" | undefined) ?? "",
    city: typeof seed.birthplace === "string" ? seed.birthplace : "",
  }));
  const [focus, setFocus] = useState<Focus>(initial?.focus ?? "overall");

  return (
    <div className="space-y-8">
      <BirthFields value={value} onChange={setValue} idSuffix="self" />

      <CarryoverCard onPickFocus={setFocus} />

      <FocusRow value={focus} onChange={setFocus} />

      <Submit disabled={!birthReady(value)} onClick={() => onSubmit({
        mode: "chart",
        focus,
        slots: birthSlots(value),
      })}>
        起 盘
      </Submit>
    </div>
  );
}

/** 入口二：星座 → 太阳星座通用解读 */
export function SignEntry({
  onSubmit,
  onWantChart,
  initial,
}: {
  onSubmit: (input: ReadingInput) => void;
  onWantChart: () => void;
  initial?: ReadingInput;
}) {
  const seed = (initial?.slots ?? {}) as Record<string, unknown>;
  const [sign, setSign] = useState<string | null>(initial?.zodiac_sign ?? null);
  const [birthday, setBirthday] = useState(
    typeof seed.birth_date === "string" ? seed.birth_date : "");
  const [focus, setFocus] = useState<Focus>(initial?.focus ?? "overall");

  // 手填的日期先解析成 ISO 再认星座：直接 new Date("1990年5月20日") 在部分浏览器返回 Invalid
  const detected = useMemo(() => guessSign(parseBirthDate(birthday)), [birthday]);
  const active = detected ?? sign;

  return (
    <div className="space-y-8">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {SIGNS.map((item) => {
          const on = active === item.name;
          return (
            <button
              key={item.name}
              type="button"
              onClick={() => { setSign(item.name); setBirthday(""); }}
              className={`zodiac-card group ${on ? "is-active" : ""}`}
            >
              <span aria-hidden className="zodiac-glow" />
              <span className="glyph relative text-[23px]">{item.glyph}</span>
              <span className="relative mt-1.5 block font-serif text-[15px] tracking-[0.12em]">
                {item.name}
              </span>
              <span className="relative mt-1 block text-[10px] tracking-[0.1em] opacity-60">
                {item.element}象 · {item.modality}
              </span>
              <span className="relative mt-0.5 block text-[9.5px] tabular-nums opacity-40">
                {item.range}
              </span>
            </button>
          );
        })}
      </div>

      <div className="flex items-baseline gap-4 border-b pb-2">
        <span className="shrink-0 text-[11px] tracking-[0.24em] text-ink/45">出生日期</span>
        <span className="min-w-0 flex-1">
          <DateField value={birthday}
                     onChange={(next) => { setBirthday(next); setSign(null); }} />
        </span>
        <span className="shrink-0 text-[10.5px] tracking-[0.05em] text-ink/35">填了就自动认星座</span>
      </div>

      <FocusRow value={focus} onChange={setFocus} />

      <div className="space-y-3">
        <Submit disabled={!active} onClick={() => onSubmit({
          mode: "zodiac",
          focus,
          zodiac_sign: active,
          slots: birthday ? { birth_date: birthday } : {},
        })}>
          观 象
        </Submit>
        <p className="text-center text-[11.5px] tracking-[0.08em] text-ink/40">
          这是太阳星座的通用解读，不是你的本命盘。
          <button type="button" onClick={onWantChart}
                  className="ml-2 text-[#8f241c]/80 hover:text-[#8f241c]">
            补出生时辰算本命盘 ↑
          </button>
        </p>
      </div>
    </div>
  );
}

/** 入口三：塔罗 → 选一张问题卡 + 一档深度，然后抽牌 */
export function TarotEntry({ onSubmit, initial }: {
  onSubmit: (input: ReadingInput) => void;
  initial?: ReadingInput;
}) {
  const [tier, setTier] = useState<"quick" | "standard" | "deep">(initial?.tier ?? "standard");
  const [focus, setFocus] = useState<Focus>(initial?.focus ?? "overall");
  const [cardId, setCardId] = useState<string | null>(initial?.card_id ?? null);
  const [note, setNote] = useState(initial?.question ?? "");
  const [data, setData] = useState<TarotQuestions | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const noteRef = useRef<HTMLTextAreaElement | null>(null);

  // 问题卡由后端给（engine/tarot/questions.py）：前端不复制文案，也不复制"抽几张"的表。
  useEffect(() => {
    let alive = true;
    fetch(TAROT_QUESTIONS_URL)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((d: TarotQuestions) => { if (alive) setData(d); })
      .catch(() => { if (alive) setLoadFailed(true); });
    return () => { alive = false; };
  }, []);

  const cards = useMemo(
    () => (data?.cards ?? []).filter((c) => c.focus === focus),
    [data, focus],
  );
  const tiers = data?.tiers ?? TIER_FALLBACK;
  const canSubmit = cardId !== null || note.trim().length > 0;

  return (
    <div className="space-y-8">
      {/* 主题必须在卡片之前：它决定下面出现哪三张卡，放在下面等于让人先看再改 */}
      <div>
        <span className="mb-3 block text-[11px] tracking-[0.24em] text-ink/45">看哪个方向</span>
        <FocusRow value={focus} onChange={(f) => { setFocus(f); setCardId(null); }} />
      </div>

      <div>
        <span className="mb-3 block text-[11px] tracking-[0.24em] text-ink/45">你在问什么</span>
        <div className="grid gap-2.5 sm:grid-cols-3">
          {cards.map((card) => {
            const on = cardId === card.id;
            return (
              <button
                key={card.id}
                type="button"
                onClick={() => setCardId(card.id)}
                className={`border px-3.5 py-3 text-left transition-colors ${
                  on
                    ? "border-[#8f241c] bg-[#8f241c]/[0.05]"
                    : "border-[#8a7442]/35 hover:border-[#8a7442]/70"
                }`}
              >
                <span className={`block font-serif text-[14.5px] leading-[1.55] tracking-[0.04em] ${
                  on ? "text-[#8f241c]" : "text-ink/85"
                }`}>
                  {card.text}
                </span>
                <span className="mt-1 block text-[10px] leading-[1.6] tracking-[0.06em] text-ink/40">
                  {card.hint}
                </span>
              </button>
            );
          })}
          {cards.length === 0 && !loadFailed && (
            <p className="text-[12px] tracking-[0.08em] text-ink/40">正在取问题卡…</p>
          )}
          {loadFailed && (
            <p className="text-[12px] leading-[1.8] tracking-[0.06em] text-ink/45">
              问题卡没取到（后端未连上）。可以直接在下面写你的问题。
            </p>
          )}
        </div>
        <div className="mt-3 flex flex-wrap items-baseline gap-x-4 gap-y-2">
          <span className="text-[11.5px] tracking-[0.06em] text-ink/40">
            没有合适的？
          </span>
          <button
            type="button"
            onClick={() => { setCardId(null); noteRef.current?.focus(); }}
            className={`border-b pb-0.5 text-[12px] tracking-[0.1em] ${
              cardId === null ? "border-[#8f241c] text-[#8f241c]" : "border-transparent text-ink/50 hover:text-ink/80"
            }`}
          >
            自己写一个
          </button>
        </div>
      </div>

      <Field label={cardId ? "想补充一句？（可留空）" : "你的问题"}>
        <textarea
          ref={noteRef}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          rows={2}
          placeholder={cardId ? "比如时间、对象、已经发生的关键一件事" : "要不要接下这个新项目？"}
          className="w-full resize-none bg-transparent text-[15.5px] leading-[1.9] outline-none placeholder:text-ink/25"
        />
      </Field>

      <div>
        <span className="mb-3 block text-[11px] tracking-[0.24em] text-ink/45">看多深</span>
        <div className="flex flex-wrap items-baseline gap-x-8 gap-y-3">
          {tiers.map((item) => (
            <button key={item.value} type="button" onClick={() => setTier(item.value)}
                    title={item.note}
                    className={`border-b pb-1 text-[13.5px] tracking-[0.14em] transition-colors ${
                      tier === item.value
                        ? "border-[#8f241c] text-[#8f241c]"
                        : "border-transparent text-ink/45 hover:text-ink/80"
                    }`}>
              {item.label}
            </button>
          ))}
        </div>
        <p className="mt-2.5 text-[11px] leading-[1.7] tracking-[0.05em] text-ink/35">
          {tiers.find((t) => t.value === tier)?.note ?? ""}
        </p>
      </div>

      <Submit tone="ink" disabled={!canSubmit}
              onClick={() => onSubmit({
                mode: "tarot", focus, tier,
                card_id: cardId, question: note.trim(),
              })}>
        洗 牌 · 抽 牌
      </Submit>
    </div>
  );
}

function guessSign(iso: string | null): string | null {
  if (!iso) return null;
  const date = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return null;
  const month = date.getUTCMonth() + 1;
  const day = date.getUTCDate();
  // 与后端 engine/zodiac/knowledge.py 同一张表、同一套跨年判断（摩羯跨年）
  const ranges: [string, [number, number], [number, number]][] = [
    ["白羊", [3, 21], [4, 19]], ["金牛", [4, 20], [5, 20]], ["双子", [5, 21], [6, 21]],
    ["巨蟹", [6, 22], [7, 22]], ["狮子", [7, 23], [8, 22]], ["处女", [8, 23], [9, 22]],
    ["天秤", [9, 23], [10, 23]], ["天蝎", [10, 24], [11, 22]], ["射手", [11, 23], [12, 21]],
    ["摩羯", [12, 22], [1, 19]], ["水瓶", [1, 20], [2, 18]], ["双鱼", [2, 19], [3, 20]],
  ];
  const md: [number, number] = [month, day];
  const after = (from: [number, number]) =>
    md[0] > from[0] || (md[0] === from[0] && md[1] >= from[1]);
  const before = (to: [number, number]) =>
    md[0] < to[0] || (md[0] === to[0] && md[1] <= to[1]);
  for (const [name, begin, end] of ranges) {
    const inside = begin[0] <= end[0]
      ? after(begin) && before(end)
      : after(begin) || before(end);      // 摩羯跨年
    if (inside) return name;
  }
  return null;
}
