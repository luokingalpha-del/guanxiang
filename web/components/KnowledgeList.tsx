"use client";

import type { ChartKnowledge } from "@/lib/charttypes";

/**
 * 传统读法（知识库命中条目）。
 *
 * **这是一块必须与星曜、四柱分开画的内容**，理由不是排版而是诚实：
 * 左边那些格子是算出来的（安星、排四柱、查表定位），而这里每一条是
 * "这一派命理对同一结构的通行解释"。混在一起画，读者会把后者当成前者，
 * 于是"传统这么看"悄悄变成"这张盘显示"——这正是本项目最想避免的那类滑移。
 *
 * 所以版式上做了三件事：
 * ① 独立小标「传统读法」，并带一句灰字说明它不是盘面数据；
 * ② 每条下面强制出现依据档（口诀 / 通行说法 / 本工具推演）与书名，
 *    且一律标「未核校原文」——依据是这一层的核心信息，不是脚注；
 * ③ 每条都跟一行「不适用：…」（知识库的 counter）。没有失效条件的命理句子
 *    就是巴纳姆，所以这行不折叠、不省略。
 */

const LEVEL_HINT: Record<string, string> = {
  口诀: "口诀可复现",
  通行说法: "通行说法",
  本工具推演: "本工具推演（非典籍）",
};

export default function KnowledgeList({
  items,
  title = "传统读法",
}: {
  items: ChartKnowledge[];
  title?: string;
}) {
  if (!items || items.length === 0) return null;
  return (
    <section className="mt-5 border-t rule pt-4">
      <p className="label">{title}</p>
      <p className="mt-2 text-note leading-relaxed text-muted">
        以下不是盘面数据，是命理传统对同一结构的通行解释；每条都带失效条件，
        依据只到书名（未核校原文）。
      </p>
      <ul className="mt-3 space-y-3">
        {items.map((item, index) => (
          <li key={`${item.id}-${index}`} className="border-l border-accent/40 pl-3">
            <p className="font-serif text-note leading-[1.9] text-ink/85">{item.claim}</p>
            <p className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-note text-muted">
              <span className="rounded-sm bg-ink/[0.06] px-1 py-0.5 text-muted">
                {LEVEL_HINT[item.level] ?? item.level}
              </span>
              {item.book && <span>{item.book}</span>}
              {item.strength && <span>· {item.strength}</span>}
            </p>
            {item.counter && (
              <p className="mt-1 text-note leading-relaxed text-muted">
                不适用：{item.counter}
              </p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
