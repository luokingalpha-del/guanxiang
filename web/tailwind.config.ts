const color = (name: string) => `rgb(var(--${name}-rgb) / <alpha-value>)`;

function inkText({ opacityValue = 1 }: { opacityValue?: number | string }) {
  const shade = Number(opacityValue);
  // 低墨色文字对应次级文字 token。边框和底色仍使用各自的透明度。
  return shade >= .25 && shade <= .5 ? "var(--muted)" : `rgb(var(--ink-rgb) / ${opacityValue})`;
}

export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: color("ink"),
        muted: color("muted"),
        paper: color("paper"),
        surface: { DEFAULT: color("surface"), inset: color("surface-inset") },
        accent: color("accent"),
        jade: color("jade"),
        rouge: color("rouge"),
        seal: color("seal"),
        "seal-ink": color("seal-ink"),
        silver: color("silver"),
        edge: color("edge"),
        divider: color("divider"),
        element: {
          wood: color("wood"), fire: color("fire"), earth: color("earth"),
          metal: color("metal"), water: color("water"),
        },
      },
      textColor: { ink: inkText },
      borderColor: { DEFAULT: "var(--hairline)" },
      borderWidth: { fine: "var(--rule-fine)", strong: "var(--rule-strong)", bold: "var(--rule-bold)" },
      fontFamily: { serif: "var(--serif)", sans: "var(--sans)", brush: "var(--brush)", latin: "var(--latin)" },
      fontSize: {
        note: ["var(--size-note)", { lineHeight: "var(--line-note)", letterSpacing: ".04em" }],
        label: ["var(--size-label)", { lineHeight: "var(--line-label)", letterSpacing: ".025em", fontWeight: "500" }],
        control: ["var(--size-control)", { lineHeight: "var(--line-control)", letterSpacing: ".01em" }],
        reading: ["var(--size-reading)", { lineHeight: "var(--line-reading)", letterSpacing: ".01em", fontWeight: "400" }],
        section: ["var(--size-section)", { lineHeight: "var(--line-section)", letterSpacing: ".015em", fontWeight: "600" }],
        page: ["var(--size-page)", { lineHeight: "var(--line-page)", letterSpacing: ".02em", fontWeight: "650" }],
        display: ["var(--size-display)", { lineHeight: "var(--line-display)", letterSpacing: ".025em", fontWeight: "650" }],
      },
      transitionDuration: { DEFAULT: "var(--motion-state)", reveal: "var(--motion-reveal)" },
    },
  },
  plugins: [],
};

