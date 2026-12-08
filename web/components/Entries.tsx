"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import LiveBazi from "@/components/LiveBazi";
import {
  FOCUS_OPTIONS, FOCUS_LABEL, PRIVACY_NOTE, TAROT_QUESTIONS_URL,
  type Focus, type ReadingInput, type TarotQuestions, type TierOption,
} from "@/lib/reading";
import {
  GUA_METHODS, LINE_POSITIONS, THROW_OPTIONS, guaFormEmpty, guaMissing, guaMissingText,
  guaPayload, guaWhenText, nowStamp, throwLabel, tossValue, type GuaForm,
} from "@/lib/gua";
import { VERDICT_LABEL, fetchCarryover, type Carryover } from "@/lib/api";
import { clientId } from "@/lib/client";
import {
  birthEmpty, birthMissing, birthReady, birthSlots, parseBirthDate,
  withTime, withUnknownHour,
  type BirthFieldsValue,
} from "@/lib/birth";
import PlacePicker from "@/components/PlacePicker";
import { useTheme } from "@/lib/theme";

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
      <span className="mb-2 block text-[12px] tracking-[0.16em] text-ink/50">{label}</span>
      <span className="block border-b pb-2 transition-colors focus-within:border-seal/50">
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
// 出生信息的纯逻辑（解析 / 缺失判定 / slots 换算 / 两个控件互斥）在 `lib/birth.ts`：
// 那些规则错了不会报错，只会安静算错盘，所以要能被脚本断言，不能只靠看界面。
export type { BirthFieldsValue };
export { birthEmpty, birthMissing, birthReady, birthSlots };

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
        <span className="mt-2 flex items-baseline gap-3 text-[11.5px] tracking-[0.08em]">
          {([["solar", "公历"], ["lunar", "农历"]] as const).map(([key, label]) => (
            <button key={key} type="button"
                    onClick={() => patch({ calendar: key })}
                    className={`border-b pb-0.5 transition-colors ${
                      value.calendar === key
                        ? "border-seal text-seal"
                        : "border-transparent text-ink/35 hover:text-ink/70"
                    }`}>
              {label}
            </button>
          ))}
          {value.calendar === "lunar" && (
            <button type="button" onClick={() => patch({ leap: !value.leap })}
                    className={`ml-2 border-b pb-0.5 transition-colors ${
                      value.leap
                        ? "border-seal text-seal"
                        : "border-transparent text-ink/30 hover:text-ink/60"
                    }`}>
              闰月
            </button>
          )}
        </span>
      </Field>
      <Field label="出生时刻">
        <span className="flex items-baseline gap-3">
          {/* 填了时刻就**以时刻为准**：onChange 顺手关掉「时辰未知」。
              以前两个控件各管各的，点过开关之后输入框里还留着时间，
              排盘却按 L3 走三柱——界面上看不出按哪个算（用户实测踩到）。 */}
          <input type="time" value={value.time}
                 onChange={(e) => patch(withTime(value, e.target.value))}
                 className={`w-full bg-transparent text-[15px] outline-none ${
                   value.unknownHour ? "opacity-40" : ""}`} />
          <button type="button"
                  onClick={() => patch(withUnknownHour(value))}
                  className={`shrink-0 border-b pb-0.5 text-[12px] tracking-wide transition-colors ${
                    value.unknownHour
                      ? "border-seal text-seal"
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
                        ? "border-seal text-seal"
                        : "border-transparent text-ink/45 hover:text-ink/80"
                    }`}>
              {label}
            </button>
          ))}
        </span>
      </Field>
      <Field label="出生地（省 · 市 · 区县）">
        <PlacePicker value={value.city} onChange={(city) => patch({ city })} />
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
        <span className="mt-1.5 block text-[11.5px] leading-relaxed text-seal">
          这个日期读不出来。写成 1990-05-20、1990/5/20 或 1990年5月20日都行。
        </span>
      )}
    </>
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
              ? "border-seal text-seal"
              : "border-transparent text-ink/45 hover:text-ink/80"
          }`}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

function Submit({ disabled, onClick, children, tone = "cinnabar", note = PRIVACY_NOTE }: {
  disabled: boolean;
  onClick: () => void;
  children: React.ReactNode;
  tone?: "cinnabar" | "ink";
  /** 出站说明：起卦发的不是生辰，用同一句会说反（见 GuaEntry） */
  note?: string;
}) {
  return (
    <div>
      <button
        type="button"
        disabled={disabled}
        onClick={onClick}
        className={`w-full py-3.5 text-[13px] tracking-[0.42em] transition-all ${
          disabled
            ? "cursor-not-allowed bg-ink/10 text-ink/30"
            : tone === "cinnabar"
              ? "bg-seal text-[#f1e9d8] hover:bg-[#7c1d16]"
              : "bg-ink text-paper hover:bg-ink/90"
        }`}
      >
        {children}
      </button>
      {/* 按下之前就该知道什么会被发出去，而不是藏在免责声明里。
          字号/对比度按"读得清"调：看不清的告知等于没告知（ink/35 时截图里几乎空白）。 */}
      <p className="mt-3 text-[12px] leading-[1.9] tracking-[0.03em] text-ink/60">
        {note}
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
    <div className="border-l-[3px] border-seal/50 pl-5">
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
              <span className="ml-2 text-[11.5px] tracking-[0.06em] text-seal/85">
                {VERDICT_LABEL[item.verdict]}
              </span>
            )}
          </li>
        ))}
      </ul>
      {next && (
        <p className="mt-3 text-[12px] leading-[1.9] text-ink/45">
          {data.ranking[0]?.reason}
          <button type="button" onClick={() => onPickFocus(next)}
                  className="ml-2 border-b border-seal/40 pb-0.5 text-[12px] tracking-[0.06em] text-seal hover:border-seal">
            改为先看{FOCUS_LABEL[next]}
          </button>
        </p>
      )}
    </div>
  );
}

export function BirthEntry({ onSubmit, initial, systems }: {
  onSubmit: (input: ReadingInput) => void;
  /** 「改出生地」回来时带回上次填的内容：只改错的那一格，其余不用重填 */
  initial?: ReadingInput;
  /**
   * 这次要看哪几套盘（P5-101）。
   * 默认 `["bazi","ziwei"]`：生辰测算给的是中式两套，星盘不该混进来。
   * 从「星座 → 补生辰算本命盘」进来时传 `["astro"]`：那一路就是升级成星盘。
   */
  systems?: ("bazi" | "ziwei" | "astro")[];
}) {
  useTheme("chart");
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
    calendar: (seed.calendar_type as "solar" | "lunar" | undefined) ?? "solar",
    leap: Boolean(seed.is_leap_month),
  }));
  const [focus, setFocus] = useState<Focus>(initial?.focus ?? "overall");

  // 实时四柱：日期 + 时刻 + 性别齐了就排。缺哪样就写哪样——
  // 静默等待会让人以为"填完了但没反应"，而实际上只是少点了一个性别。
  const missing = birthMissing(value);
  const liveSlots = missing.length === 0 ? birthSlots(value) : null;

  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
      <div className="lg:col-start-1 lg:row-start-1">
        <BirthFields value={value} onChange={setValue} idSuffix="self" />
      </div>

      {/* 移动端：紧跟在「出生地」之后，正好是刚填完时辰的位置；
          桌面端：移到右栏并吸顶（row-span-2），填表时一直看得见。
          只挂一个实例——挂两个（移动一份、桌面一份）会重复请求排盘。 */}
      <aside className="lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:sticky lg:top-24">
        <LiveBazi slots={liveSlots} missing={missing} />
      </aside>

      <div className="space-y-8 lg:col-start-1 lg:row-start-2">
        <CarryoverCard onPickFocus={setFocus} />

        <FocusRow value={focus} onChange={setFocus} />

        <Submit disabled={!birthReady(value)} onClick={() => onSubmit({
          mode: "chart",
          focus,
          slots: birthSlots(value),
          systems: systems ?? ["bazi", "ziwei"],
        })}>
          起 盘
        </Submit>
      </div>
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
  useTheme("zodiac");
  const seed = (initial?.slots ?? {}) as Record<string, unknown>;
  const [sign, setSign] = useState<string | null>(initial?.zodiac_sign ?? null);
  const [birthday, setBirthday] = useState(
    typeof seed.birth_date === "string" ? seed.birth_date : "");
  const [focus, setFocus] = useState<Focus>(initial?.focus ?? "overall");

  // 手填的日期先解析成 ISO 再认星座：直接 new Date("1990年5月20日") 在部分浏览器返回 Invalid
  const detected = useMemo(() => guessSign(parseBirthDate(birthday)), [birthday]);
  const active = detected ?? sign;
  const meta = SIGNS.find((item) => item.name === active);

  return (
    <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_290px]">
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
          只知道太阳星座（十二分之一），不是本命盘。
          <button type="button" onClick={onWantChart}
                  className="ml-2 text-seal/80 hover:text-seal">
            补出生时辰算本命盘 ↑
          </button>
        </p>
      </div>
      </div>

      <aside className="hidden border-l border-ink/15 pl-8 lg:block">
        {meta ? (
          <div className="sticky top-8">
            <span aria-hidden className="glyph block text-[104px] leading-none text-accent">
              {meta.glyph}
            </span>
            <p className="mt-4 font-serif text-[26px] tracking-[0.16em]">{meta.name}</p>
            <p className="mt-1 text-[11px] tracking-[0.18em] text-ink/40">{meta.range}</p>
            <dl className="mt-8 space-y-3 text-[11.5px]">
              <div className="flex items-baseline justify-between border-t border-ink/10 pt-2">
                <dt className="text-ink/40">元素</dt><dd>{meta.element}</dd>
              </div>
              <div className="flex items-baseline justify-between border-t border-ink/10 pt-2">
                <dt className="text-ink/40">模式</dt><dd>{meta.modality}</dd>
              </div>
              <div className="flex items-baseline justify-between border-t border-ink/10 pt-2">
                <dt className="text-ink/40">区间</dt><dd>{meta.range}</dd>
              </div>
            </dl>
          </div>
        ) : (
          <p className="text-[12px] leading-[1.9] text-ink/35">选一个星座，这里会亮起它的符号。</p>
        )}
      </aside>
    </div>
  );
}

/** 入口三：塔罗 → 选一张问题卡 + 一档深度，然后抽牌 */
export function TarotEntry({ onSubmit, initial, onTierChange }: {
  onSubmit: (input: ReadingInput) => void;
  initial?: ReadingInput;
  /** 把当前档位交给外层，右栏的牌阵预览跟着变 */
  onTierChange?: (tier: "quick" | "standard" | "deep") => void;
}) {
  useTheme("tarot");
  const [tier, setTier] = useState<"quick" | "standard" | "deep">(initial?.tier ?? "standard");
  useEffect(() => { onTierChange?.(tier); }, [tier, onTierChange]);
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
                    ? "border-seal bg-seal/[0.05]"
                    : "border-accent/35 hover:border-accent/70"
                }`}
              >
                <span className={`block font-serif text-[14.5px] leading-[1.55] tracking-[0.04em] ${
                  on ? "text-seal" : "text-ink/85"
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
              cardId === null ? "border-seal text-seal" : "border-transparent text-ink/50 hover:text-ink/80"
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
                        ? "border-seal text-seal"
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

/** 起卦面板的出站说明：说的不是生辰，别沿用生辰那句（四柱/农历会把体系搅在一起）。 */
const GUA_PRIVACY_NOTE =
  "起卦由本地引擎算；生成解读时，卦象与你所问的这件事会发送给模型服务商。"
  + "起卦时间与地点会一并发送（它们决定时支与农历取数）。";

/**
 * 入口四：起卦（梅花易数）。
 *
 * 三件事按顺序说清：**怎么起卦 → 这一卦要什么输入 → 问的是哪一件事**。
 * 只有最后一项必填：一卦只回答一件事，空着就不该起卦（后端也会 422）。
 *
 * 摇卦的随机源在浏览器本地（三枚硬币 → 6/7/8/9），**不把随机交给服务端**：
 * 服务端重掷一次，「摇了一卦」就是假的（docs/50 §5.2）。掷出的值立刻显示，
 * 想改成真硬币掷出来的结果也行——界面只做记录，不改写。
 */
export function GuaEntry({ onSubmit, initial }: {
  onSubmit: (input: ReadingInput) => void;
  initial?: ReadingInput;
}) {
  useTheme("gua");
  const seed = initial?.gua;
  const [form, setForm] = useState<GuaForm>(() => ({
    ...guaFormEmpty(seed?.method ?? "时间卦"),
    when: seed?.when ?? "",
    place: seed?.place ?? "",
    numbers: seed?.numbers
      ? [String(seed.numbers[0] ?? ""), String(seed.numbers[1] ?? ""),
         String(seed.numbers[2] ?? "")]
      : ["", "", ""],
    throws: seed?.throws?.length === 6 ? [...seed.throws] : [null, null, null, null, null, null],
    question: initial?.question ?? "",
  }));
  /** 哪些爻是本地掷出来的：显示用，不改值。手点会把它关掉（记录真硬币） */
  const [tossed, setTossed] = useState<boolean[]>([false, false, false, false, false, false]);
  const [tossError, setTossError] = useState("");

  // 起卦时间默认"现在"。只能在挂载后取：服务端渲染时算一次、客户端再算一次，
  // 两次不一样就是 hydration 不一致（而且服务端算出的"现在"本身也没有意义）。
  useEffect(() => {
    setForm((prev) => (prev.when ? prev : { ...prev, when: nowStamp() }));
  }, []);

  const patch = (part: Partial<GuaForm>) => setForm((prev) => ({ ...prev, ...part }));
  const missing = guaMissing(form);
  const question = form.question.trim();
  const ready = missing.length === 0 && question.length > 0;
  const nextEmpty = form.throws.findIndex((value) => value === null);

  /** 掷下一爻：自下而上填第一个空位 */
  const toss = () => {
    if (nextEmpty < 0) return;
    try {
      const value = tossValue();
      setTossError("");
      const throws = [...form.throws];
      throws[nextEmpty] = value;
      const marks = [...tossed];
      marks[nextEmpty] = true;
      setTossed(marks);
      patch({ throws });
    } catch (error) {
      setTossError((error as Error).message);
    }
  };

  const setThrow = (index: number, value: number) => {
    const throws = [...form.throws];
    throws[index] = value;
    const marks = [...tossed];
    marks[index] = false;
    setTossed(marks);
    patch({ throws });
  };

  const resetThrows = () => {
    setTossed([false, false, false, false, false, false]);
    setTossError("");
    patch({ throws: [null, null, null, null, null, null] });
  };

  const method = GUA_METHODS.find((item) => item.value === form.method);

  return (
    <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_290px]">
      <div className="space-y-8">
      <div>
        <span className="mb-3 block text-[11px] tracking-[0.24em] text-ink/45">怎么起卦</span>
        <div className="flex flex-wrap items-baseline gap-x-7 gap-y-3">
          {GUA_METHODS.map((item) => (
            <button key={item.value} type="button"
                    onClick={() => patch({ method: item.value })}
                    className={`border-b pb-1 text-[13.5px] tracking-[0.14em] transition-colors ${
                      form.method === item.value
                        ? "border-seal text-seal"
                        : "border-transparent text-ink/45 hover:text-ink/80"
                    }`}>
              {item.label}
            </button>
          ))}
        </div>
        <p className="mt-2.5 text-[11px] leading-[1.75] tracking-[0.05em] text-ink/35">
          {method?.note ?? ""}
        </p>
      </div>

      {/* 起卦时间与地点三种方式都要：时支与农历日由它们定，缺了后端直接 422，
          界面不能替用户默默补一个"现在"（那样一卦就换了一卦） */}
      <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
        <Field label="起卦时间">
          <input type="datetime-local"
                 value={form.when.replace(" ", "T")}
                 onChange={(e) => patch({ when: e.target.value.replace("T", " ") })}
                 className="w-full bg-transparent text-[15px] tabular-nums outline-none" />
          {form.when && !guaWhenText(form.when) && (
            <span className="mt-1.5 block text-[11.5px] leading-relaxed text-seal">
              这个时刻读不出来。写成 2026-11-30 15:22 这样（日期 + 时:分）。
            </span>
          )}
        </Field>
        <Field label="起卦地点（算真太阳时用）">
          <PlacePicker value={form.place} onChange={(place) => patch({ place })} />
        </Field>
      </div>

      {form.method === "数字卦" && (
        <div>
          <span className="mb-3 block text-[11px] tracking-[0.24em] text-ink/45">
            报几个数
          </span>
          <div className="grid grid-cols-3 gap-x-5">
            {([0, 1, 2] as const).map((index) => (
              <Field key={index}
                     label={index === 0 ? "第一个数" : index === 1 ? "第二个数" : "第三个（可选）"}>
                <input type="text" inputMode="numeric"
                       value={form.numbers[index]}
                       onChange={(e) => {
                         const numbers = [...form.numbers] as [string, string, string];
                         numbers[index] = e.target.value;
                         patch({ numbers });
                       }}
                       placeholder={index === 2 ? "留空" : "?"}
                       className="w-full bg-transparent text-[15px] tabular-nums outline-none placeholder:text-ink/25" />
              </Field>
            ))}
          </div>
          <p className="mt-2.5 text-[11px] leading-[1.75] tracking-[0.05em] text-ink/35">
            随手想到的整数即可，不必凑成吉数；取数规则会在起卦后写清。
          </p>
        </div>
      )}

      {form.method === "摇卦" && (
        <div>
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-5 gap-y-2">
            <span className="text-[11px] tracking-[0.24em] text-ink/45">
              六次摇卦记录 · 自下而上
            </span>
            <span className="flex flex-wrap items-baseline gap-x-5 gap-y-2 text-[11.5px]">
              <button type="button" onClick={toss} disabled={nextEmpty < 0}
                      className={`border-b pb-0.5 tracking-[0.1em] transition-colors
                                  disabled:cursor-not-allowed disabled:border-transparent
                                  disabled:text-ink/25 ${
                        nextEmpty < 0
                          ? "border-transparent text-ink/25"
                          : "border-seal/50 text-seal hover:border-seal"
                      }`}>
                {nextEmpty < 0 ? "六爻已满" : `掷一次（第 ${nextEmpty + 1} 爻）`}
              </button>
              <button type="button" onClick={resetThrows}
                      className="text-ink/40 transition-colors hover:text-seal">
                全部重来
              </button>
            </span>
          </div>

          {/* 第 6 爻在最上：与卦象卡的画法一致，免得读者以为第 1 爻在最上面 */}
          <ol className="border-t rule">
            {[...LINE_POSITIONS].reverse().map((position) => {
              const index = position - 1;
              const value = form.throws[index];
              return (
                <li key={position}
                    className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b rule py-2.5">
                  <span className="w-14 shrink-0 text-[11px] tracking-[0.1em] text-ink/40">
                    第 {position} 爻
                  </span>
                  <span className="flex min-w-0 flex-wrap items-baseline gap-x-4 gap-y-1.5">
                    {THROW_OPTIONS.map((option) => (
                      <button key={option.value} type="button"
                              onClick={() => setThrow(index, option.value)}
                              title={option.faces}
                              className={`border-b pb-0.5 text-[13px] tracking-[0.06em] transition-colors ${
                                value === option.value
                                  ? "border-seal text-seal"
                                  : "border-transparent text-ink/45 hover:text-ink/80"
                              }`}>
                        {option.label}
                        <span className="ml-0.5 text-[10.5px] opacity-60">{option.value}</span>
                      </button>
                    ))}
                  </span>
                  <span className="ml-auto flex items-baseline gap-3 text-[10.5px]">
                    {value !== null && (
                      <span className="tabular-nums text-ink/45">{throwLabel(value)}</span>
                    )}
                    {tossed[index] && (
                      <span className="text-seal/70">本地掷出</span>
                    )}
                  </span>
                </li>
              );
            })}
          </ol>

          <p className="mt-2.5 text-[11px] leading-[1.75] tracking-[0.05em] text-ink/35">
            「掷一次」用本机加密随机数掷三枚硬币，正面数 0–3 对应
            老阴 6 / 少阳 7 / 少阴 8 / 老阳 9——掷出即定值，服务端只记录、不重掷。
            用真硬币掷的，照着手点即可。
          </p>
          {tossError && (
            <p className="mt-2 text-[11.5px] leading-relaxed text-seal">{tossError}</p>
          )}
        </div>
      )}

      <Field label="所问之事">
        <textarea value={form.question} rows={2}
                  onChange={(e) => patch({ question: e.target.value })}
                  placeholder="这份工作要不要接"
                  className="w-full resize-none bg-transparent text-[15.5px] leading-[1.9] outline-none placeholder:text-ink/25" />
      </Field>
      {question.length === 0 && (
        <p className="text-[11.5px] leading-[1.85] text-seal/80">
          一卦只回答一件事：写上你要问的那一件（例如「这份工作要不要接」）。空着不起卦。
        </p>
      )}

      {missing.length > 0 && (
        <p className="text-[11.5px] leading-[1.85] text-ink/45">{guaMissingText(missing)}</p>
      )}

      <Submit disabled={!ready} note={GUA_PRIVACY_NOTE}
              onClick={() => {
                const gua = guaPayload(form);
                if (!gua) return;
                // 一卦一事：不送 focus「整体」，那会让后端把它当通用运势写
                onSubmit({ mode: "gua", focus: "overall", question, gua });
              }}>
        起 卦
      </Submit>
      </div>

      <aside className="hidden border-l border-ink/15 pl-8 lg:block">
        <p className="text-[11px] tracking-[0.24em] text-ink/35">六爻</p>
        <div className="mt-5 space-y-3">
          {["上", "五", "四", "三", "二", "初"].map((position) => (
            <div key={position} className="flex items-center gap-3">
              <span className="w-6 shrink-0 text-right text-[10px] text-ink/30">{position}</span>
              <span className="h-px flex-1 border-b border-dashed border-ink/25" />
            </div>
          ))}
        </div>
        <p className="mt-4 text-[10.5px] leading-[1.8] text-ink/35">
          起卦后这里画出阴阳与动爻。
        </p>
        <dl className="mt-7 space-y-2 text-[11px]">
          <div className="flex items-baseline justify-between border-t border-ink/10 pt-2">
            <dt className="text-ink/40">方式</dt><dd>{method?.label ?? "—"}</dd>
          </div>
          <div className="flex items-baseline justify-between border-t border-ink/10 pt-2">
            <dt className="text-ink/40">时间</dt><dd>{form.when || "—"}</dd>
          </div>
          <div className="flex items-baseline justify-between border-t border-ink/10 pt-2">
            <dt className="text-ink/40">地点</dt><dd className="text-right">{form.place || "—"}</dd>
          </div>
        </dl>
      </aside>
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

/**
 * 塔罗入口右栏：按当前档位显示牌阵位（不抽牌、不显示牌面）。
 * 牌背用公版纹样（`web/public/patterns/`），与阅读页是同一份材质。
 */
export function TarotPreview({ tier }: { tier: "quick" | "standard" | "deep" }) {
  const positions = tier === "quick"
    ? ["此刻"]
    : tier === "standard"
      ? ["过去", "现在", "未来"]
      : ["一", "二", "三", "四", "五"];
  return (
    <div className="hidden lg:block">
      <p className="text-[11px] tracking-[0.24em] text-ink/35">牌阵</p>
      <div className="mt-4 flex flex-wrap gap-3">
        {positions.map((position, index) => (
          <div key={`${position}-${index}`}
               className="relative h-[124px] w-[84px] overflow-hidden border border-accent/45
                          bg-[url('/patterns/grammar-ornament.jpg')] bg-cover bg-center">
            <span aria-hidden className="absolute inset-0 bg-[#140d18]/60" />
            <span aria-hidden className="absolute inset-[6px] border border-accent/25" />
            <span aria-hidden className="absolute inset-x-0 bottom-0 h-1/2 bg-gradient-to-t from-[#140d18] to-transparent" />
            {tier !== "deep" && (
              <span className="absolute inset-x-0 bottom-2 text-center text-[9px]
                               tracking-[0.2em] text-ink/90">{position}</span>
            )}
          </div>
        ))}
      </div>
      {tier === "deep" && (
        <p className="mt-3 text-[10.5px] leading-relaxed text-ink/35">
          更深一层按问题定牌阵，张数会变。
        </p>
      )}
    </div>
  );
}




