"use client";
import { useEffect, useMemo, useState } from "react";
import DeckGL from "@deck.gl/react";
import { GeoJsonLayer, ScatterplotLayer } from "@deck.gl/layers";
import { LAYERS, SCENARIOS, RAMPS, SHARE_LAYERS, YIELD_DOMAIN, ALL_ON, colourFor, combine, getJSON, pct, num, signed, OUT_OF_RANGE } from "@/lib/data";
import CountyPanel from "@/components/CountyPanel";
import FactorToggles from "@/components/FactorToggles";

const VIEWS = {
  us: { longitude: -96.5, latitude: 38.6, zoom: 3.6, pitch: 40, bearing: -8 },
  nj: { longitude: -74.65, latitude: 40.1, zoom: 7.1, pitch: 35, bearing: -10 },
};

function Legend({ layer, region }) {
  const r = RAMPS[layer];
  const stops = [0, 0.25, 0.5, 0.75, 1].map((t) => `rgb(${r(t).join(",")}) ${t * 100}%`).join(",");
  const d = SHARE_LAYERS[layer]?.[1][region];
  const ends = layer === "yield" ? [`−${YIELD_DOMAIN}%`, `+${YIELD_DOMAIN}%`]
    : d ? [`${Math.round(d[0] * 100)}%`, `${Math.round(d[1] * 100)}%+`] : ["0", "100"];
  return (
    <div className="legend">
      <div><b>Colour:</b> {LAYERS[layer].legend}</div>
      <div className="bar" style={{ background: `linear-gradient(90deg, ${stops})` }} />
      <div className="ends"><span>{ends[0]}</span><span>{ends[1]}</span></div>
      <div style={{ marginTop: 6 }}><b>Height:</b> corn crop-risk score</div>
      <div style={{ marginTop: 4 }}>
        <span style={{ display: "inline-block", width: 10, height: 10, background: `rgb(${OUT_OF_RANGE.join(",")})`, marginRight: 6 }} />
        summers hotter than any US corn county in 2000–2025 (not projected)
      </div>
    </div>
  );
}

export default function CountyMap({ region = "us", sites = [] }) {
  const [counties, setCounties] = useState(null);
  const [states, setStates] = useState(null);
  const [layer, setLayer] = useState("yield");
  const [scen, setScen] = useState("m50");
  const [threeD, setThreeD] = useState(true);
  const [hover, setHover] = useState(null);
  const [selected, setSelected] = useState(null);
  const [on, setOn] = useState(ALL_ON);
  const [model, setModel] = useState("farm");

  useEffect(() => {
    getJSON("/data/counties.geojson").then((gj) => {
      if (region === "nj") gj = { ...gj, features: gj.features.filter((f) => f.properties.nj) };
      setCounties(gj);
    });
    getJSON("/data/states.geojson").then(setStates);
  }, [region]);

  const layers = useMemo(() => {
    const out = [];
    if (states) out.push(new GeoJsonLayer({ id: "states", data: states, stroked: true, filled: false, getLineColor: [120, 120, 110], lineWidthMinPixels: 0.8 }));
    if (counties) {
      out.push(new GeoJsonLayer({
        id: "counties", data: counties, pickable: true, stroked: !threeD, filled: true,
        extruded: threeD, wireframe: false,
        // Mostly ambient light so the colour scale reads true on the tops of the columns.
        material: { ambient: 0.8, diffuse: 0.4, shininess: 8, specularColor: [20, 20, 20] },
        getElevation: (f) => (f.properties["r" + scen] ?? 0) * (region === "nj" ? 350 : 700),
        getFillColor: (f) => {
          const c = colourFor(layer, f.properties, scen, region, on, model);
          return selected === f.properties.id ? [30, 40, 40] : c;
        },
        getLineColor: [255, 255, 255, 120], lineWidthMinPixels: 0.3,
        updateTriggers: { getFillColor: [layer, scen, selected, on, model], getElevation: [scen, region] },
        onHover: (info) => setHover(info.object ? { x: info.x, y: info.y, p: info.object.properties } : null),
        onClick: (info) => info.object && setSelected(info.object.properties.id),
        transitions: { getElevation: 400 },
      }));
    }
    if (sites.length) {
      out.push(new ScatterplotLayer({
        id: "sites", data: sites, getPosition: (d) => [d.lon, d.lat, 2000], getRadius: 1200, radiusMinPixels: 3,
        getFillColor: [20, 20, 20], getLineColor: [255, 255, 255], stroked: true, lineWidthMinPixels: 1, pickable: true,
      }));
    }
    return out;
  }, [counties, states, layer, scen, threeD, selected, region, sites, on, model]);

  const narrow = typeof window !== "undefined" && window.innerWidth < 720;
  const base = VIEWS[region];
  const view = { ...base, zoom: base.zoom - (narrow ? 1 : 0), pitch: threeD ? base.pitch : 0 };
  return (
    <div className="mapwrap">
      <DeckGL key={region + threeD} initialViewState={view} controller={{ touchRotate: true }} layers={layers}
        style={{ background: "#f7f5ef" }} />
      <div className="overlay">
        <div className="controls">
          <div className="seg" role="group" aria-label="Colour layer">
            {Object.entries(LAYERS).map(([k, v]) => (
              <button key={k} aria-pressed={layer === k} onClick={() => setLayer(k)}>{v.label}</button>
            ))}
          </div>
          <select value={scen} onChange={(e) => setScen(e.target.value)} aria-label="Scenario">
            {SCENARIOS.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
          </select>
          <div className="seg"><button aria-pressed={threeD} onClick={() => setThreeD(!threeD)}>3D</button></div>
        </div>
        <Legend layer={layer} region={region} />
        {layer === "yield" && (
          <div className="legend">
            <div style={{ marginBottom: 4 }}><b>Factors</b> (switch on/off)</div>
            <FactorToggles on={on} setOn={setOn} model={model} setModel={setModel} />
          </div>
        )}
        {!counties && <div className="legend">Loading counties…</div>}
      </div>
      {hover && (
        <div className="tooltip" style={{ left: hover.x + 12, top: hover.y + 12 }}>
          <b>{hover.p.n}, {hover.p.s}</b><br />
          Food insecure: {pct(hover.p.fi)}<br />
          Low income, far from a supermarket: {pct(hover.p.la)}<br />
          Crop risk: {hover.p["i" + scen] === 0 ? "not projected" : num(hover.p["r" + scen])}<br />
          {layer === "yield" && (() => { const r = combine(hover.p, scen, on, model); return <>Yield vs today (your factors): {r.inRange && r.value != null ? signed(r.value, 0) + "%" : "not projected"}<br /></>; })()}
          {(() => { const c = combine(hover.p, scen, { ...ALL_ON, ft: false }); return <>Yield lost to climate: {c.inRange ? signed(c.value, 0) + "%" : "–"}<br /></>; })()}
          Corn: {num(hover.p.ac)} acres
        </div>
      )}
      {selected && <CountyPanel fips={selected} scen={scen} onClose={() => setSelected(null)}
        on={on} setOn={setOn} model={model} setModel={setModel} />}
    </div>
  );
}
