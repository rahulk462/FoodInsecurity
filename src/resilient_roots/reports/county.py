"""Phase 10: one-page plain-English report per county (HTML; PDF via headless Chromium).

    rr-run --crop corn --step reports            # every county, HTML
    python -m resilient_roots.reports.pdf 34033  # PDF for chosen counties
See docs/methods.md D-1001..D-1004.
"""
from __future__ import annotations

import datetime as dt
import json

import numpy as np
import pandas as pd
from jinja2 import Environment, PackageLoader, select_autoescape

from resilient_roots.config import PROCESSED_DIR, Crop
from resilient_roots.nj.layer import haversine_miles, verified_sites

STATE_NAMES = {
    "AL": "Alabama", "AR": "Arkansas", "AZ": "Arizona", "CA": "California", "CO": "Colorado", "CT": "Connecticut",
    "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "IA": "Iowa", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "MA": "Massachusetts",
    "MD": "Maryland", "ME": "Maine", "MI": "Michigan", "MN": "Minnesota", "MO": "Missouri", "MS": "Mississippi",
    "MT": "Montana", "NC": "North Carolina", "ND": "North Dakota", "NE": "Nebraska", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NV": "Nevada", "NY": "New York", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VA": "Virginia", "VT": "Vermont", "WA": "Washington",
    "WI": "Wisconsin", "WV": "West Virginia", "WY": "Wyoming",
}
TREND = [("ssp245", "mid_century", "Around 2050, moderate emissions"),
         ("ssp245", "late_century", "Around 2085, moderate emissions"),
         ("ssp585", "mid_century", "Around 2050, high emissions"),
         ("ssp585", "late_century", "Around 2085, high emissions")]
FIND_FOOD = "Feeding America's food bank finder (feedingamerica.org/find-your-local-foodbank)"


def _env():
    return Environment(loader=PackageLoader("resilient_roots.reports", "templates"),
                       autoescape=select_autoescape(["html", "j2"]))


def _round_acres(a: float) -> str:
    if not a or np.isnan(a):
        return "None"
    if a < 1000:
        return f"{a:,.0f}"
    return f"{a / 1000:,.0f},000" if a >= 10000 else f"{a:,.0f}"


FACTORS = [("tech_gain_pct", "Better seed and farming"), ("part_edd_pct", "Extreme heat (days above 29 °C)"),
           ("part_gdd_pct", "Longer, warmer season"), ("part_rain_pct", "Rain changes"),
           ("part_planting_pct", "Earlier planting"), ("part_pests_proxy_pct", "Pests (warmer winters)")]


def factor_rows(r: pd.Series) -> list[dict]:
    """Each factor's own effect (% of yield) for one county and scenario, plus the net change vs today (D-1411)."""
    def pct0(v):
        return "–" if v is None else ("0%" if abs(v) < 0.5 else f"{v:+.0f}%")
    rows = [{"label": lab, "value": float(r[col]) if pd.notna(r.get(col)) else None} for col, lab in FACTORS]
    for x in rows:
        x["txt"] = pct0(x["value"])
    rows.append({"label": "Soils", "value": None, "note": "no clear effect found"})
    return rows


def lede(c: pd.Series, mid: dict) -> str:
    if not c["acres"]:
        return ("Little or no grain corn is grown here, so changes in corn yields matter less for local farms. "
                "The food-insecurity picture below still applies.")
    if mid["yield_change"] is None:
        return ("Corn is grown here, but the projected summer heat is beyond anything US corn counties saw in "
                "2000–2025, so we do not estimate future yields.")
    if mid.get("net") is None:
        return (f"By about 2050, hotter summers would cut corn yields here by about {abs(mid['yield_change']):.0f}%, "
                f"partly offset by a longer growing season (already counted).")
    net = mid["net"]
    word = "about the same as" if abs(net) < 2 else (f"about {abs(net):.0f}% {'more than' if net > 0 else 'less than'}")
    return (f"By about 2050, a normal year here would grow {word} today's corn crop. Better seed and farming add "
            f"about {mid['tech']:.0f}%, extreme heat takes away about {abs(mid['heat']):.0f}%, and a longer warm "
            f"season gives back about {mid['warm']:.0f}%. Rain, planting dates and pests change little.")


def farming_sentence(c: pd.Series) -> str:
    """Today's yield, the technology trend, and the projected yield around 2050 (D-1406)."""
    if not c["acres"] or pd.isna(c.get("projected_yield_bu")) or pd.isna(c.get("trend_yield_today_bu")):
        return ""
    return (f"Farms here grow about {c['trend_yield_today_bu']:.0f} bushels of corn per acre in a normal year today. "
            f"Better seed, equipment and methods have added about {c['trend_slope_bu_per_year']:.1f} bushels per acre "
            f"each year since 2000. If that keeps up, a normal year around 2050 would give about "
            f"{c['tech_trend_yield_bu']:.0f} bushels. Hotter summers take about "
            f"{abs(c['climate_yield_change_pct']):.0f}% of that back, leaving about {c['projected_yield_bu']:.0f} bushels "
            f"(climate models range {c['projected_yield_low_bu']:.0f}–{c['projected_yield_high_bu']:.0f}): "
            f"{abs(c['projected_change_vs_today_pct']):.0f}% {'more' if c['projected_change_vs_today_pct'] >= 0 else 'less'} "
            f"than today.")


def caveats(c: pd.Series) -> list[str]:
    k = ["These are estimates built from past farm yields, field trials and climate models, not forecasts for any single year."]
    if c.get("acres_source", "") and str(c.get("acres_source")).startswith("census"):
        k.append("Corn acreage comes from the Census of Agriculture, which is updated only every five years.")
    k.append("The heat losses come from how real farm yields dropped in hot years from 2000 to 2025. Farmers may find "
             "new ways to cope with heat that past years don't show, so losses could be smaller.")
    k.append("We assume yields keep rising at the 2000–2025 pace. No one knows if they will, especially after 2050.")
    k.append("Earlier planting in warmer springs is included, but it barely changes the result. Pests are only "
             "included roughly, through warmer winters.")
    if c.get("check_small_population"):
        k.append("Fewer than 5,000 people live here, so the food-insecurity rate is less certain.")
    if c.get("check_wide_model_spread"):
        k.append("Climate models disagree a lot about this county; treat the yield change as rough.")
    k.append("Food insecurity numbers are from 2022 and may have changed since.")
    return k


def build(crop: Crop, write: bool = True, fips: list[str] | None = None) -> dict:
    d = crop.processed_dir
    ov = pd.read_parquet(d / "overlay" / "county_overlay.parquet")
    hy = pd.read_parquet(d / "risk" / "county_hybrid_yield.parquet")
    hy = hy[(hy["scenario"] == "ssp245") & (hy["period"] == "mid_century")]
    sites, _ = verified_sites()
    env = _env()
    tpl = env.get_template("county.html.j2")
    out = d / "reports"
    out.mkdir(parents=True, exist_ok=True)
    keys = ov.set_index(["fips", "scenario", "period"])
    head = ov[(ov["scenario"] == "ssp245") & (ov["period"] == "mid_century")].set_index("fips")
    if fips:
        head = head.loc[[f for f in fips if f in head.index]]
    hy_by = {f: g for f, g in hy.groupby("fips")}
    gen = dt.date.today().isoformat()
    written = []
    for f, c in head.iterrows():
        c = c.copy()
        c["fips"] = f
        c["state_name"] = STATE_NAMES.get(c["state_abbr"], c["state_abbr"])
        trend = []
        for sc, pe, label in TREND:
            r = keys.loc[(f, sc, pe)]
            ok = bool(r["in_data_range"])
            trend.append({"label": label, "ok": ok,
                          "net": float(r["projected_change_vs_today_pct"]) if ok and pd.notna(r["projected_change_vs_today_pct"]) else None,
                          "climate": float(r["climate_yield_change_pct"]) if ok else None,
                          "factors": factor_rows(r) if ok else []})
        head_r = keys.loc[(f, "ssp245", "mid_century")]
        fac = trend[0]["factors"]
        net0 = trend[0]["net"]
        vals = [abs(x["value"]) for x in fac if x["value"] is not None] + ([abs(net0)] if net0 is not None else [])
        mid = {"yield_change": trend[0]["climate"], "net": net0,
               "tech": float(head_r["tech_gain_pct"]) if pd.notna(head_r.get("tech_gain_pct")) else None,
               "heat": float(head_r["part_edd_pct"]) if trend[0]["ok"] else None,
               "warm": float(head_r["part_gdd_pct"]) if trend[0]["ok"] else None}
        if mid["tech"] is None:
            mid["net"] = None
        mid["change_txt"] = (f"{mid['net']:+.0f}%" if mid["net"] is not None else
                             f"{mid['yield_change']:+.0f}%" if mid["yield_change"] is not None else "n/a")
        g = hy_by.get(f)
        hybrids, gap_txt = [], ""
        if g is not None and len(g):
            g = g.sort_values("yield_median", ascending=False)
            top = g[g["group"] == "most resilient"].head(3)
            avg = g[g["group"] == "average"]
            bot = g[g["group"] == "least resilient"].tail(2)
            hybrids = pd.concat([top, avg.assign(hybrid="a typical variety"), bot]).to_dict("records")
            gap = top["yield_median"].mean() - bot["yield_median"].mean()
            gap_txt = f"{gap:.1f} tons per hectare ({gap / avg['yield_median'].iloc[0]:.0%} of a typical yield)"
        fi = c["fi_rate"]
        fi_sentence = (f"In {int(c['data_year'])}, about {fi:.0%} of people here ({c['fi_count']:,.0f}) were food insecure, "
                       f"higher than in {c['fi_pct']:.0f}% of US counties." if pd.notna(fi) else
                       "No food-insecurity estimate is available for this county.")
        pantries, pantry_note = [], (f"We do not have a verified list of food pantries for this county yet. "
                                     f"To find help nearby, use {FIND_FOOD} or call 211.")
        here = sites[sites["county_fips"].astype(str) == f] if len(sites) else sites
        if len(here):  # D-905: only sites inside the county; the list is partial
            dist = haversine_miles(c["lat"], c["lon"], here["lat"].to_numpy(), here["lon"].to_numpy())
            pantries = here.assign(miles=dist).nsmallest(5, "miles").to_dict("records")
            pantry_note = (f"Some food pantries in this county (our list is not complete yet). "
                           f"For more, use {FIND_FOOD} or call 211.")
        la = c.get("la_lowinc_share")
        access_sentence = (f"About {la:.0%} of residents ({c['la_lowinc_pop']:,.0f} people) have low incomes and live more "
                           "than a mile from a supermarket or large grocery store (more than 10 miles in rural areas), "
                           "according to the USDA's 2019 Food Access Research Atlas."
                           if la is not None and pd.notna(la) else "")
        html = tpl.render(
            c=c, lede=lede(c, mid), mid=mid, trend=trend, factors=fac if c["acres"] else [], net0=net0,
            chart_max=max(vals) * 1.25 if vals else 1, hybrids=hybrids, gap_txt=gap_txt,
            acres_txt=_round_acres(c["acres"]), fi_txt=f"{fi:.0%}" if pd.notna(fi) else "n/a",
            farming_sentence=farming_sentence(c), fi_sentence=fi_sentence, access_sentence=access_sentence, pantries=pantries, pantry_note=pantry_note, caveats=caveats(c),
            risk_txt=f"{c['crop_risk_score']:.0f}" if pd.notna(c["crop_risk_score"]) else "n/a",
            overlap_txt=f"{c['overlap_score']:.0f}" if pd.notna(c["overlap_score"]) else "n/a", generated=gen)
        if write:
            (out / f"{f}.html").write_text(html, encoding="utf-8")
        written.append(f)
    if write and not fips:
        idx = head.reset_index()[["fips", "county_name", "state_abbr"]].sort_values(["state_abbr", "county_name"])
        rows = "\n".join(f'<li><a href="{r.fips}.html">{r.county_name}, {r.state_abbr}</a></li>' for r in idx.itertuples())
        (out / "index.html").write_text(
            f'<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>County reports</title>'
            f'<body style="font-family:system-ui;max-width:760px;margin:2em auto"><h1>Resilient Roots county reports</h1>'
            f'<ul style="columns:3">{rows}</ul></body></html>', encoding="utf-8")
    report = {"reports_written": len(written), "out_dir": str(out.relative_to(PROCESSED_DIR.parent.parent))}
    if write and not fips:
        (out / "reports_report.json").write_text(json.dumps(report, indent=2))
    return {"report": report}
