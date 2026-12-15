"use client";
import { useEffect, useMemo, useState } from "react";
import { getJSON } from "@/lib/data";

export default function GenomeView() {
  const [d, setD] = useState(null);
  const [peak, setPeak] = useState(null);
  useEffect(() => { getJSON("/data/manhattan.json").then((x) => { setD(x); setPeak(x.peaks[0]); }); }, []);
  const pts = useMemo(() => {
    if (!d) return null;
    const rows = d.rows.map(([chr, pos, nlp, beta]) => ({ chr, pos, nlp, beta }));
    const maxPos = {}; rows.forEach((r) => { maxPos[r.chr] = Math.max(maxPos[r.chr] || 0, r.pos); });
    const off = {}; let acc = 0;
    Object.keys(maxPos).map(Number).sort((a, b) => a - b).forEach((c) => { off[c] = acc; acc += maxPos[c]; });
    return { rows: rows.map((r) => ({ ...r, x: r.pos + off[r.chr] })), total: acc, off, maxPos };
  }, [d]);
  if (!d || !pts) return <div className="page">Loading…</div>;
  const W = 1000, H = 340, P = 40, ymax = Math.max(d.bonferroni_nlp + 0.5, ...pts.rows.map((r) => r.nlp));
  const X = (x) => P + x / pts.total * (W - 2 * P), Y = (v) => H - P - v / ymax * (H - 2 * P);
  const peakSet = new Set(d.peaks.map((p) => `${p.chr}_${p.pos}`));
  return (
    <div className="page">
      <h1>Genome view: is stability in a few genes?</h1>
      <p className="muted" style={{ maxWidth: 760 }}>
        For each of {d.rows.length.toLocaleString()} DNA markers we tested whether hybrids carrying it hold up better under heat and drought
        (their Finlay–Wilkinson stability slope), allowing for how related the hybrids are. Taller dots = stronger association.
        <b> No marker crosses the red significance line.</b> Stability is about {Math.round(d.h2 * 100)}% heritable from these markers, but it is
        spread across many small effects rather than a few big genes, at least at this marker density. Click a dot with a ring to see
        the genes nearby (B73 reference genome v5). Treat them as leads, not findings.
      </p>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Manhattan plot">
        {Object.keys(pts.off).map(Number).map((c) => (
          <text key={c} x={X(pts.off[c] + pts.maxPos[c] / 2)} y={H - P + 16} fontSize="11" textAnchor="middle">{c}</text>))}
        <text x={W / 2} y={H - 6} fontSize="11" textAnchor="middle" fill="#5f6b69">chromosome</text>
        <text x={12} y={H / 2} fontSize="11" textAnchor="middle" transform={`rotate(-90 12 ${H / 2})`} fill="#5f6b69">−log10 p</text>
        <line x1={P} x2={W - P} y1={Y(d.bonferroni_nlp)} y2={Y(d.bonferroni_nlp)} stroke="#c0392b" strokeDasharray="5 4" />
        <text x={W - P} y={Y(d.bonferroni_nlp) - 4} fontSize="10" textAnchor="end" fill="#c0392b">significance line (Bonferroni 5%)</text>
        {pts.rows.map((r, i) => {
          const isPeak = peakSet.has(`${r.chr}_${r.pos}`);
          return <circle key={i} cx={X(r.x)} cy={Y(r.nlp)} r={isPeak ? 5 : 2.2} fill={r.chr % 2 ? "#3b6ea5" : "#9cb7d4"}
            stroke={isPeak ? "#1c2626" : "none"} strokeWidth={isPeak ? 1.5 : 0} style={{ cursor: isPeak ? "pointer" : "default" }}
            onClick={() => isPeak && setPeak(d.peaks.find((p) => p.chr === r.chr && p.pos === r.pos))} />;
        })}
      </svg>
      {peak && (
        <div className="card" style={{ marginTop: 12 }}>
          <b>Marker {peak.snp}</b> · chromosome {peak.chr}, position {peak.pos.toLocaleString()} · p = {peak.p.toExponential(1)} (suggestive only)
          <table className="t" style={{ marginTop: 8 }}>
            <thead><tr><th>Gene (v5)</th><th>Symbol</th><th>Product</th><th>Distance</th></tr></thead>
            <tbody>{peak.genes.map((g) => (
              <tr key={g.id}><td><a href={`https://www.maizegdb.org/gene_center/gene/${g.id}`} target="_blank" rel="noreferrer">{g.id}</a></td>
                <td>{g.sym || "–"}</td><td className="small">{g.prod || "–"}</td><td className="n">{g.dist === 0 ? "inside" : `${(g.dist / 1000).toFixed(0)} kb`}</td></tr>))}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}
