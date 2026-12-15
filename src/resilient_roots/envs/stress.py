"""Phase 4: environmental stress features and a single stress index.

Two feature sets are built per trial environment:

* **daily features** (``env_features_daily``) from the NASA POWER daily weather that
  ships with G2F: GDD, days above the heat threshold around flowering, rainfall,
  Hargreaves PET deficit, VPD. Used as environmental covariates in Phase 5.
* **portable features** (``portable_features``) computed from *monthly means* of daily
  max/min temperature and precipitation only. The county climate projections
  (LOCA2, Phase 7) have exactly these three monthly variables, so the stress
  index is defined on the portable set; the same function scores trials and
  counties, with the same z-score scaling (D-404).

See docs/methods.md D-401..D-409.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.stats import norm

from resilient_roots.config import Crop

INDEX_FEATURES = ["heat_days_flower", "tmax_flower_c", "water_deficit_mm"]
# Days in each month (non-leap; good enough for monthly climatology).
MONTH_DAYS = np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
MONTH_MID_DOY = np.cumsum(MONTH_DAYS) - MONTH_DAYS / 2


# ---------------------------------------------------------------- shared physics
def extraterrestrial_radiation_mm(lat_deg, doy):
    """FAO-56 Ra expressed as mm/day of evaporation equivalent (MJ m-2 d-1 * 0.408)."""
    lat = np.radians(np.asarray(lat_deg, dtype=float))
    doy = np.asarray(doy, dtype=float)
    dr = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
    dec = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(lat) * np.tan(dec), -1, 1))
    ra = (24 * 60 / np.pi) * 0.0820 * dr * (ws * np.sin(lat) * np.sin(dec)
                                            + np.cos(lat) * np.cos(dec) * np.sin(ws))
    return 0.408 * ra


def hargreaves_pet(tmax, tmin, lat_deg, doy):
    """Hargreaves (1985) reference ET, mm/day."""
    tmax, tmin = np.asarray(tmax, float), np.asarray(tmin, float)
    tmean = (tmax + tmin) / 2
    return 0.0023 * extraterrestrial_radiation_mm(lat_deg, doy) * (tmean + 17.8) * np.sqrt(np.clip(tmax - tmin, 0, None))


def gdd_daily(tmax, tmin, base=10.0, cap=30.0):
    """Modified GDD (86/50 method): clip both temperatures to [base, cap]."""
    tx = np.clip(tmax, base, cap)
    tn = np.clip(tmin, base, cap)
    return (tx + tn) / 2 - base


def vpd_kpa(tmean, rh):
    es = 0.6108 * np.exp(17.27 * tmean / (tmean + 237.3))
    return es * (1 - np.clip(rh, 0, 100) / 100)


def expected_hot_days(tmax_monthly_mean, days, threshold, sd):
    """Expected number of days with tmax > threshold if daily tmax ~ N(monthly mean, sd)."""
    return days * norm.sf(threshold, loc=tmax_monthly_mean, scale=sd)


def window_weights(center_doy: float, half_width: float) -> np.ndarray:
    """Share of each calendar month's days that fall in [center - hw, center + hw]."""
    lo, hi = center_doy - half_width, center_doy + half_width
    starts = np.concatenate([[0], np.cumsum(MONTH_DAYS)[:-1]]) + 1
    ends = starts + MONTH_DAYS
    overlap = np.clip(np.minimum(ends, hi + 1) - np.maximum(starts, lo), 0, None)
    return overlap / MONTH_DAYS  # fraction of each month inside the window


# ---------------------------------------------------------------- portable features
def window_weights_array(center_doy: np.ndarray, half_width: float) -> np.ndarray:
    """Vectorised window_weights: (N,) centres -> (N, 12) month fractions."""
    c = np.asarray(center_doy, float)[:, None]
    starts = (np.concatenate([[0], np.cumsum(MONTH_DAYS)[:-1]]) + 1)[None, :]
    ends = starts + MONTH_DAYS[None, :]
    overlap = np.clip(np.minimum(ends, c + half_width + 1) - np.maximum(starts, c - half_width), 0, None)
    return overlap / MONTH_DAYS[None, :]


def portable_features_array(tx: np.ndarray, tn: np.ndarray, pr: np.ndarray, lat, flower_doy,
                            agronomy: dict, tmax_sd: float, deficit_half_width: float = 30.0) -> dict:
    """Portable stress features for N rows of 12 monthly means (arrays shaped (N, 12)).

    Used for trial environments and, in Phase 7, for every county x model x year.
    """
    a = agronomy
    tx, tn, pr = (np.asarray(v, float) for v in (tx, tn, pr))
    n = tx.shape[0]
    lat = np.broadcast_to(np.asarray(lat, float), (n,))
    fd = np.broadcast_to(np.asarray(flower_doy, float), (n,))
    wf = window_weights_array(fd, a["flowering_window_days"])
    wd = window_weights_array(fd, deficit_half_width)
    ws = window_weights_array(fd, 60)
    days_f, days_d = wf * MONTH_DAYS, wd * MONTH_DAYS
    hot = expected_hot_days(tx, MONTH_DAYS[None, :], a["heat_stress_c"], tmax_sd)
    pet = hargreaves_pet(tx, tn, lat[:, None], MONTH_MID_DOY[None, :])
    gdd = gdd_daily(tx, tn, a["gdd_base_c"], a["gdd_cap_c"])
    return {
        "heat_days_flower": np.nansum(hot * wf, axis=1),
        "tmax_flower_c": np.nansum(tx * days_f, axis=1) / days_f.sum(axis=1),
        "water_deficit_mm": np.nansum((pet - pr) * days_d, axis=1),
        "precip_flower_mm": np.nansum(pr * days_d, axis=1),
        "gdd_season": np.nansum(gdd * ws * MONTH_DAYS[None, :], axis=1),
    }


def portable_features(monthly: pd.DataFrame, lat: float, flower_doy: float, crop: Crop,
                      tmax_sd: float, deficit_half_width: float = 30.0) -> dict:
    """Stress features from 12 monthly means (columns month, tmax_c, tmin_c, pr_mm_day).

    The same function scores trial environments (monthly means of NASA POWER) and
    counties (LOCA2 projections), so the stress index means the same thing for both.
    """
    m = monthly.set_index("month").reindex(range(1, 13))
    out = portable_features_array(m["tmax_c"].to_numpy()[None], m["tmin_c"].to_numpy()[None],
                                  m["pr_mm_day"].to_numpy()[None], lat, flower_doy, crop.agronomy,
                                  tmax_sd, deficit_half_width)
    return {k: float(v[0]) for k, v in out.items()}


# ---------------------------------------------------------------- trial weather
def load_weather(crop: Crop) -> pd.DataFrame:
    base = crop.raw_dir / "g2f"
    frames = [pd.read_csv(base / "Training_data/4_Training_Weather_Data_2014_2023_full_year.csv"),
              pd.read_csv(base / "Testing_data/4_Testing_Weather_Data_2024_full_year.csv")]
    w = pd.concat(frames, ignore_index=True)
    w["env"] = w["Env"].astype(str).str.strip().str.upper()
    w["date"] = pd.to_datetime(w["Date"].astype(str), format="%Y%m%d")
    w = w.rename(columns={"T2M_MAX": "tmax_c", "T2M_MIN": "tmin_c", "T2M": "tmean_c",
                          "PRECTOTCORR": "pr_mm_day", "RH2M": "rh"})
    return w[["env", "date", "tmax_c", "tmin_c", "tmean_c", "pr_mm_day", "rh"]]


def flowering_doy(envs: pd.DataFrame) -> pd.Series:
    """Flowering day-of-year = planting + days to silking (D-401).

    Missing silking -> same site's median DAP; then a latitude regression of
    flowering DOY fitted on environments with both dates.
    """
    site = envs["site"].fillna(envs["env"].str.replace(r"_\d{4}$", "", regex=True))
    dap = envs["silk_dap"].fillna(envs["pollen_dap"] + 1)
    dap = dap.fillna(dap.groupby(site).transform("median")).fillna(dap.median())
    doy = envs["date_planted"].dt.dayofyear + dap
    return doy


def fit_flowering_by_latitude(envs: pd.DataFrame) -> dict:
    ok = envs["flower_doy"].notna() & envs["lat"].notna()
    b, a = np.polyfit(envs.loc[ok, "lat"], envs.loc[ok, "flower_doy"], 1)
    resid = envs.loc[ok, "flower_doy"] - (a + b * envs.loc[ok, "lat"])
    return {"intercept": float(a), "slope_per_deg_lat": float(b), "resid_sd_days": float(resid.std())}


def daily_features(w: pd.DataFrame, env: pd.Series, crop: Crop) -> dict:
    a = crop.agronomy
    d = w.copy()
    d["doy"] = d["date"].dt.dayofyear
    f = env["flower_doy"]
    hw = a["flowering_window_days"]
    plant = env["date_planted"].dayofyear if pd.notna(env["date_planted"]) else f - 65
    season = d[(d["doy"] >= plant) & (d["doy"] <= f + 60)]
    fw = d[(d["doy"] >= f - hw) & (d["doy"] <= f + hw)]
    dw = d[(d["doy"] >= f - 30) & (d["doy"] <= f + 30)]
    pet = hargreaves_pet(dw["tmax_c"], dw["tmin_c"], env["lat"], dw["doy"])
    deficit = float(np.nansum(pet - dw["pr_mm_day"]))
    return {
        "d_gdd_season": float(gdd_daily(season["tmax_c"], season["tmin_c"], a["gdd_base_c"], a["gdd_cap_c"]).sum()),
        "d_heat_days_flower": int((fw["tmax_c"] > a["heat_stress_c"]).sum()),
        "d_heat_days_season": int((season["tmax_c"] > a["heat_stress_c"]).sum()),
        "d_tmax_flower_c": float(fw["tmax_c"].mean()),
        "d_tmin_flower_c": float(fw["tmin_c"].mean()),
        "d_precip_flower_mm": float(dw["pr_mm_day"].sum()),
        "d_precip_season_mm": float(season["pr_mm_day"].sum()),
        "d_water_deficit_mm": 0.0 if env.get("irrigated", False) else deficit,
        "d_water_deficit_raw_mm": deficit,
        "d_vpd_flower_kpa": float(vpd_kpa(fw["tmean_c"], fw["rh"]).mean()),
    }


def build(crop: Crop, write: bool = True) -> dict:
    envs = pd.read_parquet(crop.processed_dir / "environments.parquet")
    envs = envs[envs["kept"]].copy()
    envs["flower_doy"] = flowering_doy(envs)
    flower_fit = fit_flowering_by_latitude(envs)
    w = load_weather(crop)
    w = w[w["env"].isin(envs["env"])]
    # D-403: spread of daily tmax around its monthly mean in Jun-Aug (for hot-day estimate).
    w["ym"] = w["date"].dt.to_period("M")
    summer = w[w["date"].dt.month.isin([6, 7, 8])]
    tmax_sd = float((summer["tmax_c"] - summer.groupby(["env", "ym"])["tmax_c"].transform("mean")).std())

    rows = []
    for _, e in envs.iterrows():
        we = w[w["env"] == e["env"]]
        if we.empty:
            rows.append({"env": e["env"]})
            continue
        monthly = (we.assign(month=we["date"].dt.month)
                     .groupby("month")[["tmax_c", "tmin_c", "pr_mm_day"]].mean().reset_index())
        pf = portable_features(monthly, e["lat"], e["flower_doy"], crop, tmax_sd)
        if e["irrigated"]:
            pf["water_deficit_raw_mm"] = pf["water_deficit_mm"]
            pf["water_deficit_mm"] = 0.0  # D-405
        rows.append({"env": e["env"], **pf, **daily_features(we, e, crop)})
    feats = envs[["env", "site", "year", "lat", "lon", "irrigated", "managed_stress", "source",
                  "mean_yield", "n_hybrids", "flower_doy"]].merge(pd.DataFrame(rows), on="env")
    has = feats[INDEX_FEATURES].notna().all(axis=1)

    # D-404: z-score composite on the portable features; scaling saved for Phase 7.
    mu = feats.loc[has, INDEX_FEATURES].mean()
    sd = feats.loc[has, INDEX_FEATURES].std()
    z = (feats[INDEX_FEATURES] - mu) / sd
    feats["stress_index"] = z.mean(axis=1, skipna=False)
    # PC1 as a cross-check (D-406).
    Z = z[has].to_numpy()
    _, s, vt = np.linalg.svd(Z - Z.mean(0), full_matrices=False)
    load = vt[0] * np.sign(vt[0].sum())
    feats.loc[has, "stress_pc1"] = (Z - Z.mean(0)) @ load
    cuts = feats.loc[has, "stress_index"].quantile([1 / 3, 2 / 3]).to_list()
    feats["stress_class"] = pd.cut(feats["stress_index"], [-np.inf, *cuts, np.inf],
                                   labels=["low", "medium", "high"])
    r_yield = feats.loc[has, ["stress_index", "mean_yield"]].corr().iloc[0, 1]
    scaling = {
        "features": INDEX_FEATURES,
        "mean": mu.to_dict(), "sd": sd.to_dict(),
        "class_cuts": cuts, "tmax_daily_sd_c": tmax_sd,
        "flowering_by_latitude": flower_fit,
        "pc1_loadings": dict(zip(INDEX_FEATURES, load.round(3).tolist())),
        "pc1_var_explained": float(s[0] ** 2 / np.sum(s ** 2)),
        "corr_index_pc1": float(np.corrcoef(feats.loc[has, "stress_index"], feats.loc[has, "stress_pc1"])[0, 1]),
        "corr_index_env_mean_yield": float(r_yield),
        "envs_with_index": int(has.sum()), "envs_without_weather": feats.loc[~has, "env"].tolist(),
        "corr_portable_vs_daily": {
            "heat_days": float(feats[["heat_days_flower", "d_heat_days_flower"]].corr().iloc[0, 1]),
            "tmax": float(feats[["tmax_flower_c", "d_tmax_flower_c"]].corr().iloc[0, 1]),
            "deficit": float(feats[["water_deficit_mm", "d_water_deficit_mm"]].corr().iloc[0, 1]),
        },
    }
    if write:
        d = crop.processed_dir
        feats.to_parquet(d / "env_stress.parquet", index=False)
        (d / "stress_scaling.json").write_text(json.dumps(scaling, indent=2))
        plot_sites(feats, d / "stress_sites.png")
    return {"report": scaling, "features": feats}


def score(features: pd.DataFrame, scaling: dict) -> pd.Series:
    """Stress index for any table with the portable feature columns (counties in Phase 7)."""
    f = scaling["features"]
    z = (features[f] - pd.Series(scaling["mean"])) / pd.Series(scaling["sd"])
    return z.mean(axis=1, skipna=False)


def plot_sites(feats: pd.DataFrame, path) -> None:
    import geopandas as gpd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from resilient_roots.config import PROCESSED_DIR
    states = gpd.read_file(PROCESSED_DIR / "counties.gpkg").dissolve("state_fips")
    states = states.cx[-125:-66, 24:50]
    site = (feats.dropna(subset=["stress_index"])
                 .groupby("site").agg(lat=("lat", "median"), lon=("lon", "median"),
                                      stress=("stress_index", "mean"), n=("env", "size")))
    fig, ax = plt.subplots(figsize=(9, 5.5), dpi=150)
    states.boundary.plot(ax=ax, lw=0.4, color="#9a9a9a")
    sc = ax.scatter(site["lon"], site["lat"], c=site["stress"], s=18 + 6 * site["n"],
                    cmap="YlOrRd", edgecolor="#333", lw=0.4, zorder=3)
    fig.colorbar(sc, ax=ax, shrink=0.6, label="mean stress index (z)")
    ax.set_title("G2F trial sites: average heat + drought stress around flowering\n(dot size = number of site-years)")
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
