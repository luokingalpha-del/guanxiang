"use client";

import { useMemo, useState } from "react";
import { FOCUS_OPTIONS, type Focus, type ReadingInput } from "@/lib/reading";

/* 符号取 Unicode 黄道十二宫标准符号；元素与宫位类型与 engine/zodiac/knowledge.py 同一口径 */
const SIGNS: { name: string; glyph: string; range: string; element: string; modality: string }[] = [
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
const CITIES = ["北京", "上海", "广州", "深圳", "杭州", "成都", "武汉", "西安",
                "南京", "重庆", "天津", "苏州", "长沙", "青岛", "沈阳"];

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
  );
}

/** 入口一：生辰 → 八字 + 紫微 + 本命盘 */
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

  const [date, setDate] = useState(seedDate);
  const [time, setTime] = useState(seedTime);
  const [unknownHour, setUnknownHour] = useState(seedUnknown);
  const [gender, setGender] = useState<"male" | "female" | "">(
    (seed.gender as "male" | "female" | undefined) ?? "",
  );
  const [city, setCity] = useState(typeof seed.birthplace === "string" ? seed.birthplace : "");
  const [focus, setFocus] = useState<Focus>(initial?.focus ?? "overall");

  const ready = Boolean(date && gender && (unknownHour || time));

  return (
    <div className="space-y-8">
      <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
        <Field label="出生日期">
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)}
                 className="w-full bg-transparent text-[15px] outline-none" />
        </Field>
        <Field label="出生时刻">
          <span className="flex items-baseline gap-3">
            <input type="time" value={time} disabled={unknownHour}
                   onChange={(e) => setTime(e.target.value)}
                   className="w-full bg-transparent text-[15px] outline-none disabled:opacity-30" />
            <button type="button" onClick={() => setUnknownHour((v) => !v)}
                    className={`shrink-0 border-b pb-0.5 text-[11px] tracking-wide transition-colors ${
                      unknownHour
                        ? "border-[#8f241c] text-[#8f241c]"
                        : "border-transparent text-ink/35 hover:text-ink/70"
                    }`}>
              时辰未知
            </button>
          </span>
        </Field>
        <Field label="性别">
          <span className="flex items-baseline gap-7">
            {([["male", "男"], ["female", "女"]] as const).map(([value, label]) => (
              <button key={value} type="button" onClick={() => setGender(value)}
                      className={`border-b pb-0.5 text-[15px] tracking-[0.2em] transition-colors ${
                        gender === value
                          ? "border-[#8f241c] text-[#8f241c]"
                          : "border-transparent text-ink/45 hover:text-ink/80"
                      }`}>
                {label}
              </button>
            ))}
          </span>
        </Field>
        <Field label="出生城市">
          <input list="cities" value={city} onChange={(e) => setCity(e.target.value)}
                 placeholder="北京" className="w-full bg-transparent text-[15px] outline-none placeholder:text-ink/25" />
          <datalist id="cities">
            {CITIES.map((name) => <option key={name} value={name} />)}
          </datalist>
        </Field>
      </div>

      <FocusRow value={focus} onChange={setFocus} />

      <Submit disabled={!ready} onClick={() => onSubmit({
        mode: "chart",
        focus,
        slots: {
          birth_date: date,
          hour: unknownHour ? null : Number(time.slice(0, 2)),
          minute: unknownHour ? 0 : Number(time.slice(3, 5) || 0),
          time_precision: unknownHour ? "L3" : "L0",
          gender,
          birthplace: city || null,
          calendar_type: "solar",
        },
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

  const detected = useMemo(() => guessSign(birthday), [birthday]);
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

      <div className="flex items-center gap-4 border-b pb-2">
        <input type="date" value={birthday} aria-label="出生日期"
               onChange={(e) => { setBirthday(e.target.value); setSign(null); }}
               className="bg-transparent text-[14px] outline-none" />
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

/** 入口三：塔罗 → 抽牌 */
export function TarotEntry({ onSubmit, initial }: {
  onSubmit: (input: ReadingInput) => void;
  initial?: ReadingInput;
}) {
  const [question, setQuestion] = useState(initial?.question ?? "");
  const [spread, setSpread] = useState(initial?.spread ?? "three");
  const [focus, setFocus] = useState<Focus>(initial?.focus ?? "overall");

  return (
    <div className="space-y-8">
      <Field label="你的问题">
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          rows={3}
          placeholder="要不要接下这个新项目？"
          className="w-full resize-none bg-transparent text-[16px] leading-[1.9] outline-none placeholder:text-ink/25"
        />
      </Field>

      <div className="flex flex-wrap items-baseline gap-x-8 gap-y-3">
        {[["single", "单张 · 直给"], ["three", "三张 · 过去现在未来"]].map(([value, label]) => (
          <button key={value} type="button" onClick={() => setSpread(value)}
                  className={`border-b pb-1 text-[13.5px] tracking-[0.14em] transition-colors ${
                    spread === value
                      ? "border-[#8f241c] text-[#8f241c]"
                      : "border-transparent text-ink/45 hover:text-ink/80"
                  }`}>
            {label}
          </button>
        ))}
      </div>

      <FocusRow value={focus} onChange={setFocus} />

      <Submit tone="ink" disabled={!question.trim()}
              onClick={() => onSubmit({ mode: "tarot", focus, question, spread })}>
        洗 牌 · 抽 牌
      </Submit>
    </div>
  );
}

function guessSign(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  const month = date.getMonth() + 1;
  const day = date.getDate();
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
