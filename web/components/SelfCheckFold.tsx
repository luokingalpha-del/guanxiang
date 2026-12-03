"use client";

import { SELF_CHECK_NOTE, SELF_CHECK_TITLE, type SelfCheck } from "@/lib/selfcheck";

/**
 * 「本篇自检」折叠块：整篇级判据（`seg=form`）的唯一落点。
 *
 * 为什么放在页脚、默认收起：
 * ① 这批判据说的是"这一篇整体有没有问题"（重复骨架、字段同形、引用不足、
 *    内部语言漏到正文），不是某一张卡的内容——摊在卡片之间会打断阅读，
 *    而卡片区是读者真正在读的东西；
 * ② 语义与页脚已有的「本次有段落未通过自检」同一档：都是"这一篇需要留意"；
 * ③ 条数写在标题上但不展开，读者不必先读六条排版意见才看到金句；
 * ④ `detail` 是维护者口径的原话，只有想核对的人才点开。
 *
 * 没有条目就整块不渲染（`return null`）：空抽屉会让人以为页面坏了。
 * 这与报告页「原典判据」整块跟 `rows` 走是同一条规矩。
 */
export default function SelfCheckFold({ check }: { check: SelfCheck | null }) {
  if (!check || check.notes.length === 0) return null;
  return (
    <details className="group mt-8 max-w-3xl border-l-2 border-[#8a7442]/40 pl-4">
      <summary className="flex cursor-pointer list-none items-baseline gap-2 text-[11.5px] tracking-[0.14em] text-ink/45 [&::-webkit-details-marker]:hidden hover:text-[#8f241c]">
        <span aria-hidden className="inline-block group-open:hidden">▸</span>
        <span aria-hidden className="hidden group-open:inline-block">▾</span>
        {`${SELF_CHECK_TITLE} · ${check.notes.length} 条`}
      </summary>
      <div className="mt-3">
        <p className="text-[11.5px] leading-[1.95] text-ink/45">{SELF_CHECK_NOTE}</p>
        <ul className="mt-3 space-y-2.5">
          {check.notes.map((note, index) => (
            <li key={index}
                className="grid grid-cols-[auto_1fr] gap-x-2.5 text-[11.5px] leading-[1.9] text-ink/60">
              <span className="num text-ink/30">{index + 1}.</span>
              {/* 原话照录：不截断、不概括、不翻译 */}
              <span className="whitespace-pre-wrap">{note}</span>
            </li>
          ))}
        </ul>
      </div>
    </details>
  );
}
