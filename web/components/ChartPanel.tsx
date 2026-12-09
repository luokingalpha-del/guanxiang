"use client";

import { useEffect, useState } from "react";
import ChartBody from "@/components/ChartBody";
import PlaceNoteLine from "@/components/PlaceNoteLine";
import { fetchCharts } from "@/lib/api";
import type { ChartOut } from "@/lib/charttypes";

/**
 * 盘面面板：挂载时取整张盘，八字和紫微的紧凑版与完整版各自共用盘面数据。
 *
 * 为什么不塞进 SSE 的 chart 事件：一次对话可能排三张盘，把完整 JSON
 * 塞进每一次事件既浪费带宽，也容易让人误以为那是"解读数据"。
 */
export default function ChartPanel({
  kind,
  slots,
  compact,
}: {
  kind: string;
  slots: Record<string, unknown> | null;
  compact?: boolean;
}) {
  const [chart, setChart] = useState<ChartOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // 宫干飞化（飞星派图层）默认**不请求**：默认响应的字节与"没有这个功能"时相同，
  // 而且这一层与生年四化是两套读法，替用户默认打开就是替用户混派。
  const [withFlying, setWithFlying] = useState(false);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);
    if (!slots) {
      setError("还没有出生信息，排不出盘");
      setLoading(false);
      return;
    }
    fetchCharts(slots, [kind], undefined, withFlying)
      .then((rows) => {
        if (alive) setChart(rows[0] ?? null);
      })
      .catch((err: Error) => {
        if (alive) setError(err.message);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [kind, slots, withFlying]);

  if (loading && !chart) return <p className="py-6 text-center text-note text-muted">正在取盘…</p>;
  if (error) {
    return (
      <p className="rounded border border-rouge/30 bg-rouge/5 px-3 py-2 text-xs text-rouge">
        {error}
      </p>
    );
  }
  if (!chart?.view) return <p className="text-xs text-muted">这张盘没有可画的视图数据</p>;

  return (
    <div aria-busy={loading}>
      <ChartBody
        kind={kind}
        view={chart.view}
        compact={compact}
        // 只有紫微有宫干飞化图层；其它盘给了回调也无处可用。
        onEnableFlying={kind === "ziwei" && !withFlying ? () => setWithFlying(true) : undefined}
      />
      {(chart.place || Boolean(chart.warnings?.length)) && (
        <details className="p3-chart-details p3-chart-place">
          <summary>排盘口径与地点</summary>
          <PlaceNoteLine place={chart.place} />
          {Boolean(chart.warnings?.length) && (
            <ul className="mt-2 space-y-1 border-l-2 rule pl-2.5">
              {chart.warnings?.map((item) => <li key={item} className="text-note text-muted">{item}</li>)}
            </ul>
          )}
        </details>
      )}
    </div>
  );
}
