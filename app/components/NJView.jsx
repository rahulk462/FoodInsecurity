"use client";
import { useEffect, useState } from "react";
import CountyMap from "@/components/MapClient";
import { getJSON, pct, num, signed } from "@/lib/data";

export default function NJView() {
  const [nj, setNj] = useState(null);
  useEffect(() => { getJSON("/data/nj.json").then(setNj); }, []);
  const rows = nj ? [...nj.counties].sort((a, b) => (b.overlap ?? 0) - (a.overlap ?? 0)) : [];
  return (
    <>
      <CountyMap region="nj" sites={nj?.sites || []} />
      <div className="page">
        <h1>New Jersey, county by county</h1>
        <p className="muted" style={{ maxWidth: 720 }}>
          New Jersey grows about {nj ? num(nj.counties.reduce((s, c) => s + (c.acres || 0), 0)) : "…"} acres of grain corn,
          mostly in Salem, Warren, Hunterdon, Burlington and Gloucester. Summers here are wetter than in the Corn Belt,
          so projected losses are smaller, but the southwest combines the most corn with some of the state's highest
          food-insecurity rates. Figures below are for around 2050 under moderate emissions.
        </p>
        {nj && nj.sites.length === 0 && (
          <p className="card small">Food bank and pantry locations are not on the map yet: we only show sites with a verified
            address, and that list is still being collected. To find food help now, call 211 or visit the Community FoodBank of
            New Jersey or Food Bank of South Jersey websites.</p>
        )}
        <div style={{ overflowX: "auto" }}>
          <table className="t">
            <thead><tr><th>County</th><th>Corn acres</th><th>Hot days at flowering (now → 2050)</th><th>Water shortfall, mm (now → 2050)</th><th>Yield change</th><th>Food insecure</th><th>Overlap</th><th>What the data shows</th></tr></thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.fips}>
                  <td><b>{c.name}</b></td><td className="n">{num(c.acres)}</td>
                  <td className="n">{num(c.heat0, 1)} → {num(c.heat, 1)}</td>
                  <td className="n">{num(c.def0)} → {num(c.def)}</td>
                  <td className="n">{signed(c.y, 1)}%</td><td className="n">{pct(c.fi)}</td>
                  <td className="n">{num(c.overlap)}</td>
                  <td className="small" style={{ minWidth: 280 }}>{c.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
