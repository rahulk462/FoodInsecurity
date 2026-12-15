"use client";
import { useEffect, useState } from "react";
import { getJSON } from "@/lib/data";

const MODEL = { env_mean: "Site-year average only", hybrid_mean: "+ hybrid's past average", A_gblup: "A: DNA markers (GBLUP)", B_gblup_ec: "B: A + weather covariates", C_reaction: "C: B + genotype × weather" };
const SCHEME = { CV1: "New hybrids, known site-years", CV0: "Known hybrids, new years", CV00: "New hybrids in new years" };

export default function MethodsTable() {
  const [m, setM] = useState(null);
  useEffect(() => { getJSON("/data/meta.json").then(setM); }, []);
  if (!m) return null;
  return (
    <div style={{ overflowX: "auto", fontFamily: "var(--sans)" }}>
      <table className="t">
        <thead><tr><th>Test</th><th>Model</th><th>Correlation within site-year</th><th>Error (t/ha)</th></tr></thead>
        <tbody>{m.cv.map((r, i) => (
          <tr key={i}><td>{SCHEME[r.scheme]}</td><td>{MODEL[r.model]}</td>
            <td className="n">{r.r_within_env > 0.001 ? r.r_within_env.toFixed(2) : "–"}</td><td className="n">{r.rmse.toFixed(2)}</td></tr>))}</tbody>
      </table>
      <p className="small muted">Correlation between predicted and observed yield among hybrids in the same site-year (higher is better); error = root-mean-square error. Five-fold cross-validation.</p>
    </div>
  );
}
