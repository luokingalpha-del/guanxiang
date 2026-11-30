/**
 * 起卦（梅花易数）的输入纯逻辑：方式、摇卦随机源、缺项判定、请求体拼装。
 *
 * 为什么单独成模块而不是写在入口组件里：这里有一条**错了不会报错、只会静默算错卦**
 * 的规则——摇卦六次结果自下而上（第一爻在卦的最下面）。与 `lib/birth.ts` 同一条理由：
 * 这类规则必须能被脚本断言，不能只靠肉眼看界面。
 *
 * 随机源：摇卦用浏览器本地 `crypto.getRandomValues`（三枚硬币，正面数 0–3 → 6/7/8/9）。
 * **不把随机交给服务端**：服务端重掷一次，等于「摇了一卦」这件事是假的（docs/50 §5.2）。
 * 掷出即定值，界面只负责显示与服务端只负责记录。
 */
import type { GuaMethod, GuaRequest } from "@/lib/reading";

export const GUA_METHODS: { value: GuaMethod; label: string; note: string }[] = [
  {
    value: "时间卦",
    label: "时间卦",
    note: "按起卦时刻取数：农历年支序 + 农历月 + 农历日 + 时支序（梅花本门）",
  },
  {
    value: "数字卦",
    label: "数字卦",
    note: "报两个数：上卦取余、下卦取余，两数（加第三个数）之和定动爻",
  },
  {
    value: "摇卦",
    label: "摇卦",
    note: "六次硬币，自下而上记录：6 老阴 / 7 少阳 / 8 少阴 / 9 老阳",
  },
];

/**
 * 每次摇卦的四种结果。值必须与 `engine/gua/meihua.py::throws_hexagram` 的取值逐字一致
 * （6/7/8/9）——这里改了界面，服务端会 422 并说"只能是 6/7/8/9"。
 */
export const THROW_OPTIONS: { value: number; label: string; faces: string }[] = [
  { value: 6, label: "老阴", faces: "0 正" },
  { value: 7, label: "少阳", faces: "1 正" },
  { value: 8, label: "少阴", faces: "2 正" },
  { value: 9, label: "老阳", faces: "3 正" },
];

/** 六爻的位次：自下而上第 1–6 爻。界面文案，不含算出来的东西。 */
export const LINE_POSITIONS = [1, 2, 3, 4, 5, 6];

export function throwLabel(value: number | null | undefined): string {
  const hit = THROW_OPTIONS.find((item) => item.value === value);
  return hit ? `${hit.label}（${hit.value}）` : "—";
}

/** 三枚硬币，正面记 1、背面记 0。`crypto.getRandomValues` 的字节 0–255 是均匀的，
 *  取最低位不引入偏差（256 是偶数）。拿不到 crypto 时**不退回** Math.random：
 *  那会让"摇"变成可预测的伪随机，还会静默发生。 */
export function randomFaces(count = 3): number[] {
  const bytes = new Uint8Array(count);
  if (typeof crypto === "undefined" || !crypto.getRandomValues) {
    throw new Error("这台浏览器拿不到 crypto.getRandomValues：无法在本地摇卦");
  }
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (byte) => byte & 1);
}

/**
 * 一次摇卦的结果：三枚硬币的正面数 0–3 → 6/7/8/9。
 * 传入 `faces` 只用于脚本断言映射（不发往服务端）。
 */
export function tossValue(faces?: number[]): number {
  const coins = faces ?? randomFaces(3);
  if (coins.length !== 3) throw new Error(`摇一爻要三枚硬币，收到 ${coins.length} 枚`);
  const heads = coins.reduce((sum, coin) => sum + (coin ? 1 : 0), 0);
  return 6 + heads;
}

const pad = (value: number) => String(value).padStart(2, "0");

/** 当前本地时间，形状与 `/api/gua` 的 `when` 一致（`YYYY-MM-DD HH:MM`）。
 *  默认值必须在挂载后才取（见入口组件）：服务端渲染时算一次、客户端再算一次，
 *  两次不一样就是 hydration 不一致。 */
export function nowStamp(date: Date = new Date()): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
    + ` ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export interface GuaForm {
  method: GuaMethod;
  /** `YYYY-MM-DD HH:MM`，取自 `<input type="datetime-local">`（已把 T 换成空格） */
  when: string;
  place: string;
  /** 数字卦：手填原样（可能是空串或"abc"），转换在 `guaNumbers` 里做 */
  numbers: [string, string, string];
  /** 摇卦：自下而上六次，未填为 null */
  throws: (number | null)[];
  question: string;
}

export function guaFormEmpty(method: GuaMethod = "时间卦"): GuaForm {
  return {
    method,
    when: "",
    place: "",
    numbers: ["", "", ""],
    throws: [null, null, null, null, null, null],
    question: "",
  };
}

/** `2026-11-30 15:22` 是否可读。只认这一种形状：服务端按它定农历日与时支。 */
export function guaWhenText(when: string): string {
  const text = (when ?? "").trim().replace("T", " ");
  const hit = text.match(/^(\d{4})-(\d{1,2})-(\d{1,2}) (\d{1,2}):(\d{2})$/);
  if (!hit) return "";
  const [, year, month, day, hour, minute] = hit;
  return `${year}-${pad(Number(month))}-${pad(Number(day))} ${pad(Number(hour))}:${minute}`;
}

/** 数字卦的两个（或三个）数：只接受整数，负号与大于 8 的数交给引擎取余。 */
export function guaNumbers(form: GuaForm): number[] | null {
  const raw = form.numbers.map((item) => item.trim());
  if (!raw[0] || !raw[1]) return null;
  const parsed: number[] = [];
  for (const item of raw) {
    if (!item) continue;                       // 第三个数可留空
    if (!/^-?\d{1,9}$/.test(item)) return null; // 小数、"1个"、空格夹汉字都不猜
    parsed.push(Number(item));
  }
  return parsed.length === 2 || parsed.length === 3 ? parsed : null;
}

/** 还缺哪些必填项（人话）。顺序与表单自上而下一致，读起来就是"从上往下还差什么"。 */
export function guaMissing(form: GuaForm): string[] {
  const missing: string[] = [];
  if (!guaWhenText(form.when)) missing.push("起卦时间");
  if (form.method === "数字卦" && !guaNumbers(form)) missing.push("两个数");
  if (form.method === "摇卦" && form.throws.some((value) => value === null)) {
    missing.push("六次摇卦记录");
  }
  return missing;
}

/** 缺项写成一句能读的话（提交按钮下面那行）。 */
export function guaMissingText(list: string[]): string {
  if (list.length === 0) return "";
  return `还差：${list.join("、")}。`;
}

/**
 * 拼出请求里的 `gua` 字段。缺项就返回 null——**不补默认值，不猜**：
 * 起卦是一次性的输入，补一个默认等于换了另一卦。
 */
export function guaPayload(form: GuaForm): GuaRequest | null {
  if (guaMissing(form).length > 0) return null;
  const when = guaWhenText(form.when);
  const payload: GuaRequest = { method: form.method, when, true_solar_time: true };
  const place = form.place.trim();
  if (place) payload.place = place;
  if (form.method === "数字卦") {
    const numbers = guaNumbers(form);
    if (numbers) payload.numbers = numbers;
  }
  if (form.method === "摇卦") {
    payload.throws = form.throws.map((value) => Number(value));
  }
  return payload;
}
