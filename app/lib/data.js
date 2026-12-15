// Shared data helpers, labels and colour scales for the app.
export const SCENARIOS = [
  { key: "m50", label: "2050 · moderate emissions" },
  { key: "m85", label: "2085 · moderate emissions" },
  { key: "h50", label: "2050 · high emissions" },
  { key: "h85", label: "2085 · high emissions" },
];

export const LAYERS = {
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
};
export const NO_DATA = [222, 222, 216];
export const OUT_OF_RANGE = [200, 200, 196];

export const HUNGER_DOMAIN = { us: [0.05, 0.25], nj: [0.06, 0.14] };
export const ACCESS_DOMAIN = { us: [0, 0.2], nj: [0, 0.12] };
// Share-based layers: [property, domain] (the others are 0-100 scores per scenario).
export const SHARE_LAYERS = { hunger: ["fi", HUNGER_DOMAIN], access: ["la", ACCESS_DOMAIN] };
export function colourFor(layer, p, scen, region = "us") {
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
