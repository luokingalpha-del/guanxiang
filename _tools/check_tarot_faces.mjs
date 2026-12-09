import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { tarotCourt, tarotFace, tarotMajors, tarotPips, tarotSuits } from "../web/lib/tarotStyle.ts";

const engine = readFileSync(new URL("../engine/tarot/vendor/tarot_draw.py", import.meta.url), "utf8");
// Read the three literal declarations without executing the engine or duplicating its catalogue.
const majorDeclaration = engine.match(/^MAJORS[ \t]*=[ \t]*\(\s*((?:(?:"[^"\r\n]*"|'[^'\r\n]*')\s*)+)\)\.split\(\)/m);
const suitDeclaration = engine.match(/^SUITS[ \t]*=[ \t]*\{([^{}]+)\}/m);
const rankDeclaration = engine.match(/^RANKS[ \t]*=[ \t]*(["'])([^"'\r\n]+)\1\.split\(\)/m);
assert.ok(majorDeclaration, "无法解析 tarot_draw.py 中的 MAJORS 声明");
assert.ok(suitDeclaration, "无法解析 tarot_draw.py 中的 SUITS 声明");
assert.ok(rankDeclaration, "无法解析 tarot_draw.py 中的 RANKS 声明");

const majors = Array.from(majorDeclaration[1].matchAll(/(["'])([^"'\r\n]*)\1/g), ([, , names]) => names)
  .join("").trim().split(/\s+/);
const suits = suitDeclaration[1].trim().replace(/,$/, "").split(",").map((entry) => {
  const pair = entry.match(/^\s*(["'])([^"']+)\1\s*:\s*(["'])([^"']+)\3\s*$/);
  assert.ok(pair, `无法解析 SUITS 项：${entry.trim()}`);
  return pair[2];
});
const ranks = rankDeclaration[2].trim().split(/\s+/);
assert.deepEqual([majors.length, suits.length, ranks.length], [22, 4, 14]);
const cards = [...majors, ...suits.flatMap((suit) => ranks.map((rank) => suit + rank))];

assert.equal(cards.length, 78);
assert.equal(new Set(cards).size, 78);
assert.deepEqual(tarotMajors.map(({ name }) => name), majors);
assert.deepEqual(Object.keys(tarotSuits), suits);
assert.deepEqual(Object.keys(tarotCourt), ranks.slice(10));

const motifs = [...tarotMajors.map(({ path }) => path), ...Object.values(tarotSuits), ...Object.values(tarotCourt)];
assert.equal(motifs.length, 30);
assert.equal(new Set(motifs).size, 30);
assert.ok(motifs.every((path) => /^M[\d .-]+/.test(path) && path.length >= 30));

const identities = new Set();
const totals = { major: 0, pip: 0, court: 0 };
for (const name of cards) {
  const face = tarotFace(name);
  assert.ok(face, name);
  totals[face.kind]++;
  if (face.kind === "major") {
    assert.equal(face.number, majors.indexOf(name));
    assert.match(face.numeral, face.number === 0 ? /^0$/ : /^[IVX]+$/);
    assert.ok(face.path.trim(), name);
    identities.add(`major:${face.number}`);
    if (process.argv.includes("--table")) console.log(`${name}\t${face.numeral}\t大阿卡纳`);
  } else if (face.kind === "pip") {
    assert.equal(name, face.suit + ranks[face.count - 1]);
    assert.match(face.numeral, /^[IVX]+$/);
    const pips = tarotPips(face.count);
    assert.equal(pips.length, face.count, name);
    assert.equal(new Set(pips.map((point) => point.join(","))).size, face.count, name);
    assert.ok(pips.every(([x, y]) => x >= 30 && x <= 90 && y >= 40 && y <= 140));
    identities.add(`pip:${face.suit}:${face.count}`);
    if (process.argv.includes("--table")) console.log(`${name}\t${face.numeral}\t${face.suit}×${face.count}`);
  } else {
    assert.equal(name, face.suit + face.rank);
    assert.ok(tarotCourt[face.rank] && tarotSuits[face.suit], name);
    identities.add(`court:${face.suit}:${face.rank}`);
    if (process.argv.includes("--table")) console.log(`${name}\t${face.rank}\t${face.suit}`);
  }
}
assert.deepEqual(totals, { major: 22, pip: 40, court: 16 });
assert.equal(identities.size, 78);
assert.equal(tarotFace("星币十一"), undefined);
assert.equal(tarotFace("未收录"), undefined);
assert.deepEqual(tarotPips(1), [[60, 90]]);
console.log("78/78 张已映射，78 个身份唯一，30 个矢量母题无重复或空项。");
