import type { Metadata } from "next";
import { BookPage } from "@/components/BookPage";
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
    <BookPage title="四段报告" print tools={
      <a href={reportUrl(id)} target="_blank" rel="noreferrer" data-report-download>
        下载 Markdown
      </a>
    }>
      <ReportView sessionId={id} />
    </BookPage>
  );
}
