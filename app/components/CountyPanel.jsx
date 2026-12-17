"use client";
import { useEffect, useState } from "react";
import { SCENARIOS, ALL_ON, combine, getJSON, pct, num, signed } from "@/lib/data";
import FactorToggles from "@/components/FactorToggles";

function TrendChart({ trend }) {
  const rows = SCENARIOS.map((s) => ({ ...s, t: trend.find((x) => x.k === s.key) }));
  // net change vs today (technology + every climate factor); range from the climate models' spread
  rows.forEach((r) => {
    if (r.t && r.t.in && r.t.net != null && r.t.today) {
      r.t = { ...r.t, y: r.t.net, lo: 100 * (r.t.plo / r.t.today - 1), hi: 100 * (r.t.phi / r.t.today - 1) };
    } else if (r.t) r.t = { ...r.t, in: false };
  });
  const max = Math.max(4, ...rows.flatMap((r) => (r.t && r.t.in ? [Math.abs(r.t.lo ?? 0), Math.abs(r.t.hi ?? 0), Math.abs(r.t.y ?? 0)] : [])));
  const W = 340, x0 = 150, sc = (W - x0 - 40) / max;
  const xm = x0 + (W - x0) / 2, sc2 = ((W - x0) / 2 - 30) / max; // zero in the middle: gains right, losses left
  return (
    <svg viewBox={`0 0 ${W} ${rows.length * 26 + 6}`} width="100%" role="img" aria-label="Yield change by scenario">
      <line x1={xm} x2={xm} y1={2} y2={rows.length * 26 + 2} stroke="#aaa" />
      {rows.map((r, i) => {
        const y = 4 + i * 26;
        if (!r.t || !r.t.in) return (
          <g key={r.key}><text x={0} y={y + 13} fontSize="11">{r.label}</text>
            <text x={x0 + 6} y={y + 13} fontSize="11" fill="#5f6b69">not projected</text></g>);
        const X = (v) => xm + v * sc2;
        return (
          <g key={r.key}>
            <text x={0} y={y + 13} fontSize="11">{r.label}</text>
            <rect x={Math.min(X(0), X(r.t.y))} y={y + 3} width={Math.abs(r.t.y) * sc2} height={13} fill={r.t.y < 0 ? "#b4491f" : "#3c7a4a"} opacity=".85" />
            <line x1={X(r.t.lo)} x2={X(r.t.hi)} y1={y + 9.5} y2={y + 9.5} stroke="#1c2626" strokeWidth="1.3" />
            <text x={r.t.y < 0 ? Math.min(X(r.t.y), X(r.t.lo)) - 3 : Math.max(X(r.t.y), X(r.t.hi)) + 3} y={y + 13} fontSize="11" textAnchor={r.t.y < 0 ? "end" : "start"}>{signed(r.t.y)}%</text>
          </g>);
      })}
    </svg>
  );
}

function FarmingVsHeat({ t, slope }) {
  if (!t || !t.in || t.today == null || t.proj == null) return null;
  const W = 340, x0 = 150, max = Math.max(t.today, t.tech, t.phi ?? 0) * 1.08, sc = (W - x0 - 44) / max;
  const rows = [
    { l: "today (normal year)", v: t.today, c: "#5f6b69" },
    { l: "better farming only", v: t.tech, c: "#3c7a4a" },
    { l: "farming + all climate factors", v: t.proj, c: "#1c2626", lo: t.plo, hi: t.phi },
  ];
  return (
    <>
      <svg viewBox={`0 0 ${W} ${rows.length * 24 + 6}`} width="100%" role="img" aria-label="Corn yield today, with better farming, and with climate">
        {rows.map((r, i) => {
          const y = 4 + i * 24;
          return (
            <g key={r.l}>
              <text x={0} y={y + 13} fontSize="11">{r.l}</text>
              <rect x={x0} y={y + 3} width={r.v * sc} height={13} fill={r.c} opacity=".85" />
              {r.lo != null && <line x1={x0 + r.lo * sc} x2={x0 + r.hi * sc} y1={y + 9.5} y2={y + 9.5} stroke="#1c2626" strokeWidth="1.3" />}
              <text x={x0 + Math.max(r.v, r.hi ?? 0) * sc + 4} y={y + 13} fontSize="11">{num(r.v)}</text>
            </g>);
        })}
      </svg>
      <p className="small muted" style={{ marginTop: 2 }}>Bushels per acre. Better seed and methods have added about {num(slope, 1)} bu/acre a year since 2000;
        we assume that continues. Net change vs today: {signed(t.net)}%.</p>
    </>
  );
}

function FactorResult({ t, on, model }) {
  if (!t || t.ft === undefined) return null;
  const p = { ...t, i: t.in ? 1 : 0, j: t.intrial ? 1 : 0 };
  const r = combine(p, "", on, model);
  if (!r.inRange || r.value == null) return <p className="small muted">Not projected: {model === "trial" ? "beyond what the field trials covered" : "hotter than any US corn county in 2000–2025"}.</p>;
  const bu = t.today != null && (on.ft ? t.ft != null : true) ? t.today * (1 + r.value / 100) : null;
  return (
    <p className="factor-result">
      <b className={r.value < 0 ? "neg" : "pos"}>{signed(r.value, 0)}%</b> corn yield vs today{bu != null && <> · about {num(bu)} bushels per acre (today {num(t.today)})</>}
      <br /><span className="small muted">{on.ft ? "Includes" : "Leaves out"} the technology trend. Switch factors to see what each one does{t.ddeg != null && model === "farm" ? `; this county gets about ${num(t.ddeg)} more degree-days above 29 °C per summer` : ""}.</span>
    </p>
  );
}

function HybridChart({ rows }) {
  if (!rows || !rows.length) return <p className="small muted">No variety projections here: the climate is beyond what the trials covered.</p>;
  const lo = Math.min(...rows.map((r) => r.lo)), hi = Math.max(...rows.map((r) => r.hi));
  const W = 340, x0 = 150, sc = (W - x0 - 12) / (hi - lo || 1), X = (v) => x0 + (v - lo) * sc;
  const col = { m: "#3c7a4a", l: "#b4491f", a: "#1c2626" };
  return (
    <svg viewBox={`0 0 ${W} ${rows.length * 20 + 22}`} width="100%" role="img" aria-label="Projected yield by hybrid with range">
      {rows.map((r, i) => {
        const y = 8 + i * 20;
        return (
          <g key={r.h}>
            <text x={0} y={y + 4} fontSize="10" fill={col[r.g]}>{r.h === "average hybrid" ? "typical variety" : r.h.length > 24 ? r.h.slice(0, 23) + "…" : r.h}</text>
            <line x1={X(r.lo)} x2={X(r.hi)} y1={y} y2={y} stroke={col[r.g]} strokeWidth="1.5" />
            <circle cx={X(r.m)} cy={y} r="3.5" fill={col[r.g]} />
          </g>);
      })}
      <text x={x0} y={rows.length * 20 + 18} fontSize="10" fill="#5f6b69">{lo.toFixed(1)}</text>
      <text x={W - 4} y={rows.length * 20 + 18} fontSize="10" fill="#5f6b69" textAnchor="end">{hi.toFixed(1)} t/ha</text>
    </svg>
  );
}

export default function CountyPanel({ fips, scen, onClose, on: onProp, setOn: setOnProp, model: modelProp, setModel: setModelProp }) {
  const [onLocal, setOnLocal] = useState(ALL_ON);
  const [modelLocal, setModelLocal] = useState("farm");
  const on = onProp ?? onLocal, setOn = setOnProp ?? setOnLocal;
  const model = modelProp ?? modelLocal, setModel = setModelProp ?? setModelLocal;
  const [d, setD] = useState(null);
  useEffect(() => { setD(null); getJSON(`/data/county/${fips}.json`).then(setD).catch(() => setD({ error: true })); }, [fips]);
  if (!d) return <aside className="panel">Loading…</aside>;
  if (d.error) return <aside className="panel">No data for this county.<button className="close" onClick={onClose}>×</button></aside>;
  const t = d.trend.find((x) => x.k === scen) || {};
  const label = SCENARIOS.find((s) => s.key === scen)?.label;
  return (
    <aside className="panel" aria-label={`${d.name} details`}>
      <button className="close" onClick={onClose} aria-label="Close">×</button>
      <div className="small muted">{d.state} · {d.fips}</div>
      <h2>{d.name} County</h2>
      <div className="stats">
        <div className="stat"><b>{num(d.acres)}</b><span>acres of grain corn</span></div>
        <div className="stat"><b>{t.in && t.net != null ? signed(t.net) + "%" : "–"}</b><span>corn yield vs today, all factors, {label}</span></div>
        <div className="stat"><b>{pct(d.fi)}</b><span>food insecure ({d.fi_year})</span></div>
        <div className="stat"><b>{pct(d.la)}</b><span>low income and far from a supermarket (USDA 2019)</span></div>
      </div>
      <h3 style={{ fontSize: 15, marginBottom: 2 }}>What drives the projection ({label})</h3>
      <FactorResult t={t} on={on} model={model} />
      {t.ft !== undefined && <FactorToggles on={on} setOn={setOn} model={model} setModel={setModel} values={t} trialValue={t.fo} />}
      {d.note && <p className="small">{d.note}</p>}
      <h3 style={{ fontSize: 15, marginBottom: 2 }}>Bushels per acre: today, better farming, all factors</h3>
      <FarmingVsHeat t={t} slope={d.slope} />
      <h3 style={{ fontSize: 15, marginBottom: 2 }}>All factors together, by period</h3>
      <p className="small muted" style={{ marginTop: 0 }}>Corn yield vs today with better farming and every climate factor; line = range across 6 climate models.</p>
      <TrendChart trend={d.trend} />
      {t.in && t.dhot != null && <p className="small muted">About {num(t.dhot, 0)} more days above 35 °C each growing season ({label}). The field-trial estimate for the same climate is {signed(t.ytrial)}%.</p>}
      <h3 style={{ fontSize: 15, marginBottom: 2 }}>Best and worst varieties</h3>
      <p className="small muted" style={{ marginTop: 0 }}>Projected yield ({label}); dot = typical year, line = bad to good year.</p>
      <HybridChart rows={d.hybrids[scen]} />
      <p className="small">Crop-risk score {t.risk == null ? "–" : num(t.risk)} / 100 · overlap with food insecurity {t.overlap == null ? "–" : num(t.overlap)} / 100</p>
      <a className="btn" href={`/reports/${d.fips}.html`} download={`${d.name}_${d.state}_report.html`}>Download report</a>{" "}
      <a className="small" href={`/reports/${d.fips}.html`} target="_blank" rel="noreferrer">open / print</a>
    </aside>
  );
}
