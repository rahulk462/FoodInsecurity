"""Phase 11: precompute small static files for the web app.

Writes to ``app/public/data`` (and county reports to ``app/public/reports``):

* ``counties.geojson``    simplified CONUS county polygons with every score, all
                          scenarios/periods, as short property keys (D-1102)
* ``county/<fips>.json``  per-county detail: trend, hybrid yields with ranges, notes
* ``hybrids.json``        hybrid rankings for the explorer (quadrant plot)
* ``manhattan.json``      stability scan + candidate genes per peak
* ``nj.json``             NJ county table and verified food-network points
* ``meta.json``           scenario labels, legends, provenance, build time
See docs/methods.md D-1101..D-1104.
"""
from __future__ import annotations

import datetime as dt
import json
import shutil

import geopandas as gpd
import numpy as np
import pandas as pd

from resilient_roots.config import PROCESSED_DIR, PROJECT_ROOT, Crop
from resilient_roots.nj.layer import verified_sites

APP_DATA = PROJECT_ROOT / "app" / "public" / "data"
APP_REPORTS = PROJECT_ROOT / "app" / "public" / "reports"
SIMPLIFY_M = 1500  # metres, in EPSG:5070 (D-1102)
COORD_DECIMALS = 4
NON_CONUS = ["02", "15", "60", "66", "69", "72", "78"]
SCEN = {"ssp245": "m", "ssp585": "h"}       # moderate / high emissions
PER = {"mid_century": "50", "late_century": "85"}


def _r(x, n=2):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), n)


def _round_coords(geom, nd=COORD_DECIMALS):
    from shapely import set_precision
    return set_precision(geom, 10 ** -nd)


# Short property codes for the factor toggles in the app (D-1410).
FACTOR_CODES = {"fe": "part_edd_pct", "fg": "part_gdd_pct", "fr": "part_rain_pct", "fp": "part_pests_proxy_pct",
                "fl": "part_planting_pct", "ft": "tech_gain_pct", "fo": "trial_yield_change_pct"}


def counties_geojson(ov: pd.DataFrame, nj_fips: set) -> dict:
    g = gpd.read_file(PROCESSED_DIR / "counties.gpkg")
    g = g[~g["state_fips"].isin(NON_CONUS)].to_crs(5070)
    g["geometry"] = g.geometry.simplify(SIMPLIFY_M, preserve_topology=True)
    g = g.to_crs(4326)
    g["geometry"] = g.geometry.apply(_round_coords)
    props = {}
    for f, sub in ov.groupby("fips"):
        p = {}
        first = sub.iloc[0]
        p["fi"] = _r(first["fi_rate"], 3)
        p["la"] = _r(first.get("la_lowinc_share"), 3)   # low income + low food access share (USDA 2019)
        p["ac"] = int(first["acres"]) if pd.notna(first["acres"]) else 0
        for _, r in sub.iterrows():
            k = SCEN[r["scenario"]] + PER[r["period"]]
            p[f"r{k}"] = _r(r["crop_risk_score"], 1)      # crop risk 0-100
            p[f"o{k}"] = _r(r["overlap_score"], 1)        # overlap 0-100
            # climate yield change ("y") is not stored: the app multiplies the factor parts (D-1410)
            p[f"i{k}"] = int(bool(r["in_data_range"]))
            # factor toggles (D-1410): % effect of each factor; they multiply to the headline
            # (zeros and missing values are left out to keep the file small; the app reads them as 0)
            for code, col in FACTOR_CODES.items():
                v = _r(r[col], 1)
                if v:
                    p[f"{code}{k}"] = v
            if bool(r["in_trial_range"]) != bool(r["in_data_range"]):
                p[f"j{k}"] = int(bool(r["in_trial_range"]))  # only when it differs from i
        props[f] = p
    feats = []
    for _, row in g.iterrows():
        p = {"id": row["fips"], "n": row["county_name"], "s": row["state_abbr"], **props.get(row["fips"], {})}
        if row["fips"] in nj_fips:
            p["nj"] = 1
        feats.append({"type": "Feature", "properties": p, "geometry": row.geometry.__geo_interface__})
    return {"type": "FeatureCollection", "features": feats}


def states_geojson() -> dict:
    """State outlines for the map (lines only)."""
    g = gpd.read_file(PROCESSED_DIR / "counties.gpkg")
    g = g[~g["state_fips"].isin(NON_CONUS)].to_crs(5070).dissolve("state_abbr").reset_index()
    g["geometry"] = g.geometry.boundary.simplify(3000)
    g = g.to_crs(4326)
    g["geometry"] = g.geometry.apply(_round_coords)
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"s": r["state_abbr"]}, "geometry": r.geometry.__geo_interface__}
        for _, r in g.iterrows()]}


def county_details(ov, hy, nj_notes) -> dict[str, dict]:
    out = {}
    hy = hy.sort_values("yield_median", ascending=False)
    hy_by = {k: g for k, g in hy.groupby(["fips", "scenario", "period"])}
    for f, sub in ov.groupby("fips"):
        first = sub.iloc[0]
        d = {"fips": f, "name": first["county_name"], "state": first["state_abbr"],
             "acres": _r(first["acres"], 0), "fi": _r(first["fi_rate"], 3), "fi_year": int(first["data_year"])
             if pd.notna(first["data_year"]) else None, "pop": _r(first["population_est"], 0),
             "la": _r(first.get("la_lowinc_share"), 3), "la_pop": _r(first.get("la_lowinc_pop"), 0),
             "slope": _r(first.get("trend_slope_bu_per_year"), 2), "trend": [],
             "hybrids": {}}
        for _, r in sub.iterrows():
            k = SCEN[r["scenario"]] + PER[r["period"]]
            d["trend"].append({"k": k, "stress": _r(r["stress_index"]), "dstress": _r(r["delta_stress"]),
                               "y": _r(r["climate_yield_change_pct"], 1), "lo": _r(r["climate_yield_change_pct_low"], 1),
                               "hi": _r(r["climate_yield_change_pct_high"], 1), "in": bool(r["in_data_range"]),
                               "risk": _r(r["crop_risk_score"], 1), "overlap": _r(r["overlap_score"], 1),
                               "heat": _r(r["heat_days_flower"], 1), "deficit": _r(r["water_deficit_mm"], 0),
                               # Phase 14: technology trend + farm-yield climate model (D-1406)
                               "today": _r(r["trend_yield_today_bu"], 0), "tech": _r(r["tech_trend_yield_bu"], 0),
                               "proj": _r(r["projected_yield_bu"], 0), "plo": _r(r["projected_yield_low_bu"], 0),
                               "phi": _r(r["projected_yield_high_bu"], 0), "net": _r(r["projected_change_vs_today_pct"], 1),
                               "dhot": _r(r["d_hot_days35"], 1), "ytrial": _r(r["trial_yield_change_pct"], 1),
                               "intrial": bool(r["in_trial_range"]), "ddeg": _r(r["d_edd"], 0),
                               **{code: _r(r[col], 1) for code, col in FACTOR_CODES.items()}})
            g = hy_by.get((f, r["scenario"], r["period"]))
            if g is not None:
                d["hybrids"][k] = [{"h": x.hybrid, "g": x.group[0], "m": _r(x.yield_median), "lo": _r(x.yield_p10),
                                    "hi": _r(x.yield_p90)} for x in g.itertuples()]
        if f in nj_notes:
            d["note"] = nj_notes[f]
        out[f] = d
    return out


def build(crop: Crop, write: bool = True) -> dict:
    d = crop.processed_dir
    ov = pd.read_parquet(d / "overlay" / "county_overlay.parquet")
    hy = pd.read_parquet(d / "risk" / "county_hybrid_yield.parquet")
    nj = pd.read_parquet(d / "nj" / "nj_counties.parquet")
    nj_notes = dict(zip(nj["fips"], nj["note"]))
    fw = pd.read_parquet(d / "resilience" / "hybrid_resilience.parquet")
    scan = pd.read_parquet(d / "resilience" / "stability_scan.parquet")
    cands = pd.read_csv(d / "resilience" / "candidate_genes.csv")
    rep6 = json.loads((d / "resilience" / "resilience_report.json").read_text())
    rep7 = json.loads((d / "risk" / "risk_report.json").read_text())
    rep14 = json.loads((d / "trend" / "trend_report.json").read_text())
    cv = pd.read_csv(d / "models" / "cv_results.csv")
    sites, _ = verified_sites()

    gj = counties_geojson(ov, set(nj["fips"]))
    details = county_details(ov, hy, nj_notes)
    ok = fw.dropna(subset=["fw_slope"])
    hybrids = {"cols": ["hybrid", "tester", "n_envs", "adj_mean", "slope", "score", "rank", "quadrant"],
               "rows": [[r.hybrid, r.tester, int(r.n_envs), _r(r.adj_mean), _r(r.fw_slope, 3),
                         _r(r.resilience_score), int(r.resilience_rank), r.quadrant] for r in ok.itertuples()],
               "common_slope": _r(rep6["common_slope_mg_ha_per_stress_unit"], 3)}
    peaks = []
    for p in rep6["top_peaks"]:
        g = cands[cands["snp"] == p["snp"]].sort_values("distance_bp").head(15)
        peaks.append({"snp": p["snp"], "chr": p["chrom"], "pos": p["pos"], "p": p["p"],
                      "genes": [{"id": x.gene_model, "sym": None if pd.isna(x.locus_symbol) else x.locus_symbol,
                                 "prod": None if pd.isna(x.gene_products) else str(x.gene_products).strip('{}"'),
                                 "dist": int(x.distance_bp)} for x in g.itertuples()]})
    manhattan = {"cols": ["chr", "pos", "nlp", "beta"],
                 "rows": [[int(r.chrom), int(r.pos), _r(r.neg_log10_p, 3), _r(r.beta, 4)]
                          for r in scan.sort_values(["chrom", "pos"]).itertuples()],
                 "bonferroni_nlp": _r(-np.log10(rep6["bonferroni_p"]), 3), "lambda_gc": _r(rep6["lambda_gc"], 3),
                 "h2": _r(rep6["h2_fw_slope_snp"], 3), "peaks": peaks, "reference": "B73 RefGen_v5"}
    nj_out = {"counties": [{"fips": r.fips, "name": r.county_name, "acres": _r(r.acres, 0), "fi": _r(r.fi_rate, 3),
                            "y": _r(r.climate_yield_change_pct, 1), "net": _r(getattr(r, "projected_change_vs_today_pct", None), 1),
                            "risk": _r(r.crop_risk_score, 1),
                            "overlap": _r(r.overlap_score, 1), "la": _r(getattr(r, "la_lowinc_share", None), 3), "heat0": _r(r.baseline_heat_days_flower, 1),
                            "heat": _r(r.heat_days_flower, 1), "def0": _r(r.baseline_water_deficit_mm, 0),
                            "def": _r(r.water_deficit_mm, 0), "note": r.note} for r in nj.itertuples()],
              "sites": [{"name": s.name, "type": s.type, "addr": f"{s.street}, {s.city}", "lat": s.lat, "lon": s.lon}
                        for s in sites.itertuples()],
              "sites_partial": True}
    meta = {
        "built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "crop": crop.key, "scenarios": {"m": "moderate emissions (SSP2-4.5)", "h": "high emissions (SSP5-8.5)"},
        "periods": {"50": "2036–2065", "85": "2070–2099"},
        "climate_models": rep7["models_used"],
        "trend": {"us_slope_bu_per_year": _r(rep14["national_trend"]["slope_bu_per_year"], 2),
                  "edd_pct_per_degree_day": _r(100 * rep14["first_difference_model"]["coef"]["edd"], 3),
                  "headline": {k: _r(v, 1) for k, v in rep7["headline_production_weighted"].items()}},
        "cv": cv.round(3).to_dict("records"),
        "sources": ["Genomes to Fields 2014–2024 (G2F GxE competition release)", "LOCA2 CMIP6 (UCSD)",
                    "NOAA nClimGrid-Daily county weather 2000–2025", "USDA NASS Crop Progress (planting dates)",
                    "USDA NASS Quick Stats", "County Health Rankings 2025 (Map the Meal Gap 2022)",
                    "USDA ERS Food Access Research Atlas 2019", "Census TIGER 2023", "MaizeGDB B73 v5",
                    "Community FoodBank of NJ Find Food locator (partial NJ pantry list)"],
    }
    sizes = {}
    if write:
        APP_DATA.mkdir(parents=True, exist_ok=True)
        (APP_DATA / "county").mkdir(exist_ok=True)

        def dump(name, obj):
            p = APP_DATA / name
            p.write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False, default=_r))
            sizes[name] = p.stat().st_size

        dump("counties.geojson", gj)
        dump("states.geojson", states_geojson())
        dump("hybrids.json", hybrids)
        dump("manhattan.json", manhattan)
        dump("nj.json", nj_out)
        dump("meta.json", meta)
        for f, obj in details.items():
            (APP_DATA / "county" / f"{f}.json").write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False))
        sizes["county/*.json"] = sum(p.stat().st_size for p in (APP_DATA / "county").glob("*.json"))
        if APP_REPORTS.exists():
            shutil.rmtree(APP_REPORTS)
        shutil.copytree(d / "reports", APP_REPORTS, ignore=shutil.ignore_patterns("*.pdf", "*.json"))
        sizes["reports/*"] = sum(p.stat().st_size for p in APP_REPORTS.glob("*"))
    return {"report": {"files_bytes": sizes, "counties": len(gj["features"]), "hybrids": len(hybrids["rows"])}}
