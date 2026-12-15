"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { getJSON, num } from "@/lib/data";

const QCOL = { "high yield, stable": "#3c7a4a", "high yield, stress-sensitive": "#c98b1d", "low yield, stable": "#5b84a8", "low yield, stress-sensitive": "#b4491f" };

export default function HybridExplorer() {
  const [data, setData] = useState(null);
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(null);
  const canvas = useRef(null);
  useEffect(() => { getJSON("/data/hybrids.json").then(setData); }, []);
  const rows = useMemo(() => data ? data.rows.map((r) => Object.fromEntries(data.cols.map((c, i) => [c, r[i]]))) : [], [data]);
  const ext = useMemo(() => {
    if (!rows.length) return null;
    const xs = rows.map((r) => r.adj_mean), ys = rows.map((r) => r.slope);
    return { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys),
      mx: [...xs].sort((a, b) => a - b)[xs.length >> 1], my: [...ys].sort((a, b) => a - b)[ys.length >> 1] };
  }, [rows]);
  const matches = useMemo(() => {
    const s = q.trim().toUpperCase();
    return s.length < 2 ? [] : rows.filter((r) => r.hybrid.toUpperCase().includes(s)).slice(0, 200);
  }, [q, rows]);
  const W = 760, H = 520, P = 48;
  const X = (v) => P + (v - ext.x0) / (ext.x1 - ext.x0) * (W - 2 * P);
  const Y = (v) => H - P - (v - ext.y0) / (ext.y1 - ext.y0) * (H - 2 * P);

  useEffect(() => {
    if (!ext || !canvas.current) return;
    const c = canvas.current, dpr = window.devicePixelRatio || 1;
    c.width = W * dpr; c.height = H * dpr;
    const g = c.getContext("2d"); g.scale(dpr, dpr); g.clearRect(0, 0, W, H);
    const hit = new Set(matches.map((m) => m.hybrid));
    for (const r of rows) {
      g.globalAlpha = hit.size ? (hit.has(r.hybrid) ? 1 : 0.12) : 0.55;
      g.fillStyle = QCOL[r.quadrant] || "#888";
      g.beginPath(); g.arc(X(r.adj_mean), Y(r.slope), hit.has(r.hybrid) ? 3.5 : 2, 0, 7); g.fill();
    }
    g.globalAlpha = 1;
  }, [rows, ext, matches]);

  function pick(e) {
    const b = e.currentTarget.getBoundingClientRect();
    const px = (e.clientX - b.left) * W / b.width, py = (e.clientY - b.top) * H / b.height;
    let best = null, bd = 64;
    for (const r of rows) { const d = (X(r.adj_mean) - px) ** 2 + (Y(r.slope) - py) ** 2; if (d < bd) { bd = d; best = r; } }
    setSel(best);
  }

  return (
    <div className="page">
      <h1>Hybrid explorer</h1>
      <p className="muted" style={{ maxWidth: 760 }}>Each dot is one of {num(rows.length)} experimental corn hybrids from the Genomes to Fields trials,
        tested in at least 8 environments. Right = higher yield (adjusted for where it was grown). Up = holds up better than the average hybrid
        when heat and drought around flowering get worse. The best place to be is the top right.</p>
      <div className="controls" style={{ marginBottom: 10 }}>
        <input type="search" placeholder="Search a hybrid or parent, e.g. PHZ51 or B73" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 320 }} aria-label="Search hybrids" />
        {q.length >= 2 && <span className="small muted">{matches.length === 200 ? "200+" : matches.length} matches</span>}
      </div>
      {ext && (
        <div style={{ position: "relative", width: "100%", maxWidth: W }}>
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ position: "absolute", inset: 0 }} aria-hidden="true">
            <line x1={X(ext.mx)} x2={X(ext.mx)} y1={P} y2={H - P} stroke="#999" strokeDasharray="4 4" />
            <line x1={P} x2={W - P} y1={Y(ext.my)} y2={Y(ext.my)} stroke="#999" strokeDasharray="4 4" />
            <text x={W - P} y={P - 8} textAnchor="end" fontSize="12" fill="#3c7a4a">high yield, stable</text>
            <text x={P} y={H - P + 32} fontSize="12" fill="#b4491f">low yield, stress-sensitive</text>
            <text x={W / 2} y={H - 8} textAnchor="middle" fontSize="12">average yield, t/ha (adjusted)</text>
            <text x={14} y={H / 2} textAnchor="middle" fontSize="12" transform={`rotate(-90 14 ${H / 2})`}>stress response vs. average hybrid</text>
            {[ext.x0, ext.mx, ext.x1].map((v) => <text key={v} x={X(v)} y={H - P + 16} fontSize="10" textAnchor="middle" fill="#5f6b69">{v.toFixed(1)}</text>)}
            {sel && <circle cx={X(sel.adj_mean)} cy={Y(sel.slope)} r="7" fill="none" stroke="#1c2626" strokeWidth="2" />}
          </svg>
          <canvas ref={canvas} onClick={pick} style={{ width: "100%", aspectRatio: `${W}/${H}`, display: "block", cursor: "crosshair" }} aria-label="Quadrant plot of hybrids" />
        </div>
      )}
      {sel && (
        <div className="card" style={{ maxWidth: 760, marginTop: 10 }}>
          <b>{sel.hybrid}</b> · tester {sel.tester} · tested in {sel.n_envs} environments<br />
          Adjusted yield {sel.adj_mean} t/ha · stress response {sel.slope > 0 ? "+" : ""}{sel.slope} t/ha per unit of stress ·
          resilience rank {num(sel.rank)} of {num(rows.length)} ({sel.quadrant})
        </div>
      )}
      {matches.length > 0 && (
        <table className="t" style={{ maxWidth: 760, marginTop: 14 }}>
          <thead><tr><th>Hybrid</th><th>Envs</th><th>Yield</th><th>Stress response</th><th>Rank</th></tr></thead>
          <tbody>{matches.slice(0, 50).sort((a, b) => a.rank - b.rank).map((r) => (
            <tr key={r.hybrid} onClick={() => setSel(r)} style={{ cursor: "pointer" }}><td>{r.hybrid}</td><td className="n">{r.n_envs}</td><td className="n">{r.adj_mean}</td><td className="n">{r.slope}</td><td className="n">{r.rank}</td></tr>
          ))}</tbody>
        </table>
      )}
    </div>
  );
}
