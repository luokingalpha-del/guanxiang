/**
 * 纸本装饰水印：八字用圭表，卦用先天八卦方位。
 * 纯静态 SVG，颜色走 currentColor；由 PageFrame 决定位置与裁切。
 * 不承担信息，aria-hidden 由外层负责；打印隐藏。
 */
function GuibiaoMark() {
  return (
    <svg viewBox="0 0 760 390" role="presentation" focusable="false" aria-hidden="true">
      <g style={{ opacity: "var(--wm-bazi-opacity, .11)" }}>
        <g fill="currentColor" className="wm-bazi-fill">
          <path fillOpacity=".56" d="M43 278H723L748 298H72Z" />
          <path fillOpacity=".66" d="M72 298H748V306H72Z" />
          <path fillOpacity=".58" d="M566 61L594 54L622 65V270L603 283L566 277Z" />
          <path fillOpacity=".62" d="M595 76L622 65V270L603 283L595 265Z" />
          <path d="M563 254L595 270L613 285L117 283L166 269Z" />
          <path fillOpacity=".69" d="M556 270L590 266L631 276L606 289L553 285Z" />
        </g>
        <g fill="none" stroke="currentColor" strokeOpacity=".73" strokeWidth="2.4" strokeLinejoin="round" className="wm-bazi-line">
          <path d="M43 278H723L748 298H72Z M72 298V306H748V298 M566 277V61L594 54L622 65V270 M566 61L595 76L622 65 M595 76V265" />
          <path d="M81 289H713 M143 284L152 291 M179 284L188 294 M217 284L226 291 M257 284L268 294 M299 284L309 291 M342 284L353 294 M386 284L397 291 M430 284L441 294 M474 284L485 291 M520 284L531 294" />
        </g>
      </g>
    </svg>
  );
}

const BAGUA = [
  ["南", "乾", "M-28 -13h56 M-28 0h56 M-28 13h56", "320 103"],
  ["东南", "兑", "M-28 -13h23m10 0h23 M-28 0h56 M-28 13h56", "169 166"],
  ["东", "离", "M-28 -13h56 M-28 0h23m10 0h23 M-28 13h56", "106 320"],
  ["东北", "震", "M-28 -13h23m10 0h23 M-28 0h23m10 0h23 M-28 13h56", "169 474"],
  ["北", "坤", "M-28 -13h23m10 0h23 M-28 0h23m10 0h23 M-28 13h23m10 0h23", "320 537"],
  ["西北", "艮", "M-28 -13h56 M-28 0h23m10 0h23 M-28 13h23m10 0h23", "471 474"],
  ["西", "坎", "M-28 -13h23m10 0h23 M-28 0h56 M-28 13h23m10 0h23", "534 320"],
  ["西南", "巽", "M-28 -13h56 M-28 0h56 M-28 13h23m10 0h23", "471 166"],
] as const;

function BaguaMark() {
  return (
    <svg viewBox="0 0 640 640" role="presentation" focusable="false" aria-hidden="true">
      <g style={{ opacity: "var(--wm-gua-opacity, .08)" }}>
      <g fill="none" stroke="currentColor" strokeOpacity=".85">
        <path strokeWidth="3" d="M215 67H425L573 215V425L425 573H215L67 425V215Z" />
        <path strokeWidth="2" d="M215 95H425L545 215V425L425 545H215L95 425V215Z" />
        <path strokeWidth="3" d="M264 185H376L455 264V376L376 455H264L185 376V264Z" />
        <path strokeWidth="5" d="M320 47v33m0 480v33 M47 320h33m480 0h33 M128 128l21 21m342 342 21 21m0-384-21 21m-342 342-21 21" />
      </g>
      <g stroke="currentColor">
        {BAGUA.map(([direction, trigram, path, position]) => (
          <g key={trigram} data-direction={direction} data-trigram={trigram} transform={`translate(${position})`}>
            <path d={path} fill="none" strokeWidth="7" />
          </g>
        ))}
      </g>
      </g>
    </svg>
  );
}

export default function PaperWatermark({ kind }: { kind: "bazi" | "gua" }) {
  return kind === "bazi" ? <GuibiaoMark /> : <BaguaMark />;
}

/** 手机右书口局部：不缩整张桌面图，只取能辨认的局部。 */
export function PaperEdgeMark({ kind }: { kind: "bazi" | "gua" }) {
  if (kind === "bazi") {
    return (
      <svg className="paper-edge-mark" viewBox="0 0 12 132" role="presentation" focusable="false" aria-hidden="true">
        <g fill="currentColor">
          <rect x="4.4" y="18" width="3.2" height="88" opacity=".20" />
          <path d="M4.4 18h1.2v88H4.4Z" opacity=".12" />
          <path d="M1 106h10v2H1Z" opacity=".18" />
          <path d="M2 108l9 0 1 15H1Z" opacity=".24" />
        </g>
      </svg>
    );
  }
  return (
    <svg className="paper-edge-mark" viewBox="0 0 12 132" role="presentation" focusable="false" aria-hidden="true">
      <g stroke="currentColor" strokeWidth="2" opacity=".22" fill="none">
        <path d="M0 28h12M0 36h12M0 44h12" />
        <path d="M0 84h4.5M7.5 84h4.5M0 92h4.5M7.5 92h4.5M0 100h4.5M7.5 100h4.5" />
      </g>
    </svg>
  );
}


