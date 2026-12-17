// Shared data helpers, labels and colour scales for the app.
export const SCENARIOS = [
  { key: "m50", label: "2050 · moderate emissions" },
  { key: "m85", label: "2085 · moderate emissions" },
  { key: "h50", label: "2050 · high emissions" },
  { key: "h85", label: "2085 · high emissions" },
];

export const LAYERS = {
  yield: { label: "Yield change", legend: "Corn yield vs today, with the factors you switch on" },
  risk: { label: "Crop risk", legend: "Corn crop-risk score (0–100)" },
  hunger: { label: "Food insecurity", legend: "Share of residents food insecure" },
  overlap: { label: "Overlap", legend: "Crop risk × food insecurity (0–100)" },
  access: { label: "Food access", legend: "Low-income residents far from a supermarket (USDA 2019)" },
};

const cache = new Map();
export async function getJSON(path) {
  if (!cache.has(path)) {
    cache.set(path, fetch(path).then((r) => {
      if (!r.ok) throw new Error(`${path}: ${r.status}`);
      return r.json();
    }));
  }
  return cache.get(path);
}

function lerp(a, b, t) { return a + (b - a) * t; }
function ramp(stops) {
  return (t) => {
    if (t == null || Number.isNaN(t)) return null;
    const x = Math.max(0, Math.min(1, t)) * (stops.length - 1);
    const i = Math.min(Math.floor(x), stops.length - 2);
    const f = x - i;
    return stops[i].map((v, k) => Math.round(lerp(v, stops[i + 1][k], f)));
  };
}
// Sequential ramps (light -> dark), chosen to stay distinct for common colour-vision deficiencies.
export const RAMPS = {
  risk: ramp([[254, 240, 217], [253, 204, 138], [252, 141, 89], [215, 48, 31], [127, 0, 0]]),
  hunger: ramp([[239, 243, 255], [189, 215, 231], [107, 174, 214], [49, 130, 189], [8, 69, 148]]),
  overlap: ramp([[247, 244, 249], [212, 185, 218], [201, 148, 199], [221, 28, 119], [103, 0, 31]]),
  access: ramp([[247, 252, 245], [199, 233, 192], [116, 196, 118], [35, 139, 69], [0, 68, 27]]),
  // diverging: loss (red) - no change (pale) - gain (green)
  yield: ramp([[165, 0, 38], [244, 109, 67], [247, 245, 235], [102, 189, 99], [0, 104, 55]]),
};
export const YIELD_DOMAIN = 40; // colour scale runs from -40% to +40%

// Factors behind the projected yield (D-1410). Values are % effects per county and scenario,
// exported as properties `<code><scenario>`; switched-on factors multiply together.
export const FACTORS = [
  { code: "ft", label: "Better seed and farming", note: "technology trend, 2000–2025 line of best fit", tech: true },
  { code: "fe", label: "Extreme heat", note: "daily highs above 29 °C (84 °F)" },
  { code: "fg", label: "Longer, warmer season", note: "growing degree-days 10–29 °C" },
  { code: "fr", label: "Rain changes", note: "season rain" },
  { code: "fl", label: "Earlier planting", note: "warmer springs" },
  { code: "fp", label: "Pests", note: "rough: warmer winters only" },
];
export const ALL_ON = Object.fromEntries(FACTORS.map((f) => [f.code, true]));

// Combine the switched-on factors for one county (p = properties or a trend row with codes and no suffix).
// model "farm" = farm-yield model (per-factor), "trial" = old field-trial stress model (climate as one number).
export function combine(p, scen, on, model = "farm") {
  const g = (c) => p[c + scen];
  const inRange = model === "trial" ? (g("j") ?? g("i")) !== 0 : g("i") !== 0;
  if (!inRange) return { value: null, inRange: false };
  let m = 1, any = false;
  if (model === "trial") { m *= 1 + (g("fo") ?? 0) / 100; any = true; }
  for (const f of FACTORS) {
    if (!on[f.code] || (model === "trial" && !f.tech)) continue;
    const v = g(f.code);
    if (v == null) continue;
    m *= 1 + v / 100; any = true;
  }
  // no trend value = county without a trend line (little corn); the panel rows always carry ft
  return { value: any ? 100 * (m - 1) : 0, inRange: true, noTrend: on.ft && g("ft") == null };
}
export const NO_DATA = [222, 222, 216];
export const OUT_OF_RANGE = [200, 200, 196];

export const HUNGER_DOMAIN = { us: [0.05, 0.25], nj: [0.06, 0.14] };
export const ACCESS_DOMAIN = { us: [0, 0.2], nj: [0, 0.12] };
// Share-based layers: [property, domain] (the others are 0-100 scores per scenario).
export const SHARE_LAYERS = { hunger: ["fi", HUNGER_DOMAIN], access: ["la", ACCESS_DOMAIN] };
export function colourFor(layer, p, scen, region = "us", on = ALL_ON, model = "farm") {
  if (layer === "yield") {
    const r = combine(p, scen, on, model);
    if (!r.inRange) return OUT_OF_RANGE;
    if (r.value == null || p.ac === 0 || r.noTrend) return NO_DATA; // no trend line: too little corn data
    return RAMPS.yield((r.value / YIELD_DOMAIN + 1) / 2);
  }
  if (SHARE_LAYERS[layer]) {
    const [key, dom] = SHARE_LAYERS[layer];
    const [a, b] = dom[region];
    return p[key] == null ? NO_DATA : RAMPS[layer]((p[key] - a) / (b - a));
  }
  const v = p[(layer === "risk" ? "r" : "o") + scen];
  if (p["i" + scen] === 0) return OUT_OF_RANGE;
  return v == null ? NO_DATA : RAMPS[layer](v / 100);
}

export const pct = (x, d = 0) => (x == null ? "–" : `${(x * 100).toFixed(d)}%`);
export const num = (x, d = 0) => (x == null ? "–" : Number(x).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }));
export const signed = (x, d = 0) => (x == null ? "–" : `${x > 0 ? "+" : ""}${x.toFixed(d)}`);
