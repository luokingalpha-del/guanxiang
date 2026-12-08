import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "观象 · 盘算清楚，再谈选择",
  description: "八字、紫微斗数、本命星盘与塔罗。盘由程序算，话由模型说。",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <head>
        {/*
          "先隐藏、进视口再揭示"这套动效只有在 JS 存在时才成立。
          没有 JS 时若也隐藏，内容就永远不出现——所以由这个内联脚本先打标记，
          CSS 只在带 .js-motion 的文档上才隐藏。
        */}
        <script
          dangerouslySetInnerHTML={{
            __html: `document.documentElement.classList.add("js-motion");`,
          }}
        />
      </head>
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
