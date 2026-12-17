"""Phase 8: overlay crop risk with food insecurity.

Overlap score = geometric mean of the crop-risk percentile and the food-insecurity
percentile (0-100): high only when both are high (D-802). Each top county is
checked for known data artifacts (D-803). USDA food-access measures are joined
as context; they do not change the overlap score (D-806).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from resilient_roots.config import PROCESSED_DIR, Crop
from resilient_roots.risk.county import HEADLINE

TOP_N = 25


def food_insecurity_latest() -> pd.DataFrame:
    fi = pd.read_parquet(PROCESSED_DIR / "food_insecurity.parquet")
    latest = fi["release_year"].max()
    fi = fi[fi["release_year"] == latest].dropna(subset=["fi_rate"]).copy()
    fi["population_est"] = (fi["fi_count"] / fi["fi_rate"]).round()
    return fi[["fips", "release_year", "data_year", "fi_rate", "fi_count", "population_est"]]


FOOD_ACCESS_COLS = ["la_lowinc_share", "la_lowinc_pop", "lila_share", "lila_pop", "n_lila_tracts"]


def food_access() -> pd.DataFrame:
    path = PROCESSED_DIR / "food_access.parquet"
    if not path.exists():  # optional layer: run `rr-fetch --source food-access`
        return pd.DataFrame(columns=["fips"] + FOOD_ACCESS_COLS)
    return pd.read_parquet(path)[["fips"] + FOOD_ACCESS_COLS]


def tertile(x: pd.Series) -> pd.Series:
    return pd.qcut(x.rank(method="first"), 3, labels=[1, 2, 3]).astype("Int64")


def build(crop: Crop, write: bool = True) -> dict:
    d = crop.processed_dir
    risk = pd.read_parquet(d / "risk" / "county_risk.parquet")
    risk = risk[risk["period"] != "baseline"]
    fi = food_insecurity_latest()
    m = risk.merge(fi, on="fips", how="left").merge(food_access(), on="fips", how="left")
    m["fi_pct"] = np.nan
    m["overlap_score"] = np.nan
    m["bivariate_class"] = None
    for (sc, pe), g in m.groupby(["scenario", "period"]):
        has_fi = g["fi_rate"].notna()
        m.loc[g.index[has_fi], "fi_pct"] = g.loc[has_fi, "fi_rate"].rank(pct=True) * 100
        both = has_fi & g["crop_risk_score"].notna()
        idx = g.index[both]
        m.loc[idx, "overlap_score"] = np.sqrt(m.loc[idx, "crop_risk_score"].clip(lower=0) * m.loc[idx, "fi_pct"]).round(1)
        # 3x3 class for a bivariate map: "risk tertile-fi tertile" among counties with corn.
        corn = idx[m.loc[idx, "acres"] > 0]
        if len(corn) >= 9:
            m.loc[corn, "bivariate_class"] = (tertile(m.loc[corn, "crop_risk_score"]).astype(str) + "-"
                                              + tertile(m.loc[corn, "fi_rate"]).astype(str))
    # D-803 sanity checks
    m["check_small_population"] = m["population_est"] < 5000
    m["check_census_acres_only"] = m["acres_source"].fillna("").str.startswith("census")
    m["check_small_loss"] = m["climate_yield_change_pct"] > -2
    # Climate models disagree by more than twice the size of the median change.
    m["check_wide_model_spread"] = ((m["climate_yield_change_pct_high"] - m["climate_yield_change_pct_low"])
                                    > 2 * m["climate_yield_change_pct"].abs())
    m["check_little_corn"] = m["corn_share_of_land"] < 0.02
    flags = ["check_small_population", "check_census_acres_only", "check_small_loss",
             "check_wide_model_spread", "check_little_corn"]
    m["n_flags"] = m[flags].sum(axis=1)
    hl = m[(m["scenario"] == HEADLINE[0]) & (m["period"] == HEADLINE[1])]
    top = hl.sort_values("overlap_score", ascending=False).head(TOP_N)
    cols = ["fips", "county_name", "state_abbr", "overlap_score", "crop_risk_score", "fi_rate", "fi_pct",
            "climate_yield_change_pct", "acres", "population_est", "la_lowinc_share", "n_flags"] + flags
    unmatched = sorted(set(risk["fips"]) - set(fi["fips"]))
    report = {
        "fi_release": int(fi["release_year"].iloc[0]), "fi_data_year": int(fi["data_year"].iloc[0]),
        "counties_with_fi": int(hl["fi_rate"].notna().sum()),
        "counties_with_overlap": int(hl["overlap_score"].notna().sum()),
        "risk_counties_without_fi": len(unmatched), "examples_without_fi": unmatched[:10],
        "corr_risk_fi_headline": float(hl[["crop_risk_score", "fi_rate"]].corr().iloc[0, 1]),
        "counties_with_food_access": int(hl["la_lowinc_share"].notna().sum()),
        "corr_fi_low_access": float(hl[["fi_rate", "la_lowinc_share"]].corr().iloc[0, 1]),
        "top_median_low_access": float(top["la_lowinc_share"].median()),
        "all_median_low_access": float(hl["la_lowinc_share"].median()),
        "top_flag_counts": top[flags].sum().astype(int).to_dict(),
        "top_states": top["state_abbr"].value_counts().to_dict(),
    }
    if write:
        out = d / "overlay"
        out.mkdir(parents=True, exist_ok=True)
        m.to_parquet(out / "county_overlay.parquet", index=False)
        top[cols].to_csv(out / "top_overlap_counties.csv", index=False, quoting=1)
        (out / "overlay_report.json").write_text(json.dumps(report, indent=2, default=float))
        plot_bivariate(hl, out / "overlap_map.png")
    return {"report": report, "top": top[cols]}


BIVARIATE = {  # Stevens-style 3x3 palette: rows = risk tertile, cols = food-insecurity tertile
    "1-1": "#e8e8e8", "1-2": "#b5c0da", "1-3": "#6c83b5",
    "2-1": "#b8d6be", "2-2": "#90b2b3", "2-3": "#567994",
    "3-1": "#73ae80", "3-2": "#5a9178", "3-3": "#2a5a5b",
}


def plot_bivariate(hl: pd.DataFrame, path) -> None:
    import geopandas as gpd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    g = gpd.read_file(PROCESSED_DIR / "counties.gpkg")
    g = g[~g["state_fips"].isin(["02", "15", "60", "66", "69", "72", "78"])]
    g = g.merge(hl[["fips", "bivariate_class"]], on="fips", how="left").to_crs(5070)
    g["color"] = g["bivariate_class"].map(BIVARIATE).fillna("#ffffff")
    fig, ax = plt.subplots(figsize=(10, 6), dpi=150)
    g.plot(ax=ax, color=g["color"], edgecolor="#bbbbbb", lw=0.05)
    ax.set_axis_off()
    ax.set_title("Where corn crop risk (SSP2-4.5 mid-century) meets food insecurity\n"
                 "corn-growing counties, tertiles; white = no corn or not projected")
    lax = fig.add_axes([0.08, 0.12, 0.12, 0.2])
    for k, c in BIVARIATE.items():
        r, f = (int(v) for v in k.split("-"))
        lax.add_patch(plt.Rectangle((f - 1, r - 1), 1, 1, color=c))
    lax.set_xlim(0, 3); lax.set_ylim(0, 3)
    lax.set_xticks([]); lax.set_yticks([])
    lax.set_xlabel("food insecurity →", fontsize=7)
    lax.set_ylabel("crop risk →", fontsize=7)
    fig.savefig(path)
    plt.close(fig)
