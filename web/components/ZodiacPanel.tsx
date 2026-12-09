"use client";

import ConstellationArt, { getZodiacGlyph } from "@/components/ConstellationArt";
import type { ZodiacView } from "@/lib/charttypes";

// The stream sends the sign and attributes; these fixed calendar facts mirror engine/zodiac/knowledge.py.
const calendar: Readonly<Record<string, { range: string; season: string; blindspot: string }>> = {
  白羊: { range: "03-21 至 04-19", season: "春分—谷雨", blindspot: "把「等一等」当成退缩，容易用冲劲掩盖没想清" },
  金牛: { range: "04-20 至 05-20", season: "谷雨—小满", blindspot: "确定感攒太久才动，机会窗口关了才发现" },
  双子: { range: "05-21 至 06-21", season: "小满—夏至", blindspot: "同时开太多口子，每个都只挖了一铲" },
  巨蟹: { range: "06-22 至 07-22", season: "夏至—大暑", blindspot: "把「没安全感」当成对方的问题，回避直接确认" },
  狮子: { range: "07-23 至 08-22", season: "大暑—处暑", blindspot: "把「被认可」当成推进力，没人看就容易停手" },
  处女: { range: "08-23 至 09-22", season: "处暑—秋分", blindspot: "用「还没准备好」拖住交付，完美成为不开始的理由" },
  天秤: { range: "09-23 至 10-23", season: "秋分—霜降", blindspot: "为了不让谁难受而拖着不定，最后所有人都难受" },
  天蝎: { range: "10-24 至 11-22", season: "霜降—小雪", blindspot: "把「不表态」当筹码，信息捂着反而失去主动" },
  射手: { range: "11-23 至 12-21", season: "小雪—冬至", blindspot: "把「还有别的可能」当退路，手上这个就不深耕" },
  摩羯: { range: "12-22 至 01-19", season: "冬至—大寒", blindspot: "把「再等等看」当稳妥，回报周期被自己拉长" },
  水瓶: { range: "01-20 至 02-18", season: "大寒—雨水", blindspot: "用「我不一样」当护城河，把协作当成妥协" },
  双鱼: { range: "02-19 至 03-20", season: "雨水—春分", blindspot: "把「感受」当事实，边界模糊到替别人承担" },
};

export default function ZodiacPanel({ view }: { view: ZodiacView }) {
  if (!view?.sign) return null;

  const sign = view.sign.trim().replace(/座$/, "");
  const glyph = getZodiacGlyph(sign);
  const facts = calendar[sign];
  const range = view.range || facts?.range;
  const season = view.season || facts?.season;
  const blindspot = view.blindspot || facts?.blindspot;
  const attributes = [
    { label: "元素", value: view.element },
    { label: "形态", value: view.modality },
    { label: "守护", value: view.ruler },
  ].filter((item) => item.value);

  return (
    <section className="p4-zodiac" data-zodiac-panel>
      <div className="p4-zodiac-heading">
        {glyph && <span className="glyph p4-zodiac-glyph" data-zodiac-glyph aria-hidden="true">{`${glyph}\uFE0E`}</span>}
        <div className="min-w-0">
          <h3 data-zodiac-name className="p4-zodiac-name">{sign}座</h3>
          {range && <p className="p4-zodiac-range" data-zodiac-range>{range}</p>}
          {season && <p className="text-note text-muted">节气 · {season}</p>}
        </div>
      </div>

      {glyph && (
        <figure className="p4-zodiac-constellation">
          <ConstellationArt sign={sign} className="p4-constellation-art" />
          <figcaption className="text-note text-muted">星点连线为所选太阳星座示意。</figcaption>
        </figure>
      )}

      {attributes.length > 0 && (
        <dl className="p4-zodiac-attributes" data-zodiac-attributes>
          {attributes.map(({ label, value }) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>
      )}

      {(Boolean(view.traits?.length) || blindspot) && (
        <section className="p4-zodiac-perspective">
          {Boolean(view.traits?.length) && (
            <>
              <h4 className="p4-data-heading">优势</h4>
              <ul className="p4-zodiac-traits" data-zodiac-traits>
                {view.traits.map((trait, index) => <li key={`${trait}-${index}`}>{trait}</li>)}
              </ul>
            </>
          )}
          {blindspot && <p className="p3-prose" data-zodiac-blindspot><span className="text-note text-muted">盲点　</span>{blindspot}</p>}
        </section>
      )}
      {view.boundary && <p className="p4-zodiac-caveat">{view.boundary}</p>}
      <p className="text-note text-muted">{view.disclaimer || "太阳星座只有太阳落座这一项。出生本命盘还需出生时刻和地点。"}</p>
    </section>
  );
}
