/**
 * 省市区三级行政区划（AreaCity，MIT）—— 出生地选择器的数据。
 *
 * 一次拉全树（292 KB，gzip 后约 60 KB），之后所有筛选都在本地做：
 * 三级联动每切一次都发请求，用户会在等；而选出生地本来就是件烦事。
 *
 * 数据只从后端来，前端不内嵌：内嵌等于把许可证与更新周期一起冻进 JS bundle。
 */
import { API_BASE } from "@/lib/api";

export type County = {
  id: number;
  name: string;
  pinyin?: string;
  lat?: number;
  lon?: number;
};

export type City = {
  id: number;
  name: string;
  lat?: number;
  lon?: number;
  counties: County[];
};

export type Province = {
  id: number;
  name: string;
  lat?: number;
  lon?: number;
  cities: City[];
};

export type RegionTree = {
  source: Record<string, unknown>;
  provinces: Province[];
};

let cached: Promise<RegionTree> | null = null;

/** 拉一次，之后复用同一个 Promise（失败时不缓存，下次重试）。 */
export function loadRegions(): Promise<RegionTree> {
  if (!cached) {
    cached = fetch(`${API_BASE}/api/regions`)
      .then(async (resp) => {
        if (!resp.ok) throw new Error(`regions ${resp.status}`);
        return (await resp.json()) as RegionTree;
      })
      .catch((err) => {
        cached = null;
        throw err;
      });
  }
  return cached;
}

/** 「湖南省 娄底市 新化县」→ 三级名称；对不上就是空串。 */
export function splitChain(value: string): [string, string, string] {
  const tokens = (value ?? "").split(/\s+/).filter(Boolean);
  return [tokens[0] ?? "", tokens[1] ?? "", tokens[2] ?? ""];
}

/** 从树里按名字找一条链路（支持带后缀/不带后缀两种写法）。 */
export function locate(tree: RegionTree, value: string): {
  province?: Province; city?: City; county?: County;
} {
  const [pName, cName, xName] = splitChain(value);
  const norm = (text: string) => text.replace(/(特别行政区|自治区|自治州|省|市|区|县|旗|盟)$/u, "");
  const province = tree.provinces.find((item) => norm(item.name) === norm(pName) || item.name === pName);
  if (!province) return {};
  const city = cName
    ? province.cities.find((item) => norm(item.name) === norm(cName) || item.name === cName)
    : undefined;
  const county = city && xName
    ? city.counties.find((item) => norm(item.name) === norm(xName) || item.name === xName)
    : undefined;
  return { province, city, county };
}