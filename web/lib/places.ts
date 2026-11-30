/**
 * 出生日期与出生地的输入处理。
 *
 * 两件事都是"用户会怎么写"，而不是"我们想让他怎么写"：
 *
 * 1. **日期手填**。`<input type="date">` 在桌面端要一层层点日历，填 1990 年得翻 400 多下；
 *    手机端又常弹成全屏滚轮。用户手里明明有"1990年5月20日"这张纸，却要跟控件较劲。
 *    这里接受几种常见写法，解析成 `YYYY-MM-DD` 再交给后端。
 *    解析不出来的**不猜**——回到原文并标错，因为日期错一天，四柱就可能错一柱。
 * 2. **出生地必须能到县**。城市表在后端（GeoNames cities1000，5285 条，含县级驻地），
 *    前端只做联想，不存一份自己的城市表：两份表迟早不一致（界面显示昆山、排盘用另一个昆山）。
 */
import { API_BASE } from "@/lib/api";

export type Place = {
  label: string;
  name: string;
  province: string;
  lat: number;
  lon: number;
  tz: string;
  pop?: number | null;
};

/** 把用户写的日期解析成 `YYYY-MM-DD`；解析不了返回 null（不猜）。 */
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

/** 把 `YYYY-MM-DD` 显示成中文写法（回填输入框时用，比 1990-05-20 更接近人的记法）。 */
export function displayBirthDate(iso: string): string {
  const match = (iso ?? "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!match) return iso ?? "";
  return `${match[1]}-${match[2]}-${match[3]}`;
}

/** 出生地联想。查不到就是空数组——不猜、不拼近似名。 */
export async function searchPlaces(query: string, signal?: AbortSignal): Promise<Place[]> {
  const text = query.trim();
  if (text.length < 1) return [];
  const url = `${API_BASE}/api/places?q=${encodeURIComponent(text)}&limit=8`;
  const resp = await fetch(url, { signal });
  if (!resp.ok) throw new Error(`places ${resp.status}`);
  const data = (await resp.json()) as { items?: Place[] };
  return data.items ?? [];
}