/** @type {import('tailwindcss').Config} */
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      // 颜色走 CSS 变量（P0 主题地基）：`text-ink/85` 这类透明度写法会跟着
      // `--ink-rgb` 一起变，四套主题因此不需要各写一份组件。
      colors: {
        ink: "rgb(var(--ink-rgb) / <alpha-value>)",
        paper: "rgb(var(--paper-rgb) / <alpha-value>)",
        accent: "rgb(var(--accent-rgb) / <alpha-value>)",
        jade: "rgb(var(--jade-rgb) / <alpha-value>)",
        rouge: "rgb(var(--rouge-rgb) / <alpha-value>)",
        seal: "rgb(var(--seal-rgb) / <alpha-value>)",
      },
      // 全站唯一的线宽/线色：省得每个元素都写 border-[rgba(...)]
      borderColor: {
        DEFAULT: "rgb(var(--ink-rgb) / 0.16)",
      },
      fontFamily: {
        // 顺序有讲究：SimSun 必须排在 Noto Serif SC 之后。
        // 之前 SimSun 在前，Windows 上直接命中中易宋体，Noto 永远轮不到。
        serif: ["Songti SC", "Noto Serif SC", "Source Han Serif SC", "Source Han Serif CN",
                "STZhongsong", "STSong", "SimSun", "Georgia", "serif"],
        sans: ["PingFang SC", "Noto Sans SC", "Hiragino Sans GB", "Microsoft YaHei",
               "system-ui", "sans-serif"],
        latin: ["Georgia", "Times New Roman", "serif"],
      },
    },
  },
  plugins: [],
};

