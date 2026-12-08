"use client";

import { useEffect } from "react";

/**
 * 主题（P0）：在 <html> 上挂 `data-theme`，globals.css 里的 token 随之切换。
 *
 * 为什么挂 html 而不是包一层 div：页面底色与 `body` 的背景都要跟着换；
 * 只包 div 会出现"内容变了、页脚还是旧底色"的断层。
 *
 * 清理时恢复进入前的主题（首页默认没有 data-theme），避免从塔罗返回首页
 * 还停在紫底上。
 */
export function useTheme(theme: string): void {
  useEffect(() => {
    const root = document.documentElement;
    const previous = root.dataset.theme;
    root.dataset.theme = theme;
    return () => {
      if (previous) root.dataset.theme = previous;
      else delete root.dataset.theme;
    };
  }, [theme]);
}

/** 入口/结果页的 mode → 主题名。命盘与卦共用纸本 token，星座与塔罗各自夜底。 */
export function themeOf(mode: string): string {
  if (mode === "zodiac") return "zodiac";
  if (mode === "tarot") return "tarot";
  if (mode === "gua") return "gua";
  return "chart";
}
