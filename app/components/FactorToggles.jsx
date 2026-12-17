"use client";
import { FACTORS, signed } from "@/lib/data";

// On/off switches for the factors behind the projected corn yield (D-1410).
// `values` (optional): this county's % effect per factor code, shown next to each switch.
export default function FactorToggles({ on, setOn, model, setModel, values, trialValue }) {
  const flip = (code) => setOn({ ...on, [code]: !on[code] });
  const trial = model === "trial";
  return (
    <div className="factors">
      <div className="seg" role="group" aria-label="Climate model">
        <button aria-pressed={!trial} onClick={() => setModel("farm")} title="Heat, rain, planting and pest effects measured on real farm yields, 2000–2025">Farm yields (new)</button>
        <button aria-pressed={trial} onClick={() => setModel("trial")} title="One stress index from the field trials, monthly averages">Field trials (old)</button>
      </div>
      <ul>
        {FACTORS.map((f) => {
          const disabled = trial && !f.tech;
          const v = values ? values[f.code] : undefined;
          return (
            <li key={f.code} className={disabled ? "off" : ""}>
              <label>
                <input type="checkbox" checked={!!on[f.code] && !disabled} disabled={disabled} onChange={() => flip(f.code)} />
                <span>{f.label}<small> · {f.note}</small></span>
                {v !== undefined && <b className={v == null ? "" : v < 0 ? "neg" : "pos"}>{v == null ? "–" : signed(v, 1) + "%"}</b>}
              </label>
            </li>);
        })}
        {trial && (
          <li><label><input type="checkbox" checked disabled /><span>Climate as one stress number<small> · heat + dryness at flowering, monthly averages</small></span>
            {trialValue !== undefined && <b className="neg">{trialValue == null ? "–" : signed(trialValue, 1) + "%"}</b>}</label></li>
        )}
        <li className="off"><label><input type="checkbox" disabled /><span>Soils<small> · no clear effect found, so not in the projection</small></span></label></li>
      </ul>
    </div>
  );
}
