"use client";

import { useEffect, useState } from "react";
import BirthDial from "@/components/BirthDial";
import { Seal } from "@/components/PageFrame";
import { fetchCharts } from "@/lib/api";
import type { AstroView, BaziView, ChartOut, ZiweiView } from "@/lib/charttypes";

type Preview<T> = { key: string; data?: T; error?: string };

export function useLivePreview<T>(key: string, load: (key: string, signal: AbortSignal) => Promise<T>) {
  const [result, setResult] = useState<Preview<T>>({ key: "" });

  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      load(key, controller.signal).then(
        (data) => { if (!controller.signal.aborted) setResult({ key, data }); },
        (error: unknown) => {
          if (!controller.signal.aborted) {
            setResult({ key, error: error instanceof Error ? error.message : "预览暂不可用" });
          }
        },
      );
    }, 350);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [key, load]);

  return key && result.key === key ? result : { key };
}

function loadBirthPreview(key: string, signal: AbortSignal) {
  const { slots, astrology } = JSON.parse(key) as { slots: Record<string, unknown>; astrology: boolean };
  return fetchCharts(slots, astrology ? ["astro"] : ["bazi", "ziwei"], signal);
}

const PILLARS = ["年柱", "月柱", "日柱", "时柱"];
const PALACES = [0, 1, 2, 3, 4, 7, 8, 11, 12, 13, 14, 15];

function ZiweiPreview({ view }: { view?: ZiweiView | null }) {
  const cells = new Map(view?.cells.map((cell) => [cell.row * 4 + cell.col, cell]));
  return (
    <figure className="grid grid-cols-4 gap-px border-fine border-edge bg-divider">
      {PALACES.map((position) => {
        const cell = cells.get(position);
        return (
          <div key={position} style={{ gridArea: `${Math.floor(position / 4) + 1} / ${position % 4 + 1}` }}
               className={`min-h-10 min-w-0 px-1 py-1 text-center text-note ${cell?.is_soul ? "bg-surface-inset text-seal" : "bg-surface text-muted"}`}>
            <span className="block">{cell?.palace ?? "—"}</span>
            {cell?.major[0] && <span className="block text-ink">{cell.major[0].name}</span>}
          </div>
        );
      })}
      <div className="relative isolate col-start-2 col-span-2 row-start-2 row-span-2 grid place-items-center overflow-hidden bg-paper p-2 text-muted">
        <BirthDial className="pointer-events-none absolute inset-0 -z-10 m-auto w-[90%] text-muted" />
        <div className="grid justify-items-center gap-1">
          <Seal decorative>命</Seal>
          <span className="text-note">{view?.center.five_elements || "紫微十二宫"}</span>
        </div>
      </div>
    </figure>
  );
}

function PreviewNotes({ row, hour }: { row: ChartOut; hour?: string }) {
  const { place, warnings } = row;
  return (
    <div className="space-y-1 border-t border-divider pt-3 text-note text-muted">
      {hour && <p>{hour}时</p>}
      {place?.resolved === false && <p>未校正真太阳时。经纬度缺失时，时柱按钟表时间计算。</p>}
      {place?.approximate && <p>坐标按上级驻地估算。</p>}
      {Boolean(place?.ambiguous) && <p title={place?.alternatives?.join("；")}>同名地区 {place?.ambiguous} 处</p>}
      {place?.resolved && <p>经纬度 {place.latitude?.toFixed(2)}，{place.longitude?.toFixed(2)}</p>}
      {warnings?.map((warning, index) => <p key={index}>{warning}</p>)}
    </div>
  );
}

export default function LiveBazi({ slots, missing, astrology = false }: {
  slots: Record<string, unknown> | null;
  missing: string[];
  astrology?: boolean;
}) {
  const key = slots ? JSON.stringify({ slots, astrology }) : "";
  const { data, error } = useLivePreview(key, loadBirthPreview);
  const bazi = data?.find((item) => item.kind === "bazi");
  const birth = bazi?.view as BaziView | undefined;
  const ziwei = data?.find((item) => item.kind === "ziwei")?.view as ZiweiView | undefined;
  const astro = data?.find((item) => item.kind === "astro");
  const astroView = astro?.view as AstroView | undefined;
  const hour = birth?.missing_hour ? undefined : birth?.pillars.find((item) => item.label === "时柱")?.zhi;
  const status = error ?? (data ? "已按当前资料排盘。" : key ? "正在排盘…" : "填齐即出。");
  const quiet = Boolean(data) && !error && missing.length === 0;

  return (
    <div data-preview={data ? "ready" : "empty"} className="space-y-4">
      {astrology ? (
        <div className="grid justify-items-center gap-3 border-fine border-edge bg-paper p-4">
          <BirthDial className="w-36 text-muted" />
          {astroView && (
            <ul className="flex flex-wrap justify-center gap-3 text-note text-muted">
              {astroView.planets.slice(0, 3).map((planet) => (
                <li key={planet.name}>{planet.name} · {planet.sign}</li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-4 gap-2">
            {PILLARS.map((label) => (
              <div key={label} className="grid justify-items-center gap-1 border-b-strong border-edge bg-paper px-1 py-2">
                <span className="text-note text-muted">{label}</span>
                <span className="font-serif text-section">{birth?.pillars.find((item) => item.label === label)?.ganzhi ?? "—"}</span>
              </div>
            ))}
          </div>
          <ZiweiPreview view={ziwei} />
          {birth && <p className="text-label text-muted">{[birth.strength, birth.pattern].filter(Boolean).join(" · ")}</p>}
        </>
      )}
      <p role="status" className={`text-note ${error ? "text-seal" : "text-muted"}`}>
        <span className={quiet ? "sr-only" : ""}>{status}</span>
        {missing.length > 0 && ` 还差${missing.join("、")}。`}
      </p>
      {bazi && <PreviewNotes row={bazi} hour={hour} />}
      {astro && <PreviewNotes row={astro} />}
    </div>
  );
}
