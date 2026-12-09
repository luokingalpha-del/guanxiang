import { TarotFrame } from "@/components/TarotCardBack";
import { tarotCourt, tarotFace, tarotPips, tarotSuits } from "@/lib/tarotStyle";

export default function TarotFace({ name, reversed }: { name: string; reversed: boolean }) {
  const face = tarotFace(name);
  return (
    <TarotFrame kind={face?.kind}>
      {face && face.kind !== "court" && (
        <text x="60" y="25" textAnchor="middle" className="p4-tarot-numeral">{face.numeral}</text>
      )}
      <g className="p4-tarot-symbol" data-tarot-art transform={reversed ? "rotate(180 60 90)" : undefined}>
        {face?.kind === "major" && (
          <>
            <ellipse className="p4-tarot-medallion" cx="60" cy="90" rx="36" ry="52" />
            <path transform="translate(23 53) scale(.74)" d={face.path} />
          </>
        )}
        {face?.kind === "pip" && tarotPips(face.count).map(([x, y]) => {
          const size = face.count === 1 ? .69 : face.count <= 3 ? .34 : .26;
          return (
            <path key={`${x}-${y}`} data-tarot-pip
                  transform={`translate(${x - 50 * size} ${y - 50 * size}) scale(${size})`}
                  d={tarotSuits[face.suit]} />
          );
        })}
        {face?.kind === "court" && (
          <>
            <path className="p4-tarot-medallion" d="M60 31 98 90 60 149 22 90Z" />
            <path transform="translate(32 45) scale(.56)" d={tarotCourt[face.rank]} />
            <path transform="translate(41 93) scale(.38)" d={tarotSuits[face.suit]} />
          </>
        )}
      </g>
      {face?.kind === "court" && <path className="p4-tarot-corner-inlay" d="m60 17 4 4-4 4-4-4Z" />}
      <path className="p4-tarot-corner-inlay" d="m60 154 4 5-4 5-4-5Z" />
    </TarotFrame>
  );
}
