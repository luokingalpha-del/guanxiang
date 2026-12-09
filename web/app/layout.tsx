import type { Metadata } from "next";
import "./globals.css";

const favicon = "data:image/svg+xml," + encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#8B3026"/><rect x="3" y="3" width="26" height="26" fill="none" stroke="#F8EFDF"/><text x="16" y="22" fill="#F8EFDF" font-family="KaiTi,serif" font-size="19" text-anchor="middle">观</text></svg>',
);

export const metadata: Metadata = {
  title: "观象 · 盘算清楚，再谈选择",
  description: "八字、紫微斗数、星座、塔罗与起卦。盘由程序算，话由模型说。",
  icons: { icon: { url: favicon, type: "image/svg+xml" } },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN" data-theme="paper">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
