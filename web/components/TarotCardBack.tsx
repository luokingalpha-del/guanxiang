import type { ReactNode } from "react";

export function TarotFrame({ children, back = false, kind }: {
  children: ReactNode;
  back?: boolean;
  kind?: string;
}) {
  return (
    <svg viewBox="0 0 120 180" aria-hidden="true"
         className={`p4-tarot-frame${back ? " p4-tarot-frame--back" : ""}`} data-face-kind={kind}>
      <path className="p4-tarot-ground" d="M8 1h104l7 7v164l-7 7H8l-7-7V8Z" />
      <path className="p4-tarot-border" d="M12 6h96l6 6v156l-6 6H12l-6-6V12Z" />
      <path className="p4-tarot-border p4-tarot-flourish"
            d="M10 31v-9q13 0 13-12h15m44 0h15q0 12 13 12v9m0 118v9q-13 0-13 12H82m-44 0H23q0-12-13-12v-9
               M12 12l4 4m92-4-4 4m4 152-4-4m-92 4 4-4
               M18 46v88m84-88v88M30 30h14m32 0h14m-60 120h14m32 0h14" />
      <path className="p4-tarot-corner-inlay" d="m13 28 2 2-2 2-2-2Zm94 0 2 2-2 2-2-2ZM13 148l2 2-2 2-2-2Zm94 0 2 2-2 2-2-2Z" />
      {children}
    </svg>
  );
}

export function TarotBackArt() {
  return (
    <TarotFrame back>
      <g className="p4-tarot-back-lines">
        <path d="M60 28 104 90 60 152 16 90Zm0 10 35 52-35 52-35-52Z
                 M60 28v124M16 90h88M43 48l34 84m0-84-34 84M31 68l58 44m0-44-58 44" />
        <circle cx="60" cy="90" r="32" />
        <circle cx="60" cy="90" r="26" />
      </g>
      <path className="p4-tarot-back-star"
            d="M60 56 65 78 83 67 72 85 94 90 72 95 83 113 65 102 60 124 55 102 37 113 48 95 26 90 48 85 37 67 55 78Z" />
      <path className="p4-tarot-corner-inlay" d="m60 83 7 7-7 7-7-7Zm0-66 4 4-4 4-4-4Zm0 138 4 4-4 4-4-4Z" />
    </TarotFrame>
  );
}

export default function TarotCardBack({ position, className = "" }: {
  position?: string;
  className?: string;
}) {
  return (
    <figure className={`p4-tarot-back ${className}`}>
      <TarotBackArt />
      {position && <figcaption className="p4-tarot-position">{position}</figcaption>}
    </figure>
  );
}
