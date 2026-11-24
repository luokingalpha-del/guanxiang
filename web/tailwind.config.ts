/** @type {import('tailwindcss').Config} */
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#17150f",
        paper: "#f1e9d8",
        accent: "#8a7442",
        jade: "#4a6b5c",
        rouge: "#8f241c",
      },
      // 全站唯一的线宽/线色：省得每个元素都写 border-[rgba(...)]
      borderColor: {
        DEFAULT: "rgba(23, 21, 15, 0.16)",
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
