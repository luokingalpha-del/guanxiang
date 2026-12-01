/**
 * 四化的两套外观：短标签（禄/权/科/忌）与全称（化禄…）。
 *
 * 单独放一份是因为**盘面与飞化图层都要用**：宫格里的生年四化、中宫那一排、
 * 流年四化、宫干飞化表格，用的是同一套配色。抄两份的那天起，
 * 就会有一处忘记改，于是"同一个禄在两张表里长得不一样"。
 *
 * 配色沿用 docs/10 §11.1 与 react-iztro 的设计语言：禄红 / 权蓝 / 科绿 / 忌黑。
 * **这是分类色，不是吉凶色**——四化没有"红的就好"这种读法。
 */
export const MUTAGEN_STYLE: Record<string, string> = {
  禄: "bg-[#b03a2e] text-white",
  权: "bg-[#2f5d8c] text-white",
  科: "bg-[#4a6b5c] text-white",
  忌: "bg-[#1b1a17] text-white",
};

export const MUTAGEN_FULL: Record<string, string> = {
  禄: "化禄", 权: "化权", 科: "化科", 忌: "化忌",
};
