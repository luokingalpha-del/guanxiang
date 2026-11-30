"use client";

import { useEffect, useMemo, useState } from "react";

import {
  loadRegions, locate,
  type City, type County, type Province, type RegionTree,
} from "@/lib/regions";

/**
 * 出生地：省 → 市 → 区县 三级下拉（主路径）+ 关键字搜索（快捷路径）。
 *
 * 为什么改成下拉：上一版是"边打边联想"，用户打「新化县」既看不到明确匹配，
 * 也拿不到坐标——失败后只剩一句"换一个城市名试试"，没有任何出口。
 * 下拉把"能不能选到这个县"变成看得见的事：省里有没有这个市、市里有没有这个县，
 * 一眼就知道。
 *
 * 为什么还留搜索：知道县名的人不想点三层。搜索走本地过滤（含拼音），回车不联网。
 *
 * 坐标缺失的兜底要说出来：区县没中心点时，后端按市/省坐标估算（`approximate`），
 * 这里直接把估算值显示在下面——用户有权知道这个数字是"县的"还是"市驻地的"。
 */
export default function PlacePicker({ value, onChange }: {
  value: string;
  onChange: (next: string) => void;
}) {
  const [tree, setTree] = useState<RegionTree | null>(null);
  const [failed, setFailed] = useState(false);
  const [query, setQuery] = useState("");
  const [provinceName, setProvinceName] = useState("");
  const [cityName, setCityName] = useState("");
  const [countyName, setCountyName] = useState("");

  useEffect(() => {
    let alive = true;
    loadRegions()
      .then((payload) => { if (alive) setTree(payload); })
      .catch(() => { if (alive) setFailed(true); });
    return () => { alive = false; };
  }, []);

  // 外部值变化（比如"改出生地"带回来）时，把三级下拉同步上
  useEffect(() => {
    if (!tree || !value) return;
    const found = locate(tree, value);
    setProvinceName(found.province?.name ?? "");
    setCityName(found.city?.name ?? "");
    setCountyName(found.county?.name ?? "");
  }, [tree, value]);

  const province: Province | undefined = useMemo(
    () => tree?.provinces.find((item) => item.name === provinceName), [tree, provinceName]);
  const city: City | undefined = useMemo(
    () => province?.cities.find((item) => item.name === cityName), [province, cityName]);
  const county: County | undefined = useMemo(
    () => city?.counties.find((item) => item.name === countyName), [city, countyName]);

  /** 候选坐标：区县 → 市 → 省，标明是哪一级给的。 */
  const coords = useMemo(() => {
    if (county?.lat != null && county.lon != null) {
      return { lat: county.lat, lon: county.lon, level: "区县驻地" };
    }
    if (city?.lat != null && city.lon != null) {
      return { lat: city.lat, lon: city.lon, level: county ? "按市驻地估算" : "市驻地" };
    }
    if (province?.lat != null && province.lon != null) {
      return { lat: province.lat, lon: province.lon, level: "按省驻地估算" };
    }
    return null;
  }, [province, city, county]);

  const hits = useMemo(() => {
    const needle = query.trim().toLowerCase().replace(/\s+/g, "");
    if (!tree || needle.length < 1) return [];
    const out: { label: string; note: string }[] = [];
    for (const item of tree.provinces) {
      for (const town of item.cities) {
        for (const dist of town.counties) {
          const pinyin = (dist.pinyin ?? "").replace(/\s+/g, "");
          if (dist.name.includes(needle) || (pinyin && pinyin.includes(needle))) {
            out.push({
              label: `${item.name} ${town.name} ${dist.name}`,
              note: dist.lat != null ? "区县驻地" : "按市驻地估算",
            });
          }
          if (out.length >= 8) return out;
        }
      }
    }
    return out;
  }, [tree, query]);

  const commit = (nextProvince: string, nextCity: string, nextCounty: string) => {
    setProvinceName(nextProvince);
    setCityName(nextCity);
    setCountyName(nextCounty);
    onChange([nextProvince, nextCity, nextCounty].filter(Boolean).join(" "));
  };

  return (
    <div className="space-y-2.5">
      <div className="grid grid-cols-3 gap-x-3">
        <select
          aria-label="省"
          value={provinceName}
          onChange={(e) => commit(e.target.value, "", "")}
          className="w-full appearance-none border-b border-ink/15 bg-transparent pb-1.5 text-[13.5px] text-ink/85 outline-none focus:border-[#8f241c]/50"
        >
          <option value="">省</option>
          {(tree?.provinces ?? []).map((item) => (
            <option key={item.id} value={item.name}>{item.name}</option>
          ))}
        </select>
        <select
          aria-label="市"
          value={cityName}
          disabled={!province}
          onChange={(e) => commit(provinceName, e.target.value, "")}
          className="w-full appearance-none border-b border-ink/15 bg-transparent pb-1.5 text-[13.5px] text-ink/85 outline-none focus:border-[#8f241c]/50 disabled:opacity-30"
        >
          <option value="">市</option>
          {(province?.cities ?? []).map((item) => (
            <option key={item.id} value={item.name}>{item.name}</option>
          ))}
        </select>
        <select
          aria-label="区县"
          value={countyName}
          disabled={!city}
          onChange={(e) => commit(provinceName, cityName, e.target.value)}
          className="w-full appearance-none border-b border-ink/15 bg-transparent pb-1.5 text-[13.5px] text-ink/85 outline-none focus:border-[#8f241c]/50 disabled:opacity-30"
        >
          <option value="">区县</option>
          {(city?.counties ?? []).map((item) => (
            <option key={item.id} value={item.name}>{item.name}</option>
          ))}
        </select>
      </div>

      {!value && (
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="或直接打县名/拼音，如 新化、xinhua"
          className="w-full bg-transparent pt-1 text-[13px] outline-none placeholder:text-ink/25"
        />
      )}

      {!value && hits.length > 0 && (
        <div className="max-h-44 overflow-y-auto border border-[#8a7442]/25">
          {hits.map((hit) => (
            <button key={hit.label} type="button"
                    onClick={() => {
                      const parts = hit.label.split(" ");
                      commit(parts[0] ?? "", parts[1] ?? "", parts[2] ?? "");
                      setQuery("");
                    }}
                    className="flex w-full items-baseline justify-between gap-3 px-2.5 py-1.5 text-left transition-colors hover:bg-[#8f241c]/[0.06]">
              <span className="text-[12.5px] text-ink/80">{hit.label}</span>
              <span className="shrink-0 text-[9.5px] tracking-[0.08em] text-ink/30">{hit.note}</span>
            </button>
          ))}
        </div>
      )}

      {value && (
        <p className="flex flex-wrap items-baseline gap-x-3 text-[10.5px] leading-relaxed text-ink/40">
          <span className="text-ink/60">{value}</span>
          {coords && (
            <span className="num">
              {coords.lat.toFixed(3)}, {coords.lon.toFixed(3)} · {coords.level}
            </span>
          )}
          <button type="button" onClick={() => commit("", "", "")}
                  className="text-ink/30 underline-offset-2 hover:text-[#8f241c] hover:underline">
            重选
          </button>
        </p>
      )}

      {failed && (
        <p className="text-[10.5px] leading-relaxed text-[#8f241c]">
          区划数据没取到（后端未连上）。可以直接手填地名，或稍后刷新。
        </p>
      )}
      {failed && !value && (
        <input
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="手填地名，如 湖南省 娄底市 新化县"
          className="w-full bg-transparent pt-1 text-[13px] outline-none placeholder:text-ink/25"
        />
      )}
    </div>
  );
}