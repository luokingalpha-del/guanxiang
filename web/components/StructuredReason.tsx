"use client";

import AnchoredText from "@/components/AnchoredText";
import { parseReason } from "@/lib/reason";
import type { KnowledgeNote } from "@/lib/report";

/**
 * 依据段：按「层 → 点」排版，而不是一整段。
 *
 * 为什么必须分点：四层推演每层本来就有 2–4 个独立论断，堆成一段之后，
 * 读者看到的是"一大片字"，而不是"三条结构事实 + 三条机制 + 两个时间窗"。
 * 分点是结构信息，不是排版偏好——它决定读者能不能一眼扫完。
 *
 * 解析逻辑在 `lib/reason.ts`（纯函数，可单独测）；这里只管画。
 */
export default function StructuredReason({
  text,
  knowledge,
}: {
  text: string;
  knowledge?: Record<string, KnowledgeNote>;
}) {
  const blocks = parseReason(text || "");
  return (
    <div className="max-w-3xl space-y-7">
      {blocks.map((block, blockIndex) => (
        <section key={`${block.heading}-${blockIndex}`}>
          {block.heading && (
            <p className="mb-2.5 flex items-baseline gap-3 text-[11px] tracking-[0.22em] text-ink/40">
              <span className="min-w-0">{block.heading}</span>
              <span aria-hidden className="h-px flex-1 bg-ink/12" />
            </p>
          )}
          <ul className="space-y-2">
            {block.items.map((item, itemIndex) => (
              <li key={itemIndex}
                  className="relative pl-4 text-[14px] leading-[1.95] text-ink/80
                             before:absolute before:left-0 before:top-[0.72em]
                             before:h-[3px] before:w-[3px] before:rounded-full
                             before:bg-[#8a7442]/60">
                <AnchoredText text={item} knowledge={knowledge} />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
