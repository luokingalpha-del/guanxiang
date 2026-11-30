/**
 * 出生信息的纯逻辑：解析、缺失判定、slots 换算、两个控件的互斥。
 *
 * 从 `Entries.tsx` 抽出来的原因：这些规则**错了不会报错**，只会安静地算错盘。
 * 实测踩到过一次——用户填了 06:30，又点过「时辰未知」，于是排盘按 L3 走三柱，
 * 界面上那个灰掉的时间看起来仍像"已填好"。这类状态矛盾必须能被脚本断言，
 * 而不能只靠人眼看界面（`_tools/check_birth.mjs`）。
 *
 * 这里不引 React，也不做任何渲染：只有函数。
 * 日期解析也放在这里：它和"有没有时刻"一起决定排几柱，拆到两个文件
 * 容易出现只改一半（`places.ts` 转发导出，调用点不变）。
 */

export interface BirthFieldsValue {
  /** 原样保留用户输入（公历或农历），解析在 parseBirthDate 里做 */
  date: string;
  time: string;
  unknownHour: boolean;
  gender: "male" | "female" | "";
  city: string;
  /** 生日是公历还是农历。老一辈多半只记农历，界面上不给选等于逼用户自己换算 */
  calendar: "solar" | "lunar";
  /** 农历闰月：同一个月有两个（2020 闰四月），差近一个月，四柱整轮换 */
  leap: boolean;
}

/** 时刻是否可用：必须是 `HH:MM`。`<input type="time">` 给的就是这个形状。 */
export function hasTime(v: BirthFieldsValue): boolean {
  return !v.unknownHour && /^\d{2}:\d{2}$/.test(v.time);
}

/**
 * 用户改了时刻 → **以时刻为准**，顺手关掉「时辰未知」。
 *
 * 两个控件过去各管各的：点了开关之后输入框里还留着时间，排盘却按 L3 走。
 * 规则改成一句可断言的话：时刻非空就不存在"时辰未知"。
 * 清空时刻（退格删掉）则回到未知态，而不是留一个空字符串让 slots 去猜。
 */
export function withTime(v: BirthFieldsValue, time: string): BirthFieldsValue {
  return { ...v, time, unknownHour: time === "" };
}

/**
 * 点「时辰未知」：开 → 清空时刻（不留残值）；关 → 等用户重新填。
 *
 * 清空是必须的：留着 06:30 又标"未知"，用户无从判断到底按哪个算，
 * 而盘上少了时柱是**看不见的损失**（三柱也能出解读）。
 */
export function withUnknownHour(v: BirthFieldsValue): BirthFieldsValue {
  return v.unknownHour
    ? { ...v, unknownHour: false }
    : { ...v, unknownHour: true, time: "" };
}

export function birthEmpty(): BirthFieldsValue {
  return { date: "", time: "12:00", unknownHour: false, gender: "", city: "",
           calendar: "solar", leap: false };
}

/** 还缺哪些必填项（人话），实时四柱用它写空白态，不再静默等。 */
export function birthMissing(v: BirthFieldsValue): string[] {
  const missing: string[] = [];
  if (!parseBirthDate(v.date)) missing.push("出生日期");
  if (!hasTime(v)) missing.push("出生时刻");
  if (!v.gender) missing.push("性别");
  return missing;
}

export function birthReady(v: BirthFieldsValue): boolean {
  return Boolean(parseBirthDate(v.date)) && v.gender !== "" && hasTime(v);
}

/** 与 `/api/chart`、`/api/synastry` 同形的 slots：没有可用时刻 → L3，且不带小时。 */
export function birthSlots(v: BirthFieldsValue) {
  const known = hasTime(v);
  return {
    birth_date: parseBirthDate(v.date) ?? v.date,
    hour: known ? Number(v.time.slice(0, 2)) : null,
    minute: known ? Number(v.time.slice(3, 5) || 0) : 0,
    time_precision: known ? "L0" : "L3",
    gender: v.gender,
    birthplace: v.city || null,
    calendar_type: v.calendar,
    // 公历没有"闰月"这回事：只在这确实是农历时才发，避免给引擎塞矛盾输入
    is_leap_month: v.calendar === "lunar" ? v.leap : false,
  };
}

export function parseBirthDate(raw: string): string | null {
  const text = (raw ?? "").trim();
  if (!text) return null;

  let year = 0;
  let month = 0;
  let day = 0;

  const compact = text.match(/^(\d{4})(\d{2})(\d{2})$/);
  const separated = text.match(/^(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*日?$/);
  const chinese = text.match(/^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})$/);

  if (compact) {
    year = Number(compact[1]); month = Number(compact[2]); day = Number(compact[3]);
  } else if (separated) {
    year = Number(separated[1]); month = Number(separated[2]); day = Number(separated[3]);
  } else if (chinese) {
    year = Number(chinese[1]); month = Number(chinese[2]); day = Number(chinese[3]);
  } else {
    return null;
  }

  if (year < 1600 || year > 2100) return null;
  if (month < 1 || month > 12) return null;
  if (day < 1 || day > 31) return null;
  // 闰年与月长交给 Date 判定：回读三个字段，任何一处被"进位"就说明日期不存在
  const probe = new Date(Date.UTC(year, month - 1, day));
  if (probe.getUTCFullYear() !== year
      || probe.getUTCMonth() !== month - 1
      || probe.getUTCDate() !== day) {
    return null;
  }
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${year}-${pad(month)}-${pad(day)}`;
}
