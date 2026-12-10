"use client";

import { useEffect, useLayoutEffect } from "react";

// 主题必须在首帧前落到 <html>：useEffect 在绘制后跑，夜本入口会先闪一帧纸色。
const useIsoLayoutEffect = typeof window === "undefined" ? useEffect : useLayoutEffect;

type ThemeName = "paper" | "chart" | "gua" | "zodiac" | "tarot";

/**
 * 主题（P0）：在 <html> 上挂 `data-theme`，globals.css 里的 token 随之切换。
 *
 * 为什么挂 html 而不是包一层 div：页面底色与 `body` 的背景都要跟着换；
 * 只包 div 会出现"内容变了、页脚还是旧底色"的断层。
 *
 * 纸本是文档的默认主题，星座和塔罗共享夜本色板。退出时恢复进入前的主题。
 */
export function useTheme(theme: ThemeName): void {
  useIsoLayoutEffect(() => {
    const root = document.documentElement;
    const previous = root.dataset.theme;
    root.dataset.theme = theme;
    return () => {
      if (previous) root.dataset.theme = previous;
      else delete root.dataset.theme;
    };
  }, [theme]);
}

/** 保留入口和结果的体系名，色板由全局 token 统一选择。 */
export function themeOf(mode: string): ThemeName {
  if (mode === "zodiac") return "zodiac";
  if (mode === "tarot") return "tarot";
  if (mode === "gua") return "gua";
  return "chart";
}
