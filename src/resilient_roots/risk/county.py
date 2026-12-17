"""Phase 7: county crop-risk projections.

For every county, climate model, scenario and year, the LOCA2 monthly means are
turned into the same portable stress features and stress index as the trials
(Phase 4, identical code and scaling). Then:

1. Period summaries (baseline 1991-2020, mid-century 2036-2065, late century
   2070-2099) per county x scenario, across models.
2. Range check: a county-period is projected only if its features fall inside
   the range the trials covered (D-703).
3. Yield for the most and least resilient hybrids from their Finlay-Wilkinson
   lines (Phase 6), as the median and 10th-90th percentile over model-years.
4. Crop-risk score: projected yield change of the average hybrid times how
   much corn the county grows (NASS) (D-705).
5. Since Phase 14 the headline yield change comes from the farm-yield model
   (``risk/trend.py``: technology trend + first-difference weather model on NASS
   yields), and each county gets a projected yield = trend line x (1 + climate
   effect). The trial-based numbers above are kept as ``trial_*`` columns
   (D-1406, D-1408).
See docs/methods.md D-701..D-707, D-1401..D-1409.
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from resilient_roots.config import PROCESSED_DIR, Crop, settings
from resilient_roots.envs.stress import INDEX_FEATURES, portable_features_array, score

CLIMATE_DIR = PROCESSED_DIR / "climate" / "loca2_county_monthly"
FEATURES = INDEX_FEATURES + ["gdd_season", "precip_flower_mm"]
N_HYBRIDS_EACH = 5
MIN_ENVS_FOR_RANKING = 12
HEADLINE = ("ssp245", "mid_century")


def county_table() -> pd.DataFrame:
    g = gpd.read_file(PROCESSED_DIR / "counties.gpkg")
    cen = g.to_crs(5070).centroid.to_crs(4326)
    return pd.DataFrame({"fips": g["fips"], "county_name": g["county_name"], "state_abbr": g["state_abbr"],
                         "state_fips": g["state_fips"], "land_area_m2": g["land_area_m2"],
                         "lat": cen.y.values, "lon": cen.x.values})


def periods() -> dict[str, tuple[int, int]]:
    return {k: tuple(v) for k, v in settings()["climate"]["periods"].items()}


def period_of(year: np.ndarray) -> np.ndarray:
    out = np.full(year.shape, None, dtype=object)
    for name, (a, b) in periods().items():
        out[(year >= a) & (year <= b)] = name
    return out


def model_files() -> list:
    return sorted(CLIMATE_DIR.glob("model=*.parquet"))


def annual_stress(path, counties: pd.DataFrame, crop: Crop, scaling: dict) -> pd.DataFrame:
    """One row per county x scenario x year in a study period, with features and index."""
    t = pq.read_table(path, columns=["fips", "model", "scenario", "year", "month",
                                     "tasmax_c", "tasmin_c", "pr_mm_day"]).to_pandas()
    if t["pr_mm_day"].isna().all():
        return pd.DataFrame()  # D-702: no precipitation -> no drought term
    t = t[t["year"].between(1991, 2099)]
    per = period_of(t["year"].to_numpy())
    t = t[per != None]  # noqa: E711
    # Baseline: historical to 2014 plus each scenario's 2015-2020 (D-701).
    hist = t[t["scenario"] == "historical"]
    frames = []
    for scen in [s for s in t["scenario"].unique() if s != "historical"]:
        frames.append(pd.concat([hist.assign(scenario=scen), t[t["scenario"] == scen]]))
    t = pd.concat(frames, ignore_index=True)
    model = t["model"].iloc[0]
    wide = t.pivot_table(index=["fips", "scenario", "year"], columns="month",
                         values=["tasmax_c", "tasmin_c", "pr_mm_day"], aggfunc="first")
    idx = wide.index.to_frame(index=False)
    c = counties.set_index("fips").loc[idx["fips"]]
    fit = scaling["flowering_by_latitude"]
    flower = np.clip(fit["intercept"] + fit["slope_per_deg_lat"] * c["lat"].to_numpy(),
                     scaling["flower_doy_range"][0], scaling["flower_doy_range"][1])
    feats = portable_features_array(wide["tasmax_c"].to_numpy(), wide["tasmin_c"].to_numpy(),
                                    wide["pr_mm_day"].to_numpy(), c["lat"].to_numpy(), flower,
                                    crop.agronomy, scaling["tmax_daily_sd_c"])
    out = idx.assign(model=model, period=period_of(idx["year"].to_numpy()), flower_doy=flower, **feats)
    out["stress_index"] = score(out, scaling).to_numpy()
    return out


def trial_ranges(crop: Crop) -> pd.DataFrame:
    st = pd.read_parquet(crop.processed_dir / "env_stress.parquet").dropna(subset=["stress_index"])
    return st[FEATURES + ["stress_index"]].agg(["min", "max"])


def corn_footprint(crop: Crop) -> pd.DataFrame:
    """Recent harvested acres and yield per county (D-706)."""
    n = pd.read_parquet(crop.processed_dir / "nass_county.parquet")
    s = n[(n["program"] == "SURVEY") & (n["year"] >= 2018)]
    s = s.groupby("fips").agg(acres=("area_harvested", "mean"), yield_bu=("yield", "mean"),
                              n_years=("year", "nunique")).assign(acres_source="survey 2018-2025")
    c = n[(n["program"] == "CENSUS") & n["year"].isin([2017, 2022])]
    c = c.sort_values("year").groupby("fips").agg(acres=("area_harvested", "last"), yield_bu=("yield", "last"),
                                                   n_years=("year", "nunique"))
    c = c.assign(acres_source="census of agriculture 2017/2022")
    c = c.loc[~c.index.isin(s.index)]
    return pd.concat([s, c]).reset_index()


def hybrid_panel(crop: Crop) -> pd.DataFrame:
    fw = pd.read_parquet(crop.processed_dir / "resilience" / "hybrid_resilience.parquet")
    ok = fw.dropna(subset=["fw_slope"])
    ok = ok[ok["n_envs"] >= MIN_ENVS_FOR_RANKING].sort_values("resilience_score", ascending=False)
    top = ok.head(N_HYBRIDS_EACH).assign(group="most resilient")
    bot = ok.tail(N_HYBRIDS_EACH).assign(group="least resilient")
    avg = pd.DataFrame([{"hybrid": "average hybrid", "group": "average", "adj_mean": np.nan, "fw_slope": 0.0}])
    return pd.concat([top, bot, avg], ignore_index=True)[["hybrid", "group", "adj_mean", "fw_slope",
                                                         "resilience_score", "n_envs"]]


def project(crop: Crop, write: bool = True) -> dict:
    d = crop.processed_dir
    scaling = json.loads((d / "stress_scaling.json").read_text())
    st = pd.read_parquet(d / "env_stress.parquet").dropna(subset=["stress_index"])
    scaling["flower_doy_range"] = [float(st["flower_doy"].min()), float(st["flower_doy"].max())]
    rep6 = json.loads((d / "resilience" / "resilience_report.json").read_text())
    common = rep6["common_slope_mg_ha_per_stress_unit"]
    he = pd.read_parquet(d / "hybrid_env.parquet")
    env_mu = he.groupby("env")["yield_mg_ha"].mean()
    grand = float(env_mu.mean())
    s_bar = float(st.set_index("env")["stress_index"].reindex(env_mu.index).mean())
    counties = county_table()

    annual = []
    used, skipped = [], []
    for f in model_files():
        a = annual_stress(f, counties, crop, scaling)
        (used if len(a) else skipped).append(f.stem.split("=")[1])
        if len(a):
            annual.append(a)
        print(f"  {f.stem}: {len(a):,} county-years")
    annual = pd.concat(annual, ignore_index=True)

    # ---- period summaries
    keys = ["fips", "scenario", "period"]
    per_model = annual.groupby(keys + ["model"])[FEATURES + ["stress_index"]].mean().reset_index()
    summ = per_model.groupby(keys)[FEATURES + ["stress_index"]].median()
    q = annual.groupby(keys)["stress_index"].quantile([0.1, 0.9]).unstack()
    summ["stress_p10"], summ["stress_p90"] = q[0.1], q[0.9]
    summ["stress_model_min"] = per_model.groupby(keys)["stress_index"].min()
    summ["stress_model_max"] = per_model.groupby(keys)["stress_index"].max()
    summ = summ.reset_index()
    rng = trial_ranges(crop)
    # D-703: only the inputs the projection uses are range-checked.
    checked = INDEX_FEATURES + ["stress_index"]
    inside = np.ones(len(summ), bool)
    for f in checked:
        inside &= summ[f].between(rng.loc["min", f], rng.loc["max", f]).to_numpy()
    summ["in_trial_range"] = inside
    summ["out_of_range_features"] = [
        ",".join(f for f in checked
                 if not (rng.loc["min", f] <= r[f] <= rng.loc["max", f]))
        for _, r in summ.iterrows()]
    base = summ[summ["period"] == "baseline"].set_index(["fips", "scenario"])["stress_index"]
    summ["delta_stress"] = summ["stress_index"] - base.reindex(
        pd.MultiIndex.from_frame(summ[["fips", "scenario"]])).to_numpy()
    summ["trial_yield_change_pct"] = 100 * common * summ["delta_stress"] / grand
    # delta per model, for an interval on the change
    pm_base = per_model[per_model["period"] == "baseline"].set_index(["fips", "scenario", "model"])["stress_index"]
    per_model["delta"] = per_model["stress_index"] - pm_base.reindex(
        pd.MultiIndex.from_frame(per_model[["fips", "scenario", "model"]])).to_numpy()
    dq = per_model.groupby(keys)["delta"].agg(["min", "max"])
    summ = summ.merge(dq.rename(columns={"min": "delta_model_min", "max": "delta_model_max"}).reset_index(), on=keys)
    summ["trial_yield_change_pct_low"] = 100 * common * summ["delta_model_max"] / grand
    summ["trial_yield_change_pct_high"] = 100 * common * summ["delta_model_min"] / grand
    summ = add_farm_model(crop, summ)

    # ---- hybrid yields (only inside the trial range)
    panel = hybrid_panel(crop)
    ok_keys = summ.loc[summ["in_trial_range"], keys]
    ann_ok = annual.merge(ok_keys, on=keys)
    rows = []
    for _, h in panel.iterrows():
        a_h = 0.0 if pd.isna(h["adj_mean"]) else h["adj_mean"] - grand
        y = grand + a_h + (common + h["fw_slope"]) * (ann_ok["stress_index"] - s_bar)
        g = pd.DataFrame({**{k: ann_ok[k] for k in keys}, "y": y}).groupby(keys)["y"]
        r = g.quantile([0.1, 0.5, 0.9]).unstack()
        r.columns = ["yield_p10", "yield_median", "yield_p90"]
        rows.append(r.reset_index().assign(hybrid=h["hybrid"], group=h["group"]))
    hy = pd.concat(rows, ignore_index=True)

    # ---- risk score (D-705)
    corn = corn_footprint(crop)
    risk = summ.merge(counties, on="fips", how="left").merge(corn, on="fips", how="left")
    risk["acres"] = risk["acres"].fillna(0)
    risk["corn_share_of_land"] = risk["acres"] * 4046.86 / risk["land_area_m2"]
    risk = add_trend(crop, risk)
    # D-1408: bushels lost to climate, measured against the yield the technology
    # trend would give in that period (not today's yield).
    loss = (-risk["climate_yield_change_pct"]).clip(lower=0)
    risk["bushels_at_risk"] = risk["acres"] * risk["tech_trend_yield_bu"].fillna(0) * loss / 100
    risk.loc[~risk["in_data_range"], "bushels_at_risk"] = np.nan
    risk["crop_risk_score"] = np.nan
    for (sc, pe), g in risk[risk["period"] != "baseline"].groupby(["scenario", "period"]):
        v = g["bushels_at_risk"]
        has = v.notna() & (g["acres"] > 0)
        risk.loc[g.index[has], "crop_risk_score"] = (v[has].rank(pct=True) * 100).round(1)
        risk.loc[g.index[g["acres"].eq(0) & g["in_data_range"]], "crop_risk_score"] = 0.0
    hl = risk[(risk["scenario"] == HEADLINE[0]) & (risk["period"] == HEADLINE[1])]
    report = {
        "models_used": used, "models_skipped_no_precip": skipped,
        "counties": int(risk["fips"].nunique()),
        "common_slope": common, "grand_mean_mg_ha": grand,
        "in_range_share": risk.groupby(["scenario", "period"])["in_trial_range"].mean().round(3)
                              .rename(lambda x: "/".join(x) if isinstance(x, tuple) else x).to_dict(),
        "headline": "/".join(HEADLINE),
        "headline_median_delta_stress": float(hl["delta_stress"].median()),
        "headline_median_trial_yield_change_pct": float(hl["trial_yield_change_pct"].median()),
        "headline_median_climate_yield_change_pct": float(hl["climate_yield_change_pct"].median()),
        "headline_production_weighted": production_weighted(hl),
        "in_data_range_share": {"/".join(k): v for k, v in
                                risk.groupby(["scenario", "period"])["in_data_range"].mean().round(3).items()},
        "headline_counties_with_corn": int((hl["acres"] > 0).sum()),
        "headline_counties_scored": int(hl["crop_risk_score"].notna().sum()),
        "factor_breakdown": factor_table(risk).round(2).to_dict("records"),
        "hybrids_projected": panel[["hybrid", "group", "resilience_score", "n_envs"]].to_dict("records"),
    }
    report["in_range_share"] = {"/".join(k): v for k, v in
                                risk.groupby(["scenario", "period"])["in_trial_range"].mean().round(3).items()}
    if write:
        out = d / "risk"
        out.mkdir(parents=True, exist_ok=True)
        annual.to_parquet(out / "county_annual_stress.parquet", index=False)
        risk.to_parquet(out / "county_risk.parquet", index=False)
        hy.to_parquet(out / "county_hybrid_yield.parquet", index=False)
        (out / "risk_report.json").write_text(json.dumps(report, indent=2, default=float))
        plot_risk(risk, out / "crop_risk_map.png")
        plot_factor_breakdown(factor_table(risk), out / "factor_breakdown.png")
        plot_net_map(risk, out / "net_change_map.png")
    return {"report": report, "risk": risk, "hybrid_yield": hy}


TREND_COLS = ["climate_yield_change_pct", "climate_yield_change_pct_low", "climate_yield_change_pct_high",
              "effect_heat_pct", "effect_rain_pct", "effect_pests_proxy_pct", "effect_planting_pct",
              "d_edd", "d_gdd", "d_prcp", "d_winter_tmin", "d_plant50_doy", "d_hot_days35",
              "part_edd_pct", "part_gdd_pct", "part_rain_pct", "part_pests_proxy_pct", "part_planting_pct"]


def add_farm_model(crop: Crop, summ: pd.DataFrame) -> pd.DataFrame:
    """Join the farm-yield climate effect (Phase 14) to each county x scenario x period."""
    f = crop.processed_dir / "trend" / "county_climate_effect.parquet"
    if not f.exists():
        raise FileNotFoundError(f"{f} missing; run rr-run --crop {crop.key} --step trend first")
    eff = pd.read_parquet(f)
    eff = eff.rename(columns={"climate_effect_pct": "climate_yield_change_pct",
                              "climate_effect_pct_low": "climate_yield_change_pct_low",
                              "climate_effect_pct_high": "climate_yield_change_pct_high"})
    out = summ.merge(eff[["fips", "scenario", "period", "edd_outside_obs"] + TREND_COLS],
                     on=["fips", "scenario", "period"], how="left")
    base = out["period"] == "baseline"
    out.loc[base, TREND_COLS] = 0.0
    out.loc[base, "edd_outside_obs"] = False
    # D-1407: projected only where the county has observed weather and the heat stays
    # inside what US corn counties actually experienced in 2000-2025.
    out["in_data_range"] = out["climate_yield_change_pct"].notna() & ~out["edd_outside_obs"].fillna(True).astype(bool)
    return out.drop(columns="edd_outside_obs")


def add_trend(crop: Crop, risk: pd.DataFrame) -> pd.DataFrame:
    """Technology trend line per county and the projected yield = trend x (1 + climate effect) (D-1403, D-1406).

    Counties without their own line (too few survey years) use their state's
    slope through their recent yield (D-706 footprint); states without any line
    use the national slope.
    """
    lines = pd.read_parquet(crop.processed_dir / "trend" / "county_trend.parquet")
    rep = json.loads((crop.processed_dir / "trend" / "trend_report.json").read_text())
    nat = rep["national_trend"]["slope_bu_per_year"]
    state_slope = lines.groupby("state_fips")["state_slope"].first()
    own = lines.set_index("fips")
    r = risk.copy()
    r["trend_yield_today_bu"] = r["fips"].map(own["trend_2025"])
    r["trend_slope_bu_per_year"] = r["fips"].map(own["trend_slope"])
    r["trend_slope_se"] = r["fips"].map(own["trend_slope_se"])
    r["trend_source"] = np.where(r["trend_yield_today_bu"].notna(), "county line", None)
    fill = r["trend_yield_today_bu"].isna() & r["yield_bu"].notna() & (r["acres"] > 0)
    r.loc[fill, "trend_yield_today_bu"] = r.loc[fill, "yield_bu"]
    st = r.loc[fill, "state_fips"].map(state_slope)
    r.loc[fill, "trend_slope_bu_per_year"] = st.fillna(nat)
    r.loc[fill, "trend_source"] = np.where(st.notna(), "state slope through recent yield",
                                           "national slope through recent yield")
    # D-1412: a falling line (Montana, Colorado; shrinking irrigated acreage, not technology going
    # backwards) is not projected forward: technology gains are floored at zero.
    r["trend_slope_fitted"] = r["trend_slope_bu_per_year"]
    r["trend_slope_bu_per_year"] = r["trend_slope_bu_per_year"].clip(lower=0)
    mid = {k: (a + b) / 2 for k, (a, b) in periods().items()}
    from resilient_roots.risk.trend import REF_YEAR
    years_ahead = r["period"].map(mid).where(r["period"] != "baseline", REF_YEAR) - REF_YEAR
    r["tech_trend_yield_bu"] = r["trend_yield_today_bu"] + r["trend_slope_bu_per_year"] * years_ahead
    r["tech_gain_pct"] = 100 * (r["tech_trend_yield_bu"] / r["trend_yield_today_bu"] - 1)
    for sfx in ("", "_low", "_high"):
        r[f"projected_yield{sfx}_bu"] = r["tech_trend_yield_bu"] * (1 + r[f"climate_yield_change_pct{sfx}"] / 100)
    r["projected_change_vs_today_pct"] = 100 * (r["projected_yield_bu"] / r["trend_yield_today_bu"] - 1)
    r.loc[~r["in_data_range"], ["projected_yield_bu", "projected_yield_low_bu", "projected_yield_high_bu",
                                "projected_change_vs_today_pct"]] = np.nan
    return r


def production_weighted(hl: pd.DataFrame) -> dict:
    """Corn-production-weighted averages for the headline scenario (counties with corn, in range)."""
    g = hl[(hl["acres"] > 0) & hl["in_data_range"] & hl["trend_yield_today_bu"].notna()]
    w = g["acres"] * g["trend_yield_today_bu"]
    gt = hl[(hl["acres"] > 0) & hl["in_trial_range"]]
    wt = gt["acres"] * gt["yield_bu"].fillna(0)
    return {"climate_yield_change_pct": float(np.average(g["climate_yield_change_pct"], weights=w)),
            "tech_gain_pct": float(np.average(g["tech_gain_pct"], weights=w)),
            "projected_change_vs_today_pct": float(np.average(g["projected_change_vs_today_pct"], weights=w)),
            "trial_yield_change_pct": float(np.average(gt["trial_yield_change_pct"], weights=wt))}


def plot_risk(risk: pd.DataFrame, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    g = gpd.read_file(PROCESSED_DIR / "counties.gpkg")
    hl = risk[(risk["scenario"] == HEADLINE[0]) & (risk["period"] == HEADLINE[1])]
    g = g[~g["state_fips"].isin(["02", "15", "60", "66", "69", "72", "78"])]  # CONUS only (LOCA2 domain)
    g = g.merge(hl[["fips", "crop_risk_score", "in_data_range"]], on="fips", how="left").to_crs(5070)
    fig, ax = plt.subplots(figsize=(10, 6), dpi=150)
    g[g["in_data_range"] == False].plot(ax=ax, color="#d9d9d9", hatch="///", edgecolor="none")  # noqa: E712
    g[g["crop_risk_score"].notna()].plot(ax=ax, column="crop_risk_score", cmap="OrRd", legend=True,
                                         legend_kwds={"shrink": 0.6, "label": "crop-risk score (0-100)"})
    g.boundary.plot(ax=ax, lw=0.05, color="#999")
    ax.set_title("Corn crop risk by county, SSP2-4.5 mid-century (2036-2065)\n"
                 "grey hatched = heat beyond what US corn counties saw in 2000-2025 (not projected)")
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ---------------------------------------------------------------- every factor, side by side (D-1411)
FACTOR_ROWS = [("tech_gain_pct", "Better seed and farming"), ("part_edd_pct", "Extreme heat (days above 29 °C)"),
               ("part_gdd_pct", "Longer, warmer season"), ("part_rain_pct", "Rain changes"),
               ("part_planting_pct", "Earlier planting"), ("part_pests_proxy_pct", "Pests (warmer winters)"),
               ("soils", "Soils (no clear effect)")]
SCEN_LABEL = {("ssp245", "mid_century"): "Around 2050, moderate emissions",
              ("ssp245", "late_century"): "Around 2085, moderate emissions",
              ("ssp585", "mid_century"): "Around 2050, high emissions",
              ("ssp585", "late_century"): "Around 2085, high emissions"}


def factor_table(risk: pd.DataFrame) -> pd.DataFrame:
    """Corn-production-weighted effect of each factor and the net change vs today, per scenario and period."""
    rows = []
    for (sc, pe), g in risk[risk["period"] != "baseline"].groupby(["scenario", "period"]):
        g = g[(g["acres"] > 0) & g["in_data_range"] & g["trend_yield_today_bu"].notna()]
        w = g["acres"] * g["trend_yield_today_bu"]
        row = {"scenario": sc, "period": pe}
        for col, _ in FACTOR_ROWS:
            row[col] = 0.0 if col == "soils" else float(np.average(g[col], weights=w))
        row["climate_yield_change_pct"] = float(np.average(g["climate_yield_change_pct"], weights=w))
        row["projected_change_vs_today_pct"] = float(np.average(g["projected_change_vs_today_pct"], weights=w))
        rows.append(row)
    return pd.DataFrame(rows)


GAIN, LOSS, NET, INK, MUTED = "#3c7a4a", "#b4491f", "#1d2a2a", "#1d2a2a", "#6b7774"


def factor_bars(ax, values: list[float], labels: list[str], net: float, lim: float, title: str) -> None:
    """One horizontal bar per factor on a shared scale, then the net; every bar labelled with its value."""
    n = len(values)
    ys = np.arange(n, 0, -1, dtype=float)  # factors top to bottom, net below a rule
    for y, v in zip(ys, values):
        ax.barh(y, v, height=0.62, color=GAIN if v > 0 else LOSS, alpha=0.9)
        txt = "0%" if abs(v) < 0.05 else f"{v:+.1f}%"
        ax.text(v + (lim * 0.02 if v >= 0 else -lim * 0.02), y, txt, va="center",
                ha="left" if v >= 0 else "right", fontsize=7.5, color=INK)
    ny = -0.35
    ax.barh(ny, net, height=0.75, color=NET)
    ax.text(net + (lim * 0.02 if net >= 0 else -lim * 0.02), ny, f"{net:+.1f}%", va="center",
            ha="left" if net >= 0 else "right", fontsize=8, fontweight="bold", color=INK)
    ax.axhline(0.4, color="#c9cfcc", lw=0.8)
    ax.axvline(0, color="#8a9491", lw=0.8)
    ax.set_yticks(list(ys) + [ny])
    ax.set_yticklabels(labels + ["Net change vs today"], fontsize=7.5)
    ax.get_yticklabels()[-1].set_fontweight("bold")
    ax.set_xlim(-lim, lim)
    ax.set_title(title, fontsize=8.5, loc="left")
    ax.tick_params(axis="x", labelsize=7)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:+.0f}%" if x else "0")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)


def plot_factor_breakdown(tbl: pd.DataFrame, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.4), dpi=150, sharex=True)
    vals = tbl[[c for c, _ in FACTOR_ROWS]].abs().to_numpy()
    lim = float(np.ceil(max(vals.max(), tbl["projected_change_vs_today_pct"].abs().max()) / 10) * 10 + 10)
    for ax, key in zip(axes.ravel(), SCEN_LABEL):
        r = tbl[(tbl["scenario"] == key[0]) & (tbl["period"] == key[1])].iloc[0]
        factor_bars(ax, [r[c] for c, _ in FACTOR_ROWS], [lab for _, lab in FACTOR_ROWS],
                    r["projected_change_vs_today_pct"], lim, SCEN_LABEL[key])
    for ax in axes[:, 1]:
        ax.set_yticklabels([])
    fig.suptitle("What each factor does to US corn yields (corn-weighted average of counties, % vs 2025)",
                 fontsize=10, x=0.01, ha="left")
    fig.text(0.01, 0.005, "Green raises yield, orange lowers it. Factors multiply, so the net is not their simple sum. "
             "Soils showed no clear effect in the field trials and are not in the projection.", fontsize=7, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.96))
    fig.savefig(path)
    plt.close(fig)


def plot_net_map(risk: pd.DataFrame, path) -> None:
    """Net projected change vs today (technology trend and every climate factor), headline scenario."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import TwoSlopeNorm
    g = gpd.read_file(PROCESSED_DIR / "counties.gpkg")
    hl = risk[(risk["scenario"] == HEADLINE[0]) & (risk["period"] == HEADLINE[1])]
    g = g[~g["state_fips"].isin(["02", "15", "60", "66", "69", "72", "78"])]
    g = g.merge(hl[["fips", "projected_change_vs_today_pct", "in_data_range", "acres"]], on="fips", how="left").to_crs(5070)
    fig, ax = plt.subplots(figsize=(10, 6), dpi=150)
    g.plot(ax=ax, color="#ecebe6", edgecolor="none")
    has = g["projected_change_vs_today_pct"].notna() & (g["acres"] > 0)
    g[has].plot(ax=ax, column="projected_change_vs_today_pct", cmap="RdYlGn", norm=TwoSlopeNorm(0, -40, 40),
                legend=True, legend_kwds={"shrink": 0.6, "label": "corn yield vs today, all factors (%)", "extend": "both"})
    g[g["in_data_range"] == False].plot(ax=ax, color="#d9d9d9", hatch="///", edgecolor="none")  # noqa: E712
    g.boundary.plot(ax=ax, lw=0.05, color="#999")
    ax.set_title("Corn yield around 2050 vs today, moderate emissions: better farming + heat + warmth + rain + "
                 "planting + pests\nlight grey = little or no corn; hatched = heat beyond 2000-2025 experience",
                 fontsize=9)
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
