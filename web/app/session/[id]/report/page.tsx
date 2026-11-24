import type { Metadata } from "next";
import ReportView from "@/components/ReportView";
import { reportUrl } from "@/lib/api";

export const metadata: Metadata = {
  title: "命理分析报告 · 观象",
  description: "能量总览 / 底牌 / 破局 / 今日金句——四段式结构，每行标出处。",
};

/**
 * 报告页：`/session/{id}/report`。
 *
 * 为什么单独一页而不是塞进结果页：报告是"可以截图发出去"的成品，
 * 结果页是"逐段推演"的过程；两者同时在场会互相打架。这里只做壳，
 * 取数与排版都在 `ReportView`（客户端 fetch，和 SSE 解读互不干扰）。
 */
export default async function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;

  return (
    <div className="min-h-screen">
      <div aria-hidden className="h-[3px] w-full bg-[#8f241c]" />

      <header className="mx-auto flex w-full max-w-[1000px] items-baseline justify-between gap-6 px-6 py-5 sm:px-10">
        <a href="/" className="seal-solid" aria-label="回到首页">观象</a>
        <a href={reportUrl(id)} target="_blank" rel="noreferrer"
           className="text-[11px] tracking-[0.2em] text-ink/40 transition-colors hover:text-[#8f241c]">
          下载 Markdown ↓
        </a>
      </header>

      <main className="mx-auto w-full max-w-[1000px] px-6 pb-28 sm:px-10">
        <ReportView sessionId={id} />
      </main>
    </div>
  );
}
