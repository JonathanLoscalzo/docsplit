// Fails when messages/es.json and messages/en.json don't have exactly the same keys.
import { readFileSync } from "node:fs";

const flat = (o, p = "") => Object.entries(o).flatMap(([k, v]) => (v && typeof v === "object" ? flat(v, `${p}${k}.`) : [`${p}${k}`]));
const load = (l) => new Set(flat(JSON.parse(readFileSync(new URL(`../messages/${l}.json`, import.meta.url), "utf8"))));
const es = load("es"), en = load("en");
const missing = (a, b) => [...a].filter((k) => !b.has(k));
const noEn = missing(es, en), noEs = missing(en, es);
if (noEn.length || noEs.length) {
  if (noEn.length) console.error("missing in en.json:", noEn.join(", "));
  if (noEs.length) console.error("missing in es.json:", noEs.join(", "));
  process.exit(1);
}
console.log(`messages OK (${es.size} keys in es and en)`);
