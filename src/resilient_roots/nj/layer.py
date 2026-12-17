"""Phase 9: New Jersey local layer.

* County table: corn footprint, baseline and projected heat/drought, yield change,
  crop risk, food insecurity, overlap (all scenarios/periods), plus a short
  plain-language note per county.
* Map of NJ counties (food insecurity) with corn acreage and verified food-network
  points from ``data/manual/nj_food_network.csv``.
* Pantry access: share of residents (and of food-insecure residents) whose census
  tract population centre is more than ``FAR_MILES`` from the nearest verified site.
  Runs only on rows that pass ``nj_food_network.validate`` (D-903).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from resilient_roots.config import PROCESSED_DIR, RAW_DIR, Crop, settings
from resilient_roots.data import nj_food_network
from resilient_roots.data.http import download

TRACT_URL = "https://www2.census.gov/geo/docs/reference/cenpop2020/tract/CenPop2020_Mean_TR{st}.txt"
FAR_MILES = 2.0
EARTH_MILES = 3958.8


def haversine_miles(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dl = np.radians(lon2 - lon1)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * EARTH_MILES * np.arcsin(np.sqrt(a))


def tract_population(state_fips: str) -> pd.DataFrame:
    path = RAW_DIR / "census" / f"CenPop2020_Mean_TR{state_fips}.txt"
    if not path.exists():
        download(TRACT_URL.format(st=state_fips), path, source="census_cenpop2020")
    t = pd.read_csv(path, dtype={"STATEFP": str, "COUNTYFP": str, "TRACTCE": str}, encoding="utf-8-sig")
    t["fips"] = t["STATEFP"] + t["COUNTYFP"]
    return t.rename(columns={"POPULATION": "pop", "LATITUDE": "lat", "LONGITUDE": "lon"})


def verified_sites() -> tuple[pd.DataFrame, int]:
    df = nj_food_network.load()
    issues = nj_food_network.validate(df)
    bad = set(issues["row"].dropna().astype(int))
    ok = df[~df.index.isin(bad)].dropna(subset=["lat", "lon"])
    return ok, len(df)


def pantry_access(tracts: pd.DataFrame, sites: pd.DataFrame, fi: pd.Series) -> pd.DataFrame:
    """Per county: residents and food-insecure residents > FAR_MILES from any site."""
    if sites.empty:
        return pd.DataFrame(columns=["fips", "pop", "pop_far", "fi_far_est", "share_far"])
    d = haversine_miles(tracts["lat"].to_numpy()[:, None], tracts["lon"].to_numpy()[:, None],
                        sites["lat"].to_numpy()[None, :], sites["lon"].to_numpy()[None, :])
    t = tracts.assign(nearest_mi=d.min(axis=1))
    t["far"] = t["nearest_mi"] > FAR_MILES
    t["fi_rate"] = t["fips"].map(fi)
    g = t.groupby("fips").apply(lambda x: pd.Series({
        "pop": x["pop"].sum(), "pop_far": x.loc[x["far"], "pop"].sum(),
        "fi_far_est": (x.loc[x["far"], "pop"] * x.loc[x["far"], "fi_rate"]).sum(),
        "median_nearest_mi": float(np.average(x["nearest_mi"], weights=x["pop"])) if x["pop"].sum() else np.nan,
    }), include_groups=False).reset_index()
    g["share_far"] = g["pop_far"] / g["pop"]
    return g


def county_note(r: pd.Series) -> str:
    """A few short sentences on what the data shows for one county (no jargon)."""
    s = []
    if r["acres"] > 0:
        s.append(f"About {r['acres']:,.0f} acres of grain corn are harvested here"
                 f" ({r['corn_share_of_land']:.1%} of the land).")
    else:
        s.append("Almost no grain corn is grown here, so crop risk is low by definition.")
    if r["in_data_range"] and r["acres"] > 0 and pd.notna(r.get("projected_yield_bu")):
        net = r["projected_change_vs_today_pct"]
        s.append(f"By mid-century (moderate emissions), a normal year would yield about {r['projected_yield_bu']:.0f} "
                 f"bushels per acre, {'up' if net >= 0 else 'down'} {abs(net):.0f}% from about "
                 f"{r['trend_yield_today_bu']:.0f} today. Better seed and farming add about {r['tech_gain_pct']:.0f}%, "
                 f"extreme heat takes away about {abs(r['part_edd_pct']):.0f}%, a longer warm season gives back about "
                 f"{r['part_gdd_pct']:.0f}%, and rain, planting and pests together change it by under 1% "
                 f"(climate part: models range {-r['climate_yield_change_pct_high']:.0f}–"
                 f"{-r['climate_yield_change_pct_low']:.0f}% loss).")
    elif r["in_data_range"]:
        s.append(f"By mid-century (moderate emissions), hotter summers would cut corn yields by about "
                 f"{-r['climate_yield_change_pct']:.0f}% (climate models range {-r['climate_yield_change_pct_high']:.0f}"
                 f"–{-r['climate_yield_change_pct_low']:.0f}%).")
    s.append(f"About {r['fi_rate']:.0%} of residents were food insecure in {int(r['data_year'])}"
             f" ({'above' if r['fi_rate'] > r['nj_fi_median'] else 'at or below'} the NJ county median of "
             f"{r['nj_fi_median']:.0%}).")
    la = r.get("la_lowinc_share")
    if la is not None and pd.notna(la):
        s.append(f"About {la:.0%} of residents have low incomes and live more than a mile (10 miles in rural areas)"
                 " from a supermarket or large grocery store (USDA, 2019).")
    if not r["in_data_range"]:
        s.append("Its projected summer heat is beyond what US corn counties saw in 2000–2025, so no yield numbers are given.")
    return " ".join(s)


def build(crop: Crop, write: bool = True) -> dict:
    st = settings()["new_jersey"]["state_fips"]
    ov = pd.read_parquet(crop.processed_dir / "overlay" / "county_overlay.parquet")
    nj = ov[ov["state_fips"] == st].copy()
    base = pd.read_parquet(crop.processed_dir / "risk" / "county_risk.parquet")
    base = base[(base["state_fips"] == st) & (base["period"] == "baseline") & (base["scenario"] == "ssp245")]
    base = base.set_index("fips")[["heat_days_flower", "tmax_flower_c", "water_deficit_mm", "stress_index"]] \
        .add_prefix("baseline_")
    nj = nj.merge(base, left_on="fips", right_index=True, how="left")
    nj["nj_fi_median"] = nj.groupby(["scenario", "period"])["fi_rate"].transform("median")
    nj["nj_risk_rank"] = nj.groupby(["scenario", "period"])["crop_risk_score"].rank(ascending=False, method="min")
    head = nj[(nj["scenario"] == "ssp245") & (nj["period"] == "mid_century")].copy()
    head["note"] = head.apply(county_note, axis=1)
    sites, n_rows = verified_sites()
    tracts = tract_population(st)
    # D-905: "far from a pantry" only where the pantry list is complete for the county;
    # otherwise missing pantries would show up as residents with no pantry nearby.
    complete = set(settings()["new_jersey"].get("pantry_list_complete_counties") or [])
    access = pantry_access(tracts, sites, head.set_index("fips")["fi_rate"])
    access = access[access["fips"].isin(complete)] if len(access) else access
    if len(access):
        head = head.merge(access, on="fips", how="left")
    report = {
        "nj_counties": int(head["fips"].nunique()),
        "corn_acres_total": float(head["acres"].sum()),
        "counties_with_corn": int((head["acres"] > 0).sum()),
        "median_yield_change_pct_ssp245_mid": float(head["climate_yield_change_pct"].median()),
        "top_overlap": head.nlargest(3, "overlap_score")[["county_name", "overlap_score"]].to_dict("records"),
        "food_network_rows": n_rows, "food_network_verified_with_coords": len(sites),
        "pantry_access_computed": bool(len(access)), "pantry_list_complete_counties": sorted(complete),
        "food_network_counties": sorted(sites["county_fips"].astype(str).unique().tolist()),
        "tracts": len(tracts), "far_threshold_miles": FAR_MILES,
    }
    if write:
        out = crop.processed_dir / "nj"
        out.mkdir(parents=True, exist_ok=True)
        nj.to_parquet(out / "nj_counties_all_scenarios.parquet", index=False)
        head.to_parquet(out / "nj_counties.parquet", index=False)
        head[["fips", "county_name", "note"]].to_csv(out / "nj_county_notes.csv", index=False)
        sites.to_csv(out / "nj_food_sites_verified.csv", index=False)
        (out / "nj_report.json").write_text(json.dumps(report, indent=2, default=float))
        plot_nj(head, sites, out / "nj_map.png")
    return {"report": report, "counties": head}


def plot_nj(head: pd.DataFrame, sites: pd.DataFrame, path) -> None:
    import geopandas as gpd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    g = gpd.read_file(PROCESSED_DIR / "counties.gpkg")
    g = g[g["state_fips"] == "34"].merge(head[["fips", "fi_rate", "acres", "projected_change_vs_today_pct"]], on="fips")
    g = g.to_crs(3424)  # NJ State Plane
    fig, axes = plt.subplots(1, 2, figsize=(10, 7), dpi=150)
    g.plot(ax=axes[0], column="fi_rate", cmap="Blues", legend=True, edgecolor="#555", lw=0.4,
           legend_kwds={"shrink": 0.5, "label": "food insecurity rate", "format": "{x:.0%}"})
    c = g.representative_point()
    axes[0].scatter(c.x, c.y, s=np.sqrt(g["acres"].clip(lower=0)) * 1.5, color="#d4a017", alpha=0.8,
                    edgecolor="#6b5300", lw=0.4, label="grain corn acres (dot size)")
    if len(sites):
        sp = gpd.GeoSeries(gpd.points_from_xy(sites["lon"], sites["lat"]), crs=4326).to_crs(3424)
        axes[0].scatter(sp.x, sp.y, marker="^", s=14, color="#c0392b", label="food bank / pantry (verified)")
    axes[0].legend(loc="lower right", fontsize=6, frameon=False)
    axes[0].set_title("Food insecurity, corn and food sites", fontsize=9)
    from matplotlib.colors import TwoSlopeNorm
    g.plot(ax=axes[1], color="#ecebe6", edgecolor="#555", lw=0.4)
    has = g["projected_change_vs_today_pct"].notna()
    g[has].plot(ax=axes[1], column="projected_change_vs_today_pct", cmap="RdYlGn", norm=TwoSlopeNorm(0, -30, 30),
                legend=True, edgecolor="#555", lw=0.4,
                legend_kwds={"shrink": 0.5, "label": "corn yield vs today, all factors (%)"})
    axes[1].set_title("Corn yield around 2050 vs today (moderate emissions):\nbetter farming, heat, warmth, rain, "
                      "planting and pests combined", fontsize=9)
    for ax in axes:
        ax.set_axis_off()
    for _, r in g.iterrows():
        p = r.geometry.representative_point()
        axes[1].annotate(r["county_name"], (p.x, p.y), fontsize=5, ha="center")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
