"""Phase 14: technology trend + weather model fitted on real farm yields (NASS).

The trial-based projection (Phase 7) holds farming fixed: it asks how much the
*same* hybrids lose when the climate warms. Real county yields also climb every
year as seed, machinery and practices improve. This step separates the two
using 26 years of NASS county corn yields (2000-2025) and observed daily county
weather (NOAA nClimGrid):

1. **Weather features per county-year** (Apr-Sep season, from daily max/min
   temperature and rain): growing degree days 10-29 C, extreme degree days above
   29 C (heat, from daily max temperature), season rain and rain squared,
   winter (Dec-Feb) mean minimum temperature as a pest-pressure proxy, and the
   state's median planting date (NASS Crop Progress).
2. **First-difference model** (D-1402): change in log yield from one year to
   the next vs change in each weather feature. Differencing removes everything
   about a county that does not change year to year (soil, irrigation, typical
   management), and turns a steady technology trend into a constant, so the
   weather effects are not confused with the trend.
3. **Technology trend line** (D-1403): weather-adjusted yields (each year put
   back to the county's average weather) get a straight line of best fit per
   county, shrunk toward the state line when a county's own line is noisy.
4. **Planting dates** (D-1404): how much the state median planting date moves
   with spring temperature; used to shift planting under warming.
5. **Projection** (D-1406): LOCA2 monthly changes (each model, scenario, period
   vs 2000-2025) are added to the observed daily weather of 2000-2025 (delta
   method), the features recomputed from the shifted *daily* max/min, and
   the model gives the climate effect. Future yield = trend line at the period's
   midpoint x (1 + climate effect).
6. **Soils** (D-1405): county soils are fixed, so differencing removes their
   level effect; whether soil changes stress sensitivity is checked in the G2F
   trials, which have soil tests per field.

See docs/methods.md D-1401..D-1409.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from resilient_roots.config import PROCESSED_DIR, Crop, settings
from resilient_roots.data import nclimgrid

CLIMATE_DIR = PROCESSED_DIR / "climate" / "loca2_county_monthly"
YEARS = list(range(2000, 2026))
SEASON = (91, 273)            # Apr 1 - Sep 30 (non-leap day of year)
EDD_BASE_C = 29.0             # Schlenker & Roberts (2009) corn threshold
WEATHER = ["gdd", "edd", "prcp", "prcp2", "winter_tmin", "plant50_doy"]
LABELS = {"gdd": "growing degree days 10-29 C", "edd": "extreme heat, degree days above 29 C",
          "prcp": "season rain (mm)", "prcp2": "season rain squared", "winter_tmin": "winter (Dec-Feb) min temp",
          "plant50_doy": "median planting date (day of year)"}
REF_YEAR = 2025               # "today" on the trend line
MIN_YEARS = 10                # survey years needed for a county's own trend line
CLIMATE_REF = (2000, 2025)    # LOCA2 changes are measured from the same years as the observed weather


# ---------------------------------------------------------------- degree days
def degree_days_above(tmin, tmax, base):
    """Daily degree days above ``base`` by the single-sine method (Baskerville & Emin 1969)."""
    tmin, tmax = np.asarray(tmin, float), np.asarray(tmax, float)
    tmin, tmax = np.minimum(tmin, tmax), np.maximum(tmin, tmax)
    m, w = (tmax + tmin) / 2, (tmax - tmin) / 2
    with np.errstate(invalid="ignore", divide="ignore"):
        theta = np.arcsin(np.clip((base - m) / np.where(w > 0, w, 1), -1, 1))
        part = ((m - base) * (np.pi / 2 - theta) + w * np.cos(theta)) / np.pi
    out = np.where(tmax <= base, 0.0, np.where(tmin >= base, m - base, part))
    return np.where(np.isnan(tmin) | np.isnan(tmax), np.nan, out)


def season_features(tmax, tmin, prcp) -> dict:
    """(..., days) daily arrays -> season totals. NaN days are skipped (counted as the season mean)."""
    dd10 = degree_days_above(tmin, tmax, 10.0)
    dd29 = degree_days_above(tmin, tmax, EDD_BASE_C)
    n = tmax.shape[-1]

    def tot(a):  # rescale for a few missing days
        return np.nanmean(a, axis=-1) * n

    p = tot(prcp)
    return {"gdd": tot(dd10 - dd29), "edd": tot(dd29), "prcp": p, "prcp2": p ** 2 / 1000.0,
            "hot_days35": np.nansum(tmax >= 35.0, axis=-1)}


# ---------------------------------------------------------------- observed weather
def observed_weather(crop: Crop, daily: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per county-year 2000-2025 with the season features and winter min temp."""
    d = nclimgrid.load_daily() if daily is None else daily
    fips, cube = nclimgrid.daily_array(d, YEARS, *SEASON)
    f = season_features(cube["tmax"], cube["tmin"], cube["prcp"])
    out = pd.DataFrame({"fips": np.repeat(fips, len(YEARS)), "year": np.tile(YEARS, len(fips)),
                        **{k: v.ravel() for k, v in f.items()}})
    # winter = Dec of the previous year + Jan, Feb of this year
    w = d[d["date"].dt.month.isin([12, 1, 2])].copy()
    w["season_year"] = w["date"].dt.year + (w["date"].dt.month == 12)
    wt = w.groupby(["fips", "season_year"])["tmin"].mean().rename("winter_tmin").reset_index()
    out = out.merge(wt.rename(columns={"season_year": "year"}), on=["fips", "year"], how="left")
    # spring (Apr-May) mean daily max, for the planting-date response
    s = d[d["date"].dt.month.isin([4, 5])]
    sp = s.groupby(["fips", s["date"].dt.year.rename("year")])["tmax"].mean().rename("spring_tmax").reset_index()
    return out.merge(sp, on=["fips", "year"], how="left")


def survey_yields(crop: Crop) -> pd.DataFrame:
    """NASS survey county yields, plus Census of Agriculture years the survey lacks (e.g. NJ 2017, 2022).

    Census rows (``program == 'CENSUS'``) only feed the trend lines, not the
    first-difference model, which needs consecutive survey years (D-1403).
    """
    n = pd.read_parquet(crop.processed_dir / "nass_county.parquet")
    n = n[n["yield"].gt(0) & n["year"].between(YEARS[0], YEARS[-1]) & n["program"].isin(["SURVEY", "CENSUS"])]
    n = n.sort_values("program", ascending=False).drop_duplicates(["fips", "year"])  # SURVEY wins
    return n[["fips", "year", "program", "yield", "area_harvested"]].assign(state_fips=lambda x: x["fips"].str[:2])


def planting_table(crop: Crop) -> pd.DataFrame:
    p = crop.processed_dir / "planting_dates.parquet"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing; run rr-fetch --source nass-progress --crop {crop.key}")
    return pd.read_parquet(p)


def panel(crop: Crop, weather: pd.DataFrame) -> pd.DataFrame:
    y = survey_yields(crop).merge(weather, on=["fips", "year"], how="inner")
    plant = planting_table(crop)[["state_fips", "year", "plant50_doy"]]
    y = y.merge(plant, on=["state_fips", "year"], how="left")
    y["log_yield"] = np.log(y["yield"])
    return y.sort_values(["fips", "year"]).reset_index(drop=True)


# ---------------------------------------------------------------- regression helpers
def ols_cluster(X: np.ndarray, y: np.ndarray, groups: np.ndarray, w: np.ndarray | None = None):
    """(Weighted) OLS with standard errors clustered by ``groups``."""
    w = np.ones(len(y)) if w is None else w
    sw = np.sqrt(w)
    Xw, yw = X * sw[:, None], y * sw
    beta, *_ = np.linalg.lstsq(Xw, yw, rcond=None)
    e = yw - Xw @ beta
    bread = np.linalg.pinv(Xw.T @ Xw)
    meat = np.zeros((X.shape[1], X.shape[1]))
    for g in np.unique(groups):
        i = groups == g
        s = Xw[i].T @ e[i]
        meat += np.outer(s, s)
    G = len(np.unique(groups))
    n, k = X.shape
    vc = bread @ meat @ bread * G / (G - 1) * (n - 1) / (n - k)
    r2 = 1 - (e @ e) / np.sum((yw - np.average(y, weights=w) * sw) ** 2)
    return beta, np.sqrt(np.diag(vc)), float(r2)


def first_differences(p: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Year-over-year changes within each county (consecutive years only)."""
    p = p.sort_values(["fips", "year"])
    g = p.groupby("fips")
    d = p[["fips", "state_fips", "year"]].copy()
    d["gap"] = p["year"] - g["year"].shift()
    for c in ["log_yield"] + cols:
        d["d_" + c] = p[c] - g[c].shift()
    d["weight"] = np.sqrt(p["area_harvested"].fillna(0) * g["area_harvested"].shift().fillna(0))
    d = d[d["gap"] == 1]
    return d.dropna(subset=["d_log_yield"] + ["d_" + c for c in cols])


def fit_fd(p: pd.DataFrame, cols: list[str] = WEATHER) -> dict:
    """Delta log yield = trend growth + sum_k beta_k * Delta feature_k (D-1402).

    Weighted by harvested acres (geometric mean of the two years) so the
    estimate describes where corn is grown; SEs clustered by year because one
    year's weather hits many counties at once.
    """
    d = first_differences(p[p["program"] == "SURVEY"], cols)
    d = d[d["weight"] > 0]
    X = np.column_stack([np.ones(len(d))] + [d["d_" + c].to_numpy() for c in cols])
    beta, se, r2 = ols_cluster(X, d["d_log_yield"].to_numpy(), d["year"].to_numpy(), d["weight"].to_numpy())
    return {"coef": dict(zip(["trend_growth"] + cols, beta.tolist())),
            "se": dict(zip(["trend_growth"] + cols, se.tolist())),
            "r2": r2, "n": len(d), "counties": int(d["fips"].nunique()),
            "years": [int(d["year"].min()), int(d["year"].max())]}


def fit_levels(p: pd.DataFrame, cols: list[str] = WEATHER) -> dict:
    """Comparison model in levels: log yield = county effect + state trend + weather (D-1402)."""
    q = p[p["program"] == "SURVEY"].dropna(subset=cols).copy()
    q = q[q["area_harvested"] > 0]
    t = (q["year"] - REF_YEAR).to_numpy(float)
    # within-county demeaning removes county effects; state trends via state x t columns
    cols_x = []
    for st in sorted(q["state_fips"].unique()):
        cname = f"t_{st}"
        q[cname] = np.where(q["state_fips"] == st, t, 0.0)
        cols_x.append(cname)
    allc = cols + cols_x
    dm = q[allc + ["log_yield"]] - q.groupby("fips")[allc + ["log_yield"]].transform("mean")
    beta, se, r2 = ols_cluster(dm[allc].to_numpy(), dm["log_yield"].to_numpy(), q["year"].to_numpy(),
                               q["area_harvested"].to_numpy())
    return {"coef": dict(zip(cols, beta[:len(cols)].tolist())), "se": dict(zip(cols, se[:len(cols)].tolist())),
            "within_r2": r2, "n": len(q)}


# ---------------------------------------------------------------- trend lines
def weather_adjusted(p: pd.DataFrame, coef: dict, cols: list[str] = WEATHER) -> pd.Series:
    """Yield put back to the county's average weather: y * exp(-beta . (W - county mean W))."""
    adj = np.zeros(len(p))
    for c in cols:
        x = p[c]
        dev = (x - p.groupby("fips")[c].transform("mean")).fillna(0.0)  # missing feature -> no adjustment
        adj += coef[c] * dev.to_numpy()
    return p["yield"] * np.exp(-adj)


def _line(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    xm = x.mean()
    sxx = ((x - xm) ** 2).sum()
    b = ((x - xm) * (y - y.mean())).sum() / sxx
    a = y.mean() - b * xm
    resid = y - a - b * x
    se = np.sqrt((resid @ resid) / max(len(x) - 2, 1) / sxx)
    return a, b, se


def trend_lines(p: pd.DataFrame, adj: pd.Series) -> pd.DataFrame:
    """Per-county line of best fit of weather-adjusted yield on year, shrunk to the state (D-1403).

    Intercept is the trend value in REF_YEAR (bu/acre), slope in bu/acre per year.
    Slopes are shrunk toward the acre-weighted state slope with weight
    tau^2 / (tau^2 + se^2) (empirical Bayes, tau^2 by method of moments per state).
    """
    q = p.assign(y_adj=adj.to_numpy(), t=p["year"] - REF_YEAR)
    rows = []
    for f, g in q.groupby("fips"):
        if (g["program"] == "SURVEY").sum() < MIN_YEARS:
            continue
        a, b, se = _line(g["t"], g["y_adj"])
        rows.append({"fips": f, "state_fips": f[:2], "a_raw": a, "b_raw": b, "b_se": se,
                     "n_years": int(g["year"].nunique()), "last_year": int(g["year"].max()),
                     "acres": float(g["area_harvested"].tail(5).mean())})
    t = pd.DataFrame(rows)
    nat_b = np.average(t["b_raw"], weights=t["acres"].fillna(0) + 1)
    out = []
    for st, g in t.groupby("state_fips"):
        w = g["acres"].fillna(0) + 1
        bs = np.average(g["b_raw"], weights=w) if len(g) >= 3 else nat_b
        tau2 = max(np.var(g["b_raw"]) - np.mean(g["b_se"] ** 2), 0.0) if len(g) >= 3 else 0.0
        k = tau2 / (tau2 + g["b_se"] ** 2) if tau2 > 0 else 0.0 * g["b_se"]
        b = k * g["b_raw"] + (1 - k) * bs
        # keep the line through the county's own weather-adjusted mean
        gq = q[q["fips"].isin(g["fips"])].groupby("fips").agg(ym=("y_adj", "mean"), tm=("t", "mean"))
        gq = gq.reindex(g["fips"]).to_numpy()
        a = gq[:, 0] - b.to_numpy() * gq[:, 1]
        se_post = np.sqrt(1 / (1 / g["b_se"] ** 2 + (1 / tau2 if tau2 > 0 else 1e12)))
        out.append(g.assign(state_slope=bs, shrink_weight=k, trend_slope=b.to_numpy(), trend_2025=a,
                            trend_slope_se=se_post.to_numpy()))
    return pd.concat(out, ignore_index=True)


def national_trend(p: pd.DataFrame, adj: pd.Series) -> dict:
    """Acre-weighted US yield by year, raw and weather-adjusted, with its line of best fit."""
    q = p.assign(y_adj=adj.to_numpy(), w=p["area_harvested"].fillna(0))
    g = q[(q["w"] > 0) & (q["program"] == "SURVEY")].groupby("year")
    nat = pd.DataFrame({"raw": g.apply(lambda x: np.average(x["yield"], weights=x["w"])),
                        "adjusted": g.apply(lambda x: np.average(x["y_adj"], weights=x["w"]))})
    a, b, se = _line(nat.index - REF_YEAR, nat["adjusted"])
    _, b0, se0 = _line(nat.index - REF_YEAR, nat["raw"])
    return {"table": nat, "slope_bu_per_year": b, "slope_se": se, "trend_2025_bu": a,
            "raw_slope_bu_per_year": b0, "raw_slope_se": se0}


# ---------------------------------------------------------------- planting response
def fit_planting(p: pd.DataFrame, weather: pd.DataFrame, crop: Crop) -> dict:
    """State median planting date vs the state's spring (Apr-May) max temperature (D-1404).

    plant50 = state effect + trend + gamma * spring tmax; spring tmax is the corn-acre
    weighted mean over the state's counties. gamma (days per deg C) shifts planting
    in the projection.
    """
    acres = p.groupby("fips")["area_harvested"].mean().rename("acres")
    w = weather.merge(acres, on="fips").assign(state_fips=lambda x: x["fips"].str[:2])
    w = w[w["acres"] > 0]
    st = w.groupby(["state_fips", "year"]).apply(
        lambda g: np.average(g["spring_tmax"], weights=g["acres"])).rename("spring_tmax").reset_index()
    q = planting_table(crop).merge(st, on=["state_fips", "year"]).dropna()
    t = (q["year"] - REF_YEAR).to_numpy(float)
    cols = ["spring_tmax"]
    dm = q[cols + ["plant50_doy"]].assign(t=t)
    dm = dm - dm.groupby(q["state_fips"]).transform("mean")
    X = dm[["spring_tmax", "t"]].to_numpy()
    beta, se, r2 = ols_cluster(X, dm["plant50_doy"].to_numpy(), q["year"].to_numpy())
    return {"gamma_days_per_c": float(beta[0]), "gamma_se": float(se[0]),
            "trend_days_per_year": float(beta[1]), "trend_se": float(se[1]),
            "within_r2": r2, "n_state_years": len(q), "states": int(q["state_fips"].nunique())}


# ---------------------------------------------------------------- soils (trials)
def soil_check(crop: Crop) -> dict:
    """Does soil change how much a trial loses to stress? (D-1405)

    Environment mean yield (Mg/ha) ~ year + stress index x (organic matter, % sand)
    across the kept G2F environments with a soil test.
    """
    base = crop.raw_dir / "g2f"
    soil = pd.read_csv(base / "Training_data/3_Training_Soil_Data_2015_2023.csv")
    t = base / "Testing_data/3_Testing_Soil_Data_2024.csv"
    if t.exists():
        soil = pd.concat([soil, pd.read_csv(t)], ignore_index=True)
    soil["env"] = soil["Env"].astype(str).str.strip().str.upper()
    soil = soil.rename(columns={"Organic Matter LOI %": "om_pct", "% Sand": "sand_pct", "1:1 Soil pH": "ph"})
    soil = soil.groupby("env")[["om_pct", "sand_pct", "ph"]].mean()
    st = pd.read_parquet(crop.processed_dir / "env_stress.parquet")
    st = st[~st["irrigated"].fillna(False).astype(bool)].dropna(subset=["stress_index", "mean_yield"])
    q = st.join(soil, on="env").dropna(subset=["om_pct", "sand_pct"])
    out = {"n_envs": len(q), "n_sites": int(q["site"].nunique())}
    z = lambda s: (s - s.mean()) / s.std()
    X = pd.DataFrame({"const": 1.0, "year": q["year"] - q["year"].mean(), "stress": q["stress_index"],
                      "om_z": z(q["om_pct"]), "sand_z": z(q["sand_pct"])})
    X["stress_x_om"] = X["stress"] * X["om_z"]
    X["stress_x_sand"] = X["stress"] * X["sand_z"]
    beta, se, r2 = ols_cluster(X.to_numpy(float), q["mean_yield"].to_numpy(float), q["site"].to_numpy())
    out.update({"coef": dict(zip(X.columns, np.round(beta, 3).tolist())),
                "se": dict(zip(X.columns, np.round(se, 3).tolist())), "r2": round(r2, 3),
                "om_pct_sd": float(q["om_pct"].std()), "sand_pct_sd": float(q["sand_pct"].std())})
    # planting date in the trials: same site, earlier vs later years
    env = pd.read_parquet(crop.processed_dir / "environments.parquet")
    pl = env[["env", "date_planted"]].dropna()
    pl["plant_doy"] = pd.to_datetime(pl["date_planted"]).dt.dayofyear
    qq = st.merge(pl, on="env")
    qq = qq[qq.groupby("site")["env"].transform("count") >= 3]
    dm = qq[["mean_yield", "plant_doy", "year"]] - qq.groupby("site")[["mean_yield", "plant_doy", "year"]].transform("mean")
    b, s, _ = ols_cluster(dm[["plant_doy", "year"]].to_numpy(float), dm["mean_yield"].to_numpy(float),
                          qq["site"].to_numpy())
    out["trial_planting_mg_ha_per_day"] = float(b[0])
    out["trial_planting_se"] = float(s[0])
    out["trial_planting_n_envs"] = len(qq)
    return out


# ---------------------------------------------------------------- climate deltas
def loca2_deltas(path, period_years: dict[str, tuple[int, int]]) -> pd.DataFrame:
    """Monthly change (future period - 2000-2025) per county x scenario: dtmax, dtmin (C), pr ratio."""
    t = pq.read_table(path, columns=["fips", "model", "scenario", "year", "month",
                                     "tasmax_c", "tasmin_c", "pr_mm_day"]).to_pandas()
    has_pr = not t["pr_mm_day"].isna().all()
    hist = t[t["scenario"] == "historical"]
    frames = []
    for scen in [s for s in t["scenario"].unique() if s != "historical"]:
        s = pd.concat([hist, t[t["scenario"] == scen]])
        ref = s[s["year"].between(*CLIMATE_REF)].groupby(["fips", "month"])[["tasmax_c", "tasmin_c", "pr_mm_day"]].mean()
        for per, (a, b) in period_years.items():
            fut = s[s["year"].between(a, b)].groupby(["fips", "month"])[["tasmax_c", "tasmin_c", "pr_mm_day"]].mean()
            d = pd.DataFrame({"dtmax": fut["tasmax_c"] - ref["tasmax_c"], "dtmin": fut["tasmin_c"] - ref["tasmin_c"],
                              "pr_ratio": (fut["pr_mm_day"] / ref["pr_mm_day"]).clip(0.5, 2.0) if has_pr else 1.0})
            frames.append(d.reset_index().assign(model=t["model"].iloc[0], scenario=scen, period=per))
    return pd.concat(frames, ignore_index=True).assign(has_pr=has_pr)


def month_of_doy(doy_lo: int, doy_hi: int) -> np.ndarray:
    ends = np.cumsum([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
    return np.searchsorted(ends, np.arange(doy_lo, doy_hi + 1), side="left") + 1  # doy 1..365 -> month 1..12


def shifted_features(fips: np.ndarray, cube: dict, deltas: pd.DataFrame) -> pd.DataFrame:
    """Recompute season features after adding one model/scenario/period's monthly change to daily weather."""
    mon = month_of_doy(*SEASON)
    d = deltas.pivot_table(index="fips", columns="month", values=["dtmax", "dtmin", "pr_ratio"]).reindex(fips)
    dtx = d["dtmax"].to_numpy()[:, mon - 1][:, None, :]
    dtn = d["dtmin"].to_numpy()[:, mon - 1][:, None, :]
    prr = d["pr_ratio"].to_numpy()[:, mon - 1][:, None, :]
    f = season_features(cube["tmax"] + dtx, cube["tmin"] + dtn, cube["prcp"] * prr)
    out = pd.DataFrame({"fips": fips, **{k: np.nanmean(v, axis=1) for k, v in f.items()}})
    out["d_winter_tmin"] = d["dtmin"][[12, 1, 2]].mean(axis=1).to_numpy()
    out["d_spring_tmax"] = d["dtmax"][[4, 5]].mean(axis=1).to_numpy()
    return out


# ---------------------------------------------------------------- factor split for the app toggles
FACTORS = {"edd": ["edd"], "gdd": ["gdd"], "rain": ["prcp", "prcp2"], "pests_proxy": ["winter_tmin"],
           "planting": ["plant50_doy"]}


def decompose(fut: pd.DataFrame, coef: dict, total_pct: pd.Series, keys: list[str]) -> pd.DataFrame:
    """Split the median climate effect into one part per factor, so the parts multiply back to it exactly (D-1410).

    Each factor's log effect is the median across climate models. The medians don't
    quite add up to the median of the total (gap: median 0.2, at most ~2.5 points),
    so the gap is shared out in proportion to each part's size. With every factor
    switched on, the app then shows exactly the headline number.
    """
    logs = pd.DataFrame({k: sum(coef[c] * fut["d_" + c] for c in cs) for k, cs in FACTORS.items()})
    med = logs.groupby([fut[k] for k in keys]).median()
    target = np.log1p(total_pct.reindex(med.index) / 100)
    gap = target - med.sum(axis=1)
    size = med.abs()
    share = size.div(size.sum(axis=1).replace(0, np.nan), axis=0).fillna(1 / len(FACTORS))
    med = med + share.mul(gap, axis=0)
    out = 100 * (np.exp(med) - 1)
    out.columns = [f"part_{k}_pct" for k in out.columns]
    return out


# ---------------------------------------------------------------- main step
def build(crop: Crop, write: bool = True) -> dict:
    out_dir = crop.processed_dir / "trend"
    daily = nclimgrid.load_daily()
    weather = observed_weather(crop, daily)
    p = panel(crop, weather)

    fd = fit_fd(p)
    fd_no_plant = fit_fd(p, [c for c in WEATHER if c != "plant50_doy"])
    lev = fit_levels(p)
    early = fit_fd(p[p["year"] <= 2012])
    late = fit_fd(p[p["year"] >= 2012])
    coef = fd["coef"]
    adj = weather_adjusted(p, coef)
    lines = trend_lines(p, adj)
    nat = national_trend(p, adj)
    plant = fit_planting(p, weather, crop)
    soils = soil_check(crop)

    # ---- projection inputs: observed 2000-2025 daily weather, shifted by each model's change
    fips, cube = nclimgrid.daily_array(daily, YEARS, *SEASON)
    base_f = season_features(cube["tmax"], cube["tmin"], cube["prcp"])
    base = pd.DataFrame({"fips": fips, **{k: np.nanmean(v, axis=1) for k, v in base_f.items()}})
    pers = {k: tuple(v) for k, v in settings()["climate"]["periods"].items() if k != "baseline"}
    rows = []
    for f in sorted(CLIMATE_DIR.glob("model=*.parquet")):
        dl = loca2_deltas(f, pers)
        if not dl["has_pr"].iloc[0]:
            print(f"  {f.stem}: no precipitation, skipped (as in D-702)")
            continue
        for (m, sc, pe), g in dl.groupby(["model", "scenario", "period"]):
            s = shifted_features(fips, cube, g)
            rows.append(s.assign(model=m, scenario=sc, period=pe))
        print(f"  {f.stem}: done")
    fut = pd.concat(rows, ignore_index=True).merge(base, on="fips", suffixes=("", "_base"))
    for c in ["gdd", "edd", "prcp", "prcp2", "hot_days35"]:
        fut["d_" + c] = fut[c] - fut[c + "_base"]
    fut["d_plant50_doy"] = plant["gamma_days_per_c"] * fut["d_spring_tmax"]
    # yield effect of each factor, in log points
    parts = {"heat": ["gdd", "edd"], "rain": ["prcp", "prcp2"], "pests_proxy": ["winter_tmin"],
             "planting": ["plant50_doy"]}
    total = np.zeros(len(fut))
    for name, cs in parts.items():
        v = sum(coef[c] * fut["d_" + c] for c in cs)
        fut[f"effect_{name}_pct"] = 100 * (np.exp(v) - 1)
        total += v
    fut["climate_effect_pct"] = 100 * (np.exp(total) - 1)
    # outside the weather the yields were observed under? (D-1407)
    edd_cap = float(np.nanpercentile(p["edd"], 99))
    fut["edd_outside_obs"] = fut["edd"] > edd_cap

    keys = ["fips", "scenario", "period"]
    effect_cols = ["climate_effect_pct"] + [f"effect_{k}_pct" for k in parts]
    summ = fut.groupby(keys)[effect_cols + ["d_edd", "d_gdd", "d_prcp", "d_winter_tmin", "d_plant50_doy",
                                            "d_hot_days35", "edd"]].median()
    summ["climate_effect_pct_low"] = fut.groupby(keys)["climate_effect_pct"].min()
    summ["climate_effect_pct_high"] = fut.groupby(keys)["climate_effect_pct"].max()
    summ["edd_outside_obs"] = fut.groupby(keys)["edd_outside_obs"].mean() > 0.5
    summ = summ.join(decompose(fut, coef, summ["climate_effect_pct"], keys))
    summ = summ.reset_index()
    mid = {k: (a + b) / 2 for k, (a, b) in pers.items()}
    summ["period_mid_year"] = summ["period"].map(mid)

    report = {
        "panel": {"county_years": len(p), "counties": int(p["fips"].nunique()),
                  "years": [int(p["year"].min()), int(p["year"].max())]},
        "first_difference_model": fd, "fd_without_planting": fd_no_plant, "levels_model": lev,
        "fd_2000_2012": early, "fd_2012_2025": late,
        "national_trend": {k: v for k, v in nat.items() if k != "table"},
        "national_yield_by_year": nat["table"].round(1).reset_index().to_dict("records"),
        "planting": plant, "soils_trials": soils, "edd_99th_pct_observed": edd_cap,
        "trend_lines": {"counties": len(lines),
                        "median_slope_bu_per_year": float(lines["trend_slope"].median()),
                        "acre_weighted_slope": float(np.average(lines["trend_slope"], weights=lines["acres"].fillna(0) + 1))},
    }
    if write:
        out_dir.mkdir(parents=True, exist_ok=True)
        weather.to_parquet(out_dir / "county_year_weather.parquet", index=False)
        lines.to_parquet(out_dir / "county_trend.parquet", index=False)
        fut.drop(columns=[c for c in fut.columns if c.endswith("_base")]).to_parquet(
            out_dir / "county_climate_effect_by_model.parquet", index=False)
        summ.to_parquet(out_dir / "county_climate_effect.parquet", index=False)
        (out_dir / "trend_report.json").write_text(json.dumps(report, indent=2, default=float))
        plot_trend(nat, out_dir / "national_trend.png")
    return {"report": {k: v for k, v in report.items() if k != "national_yield_by_year"},
            "summary": summ, "lines": lines, "panel": p}


def plot_trend(nat: dict, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t = nat["table"]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    ax.plot(t.index, t["raw"], "o-", color="#bbb", label="actual US corn yield (acre-weighted counties)")
    ax.plot(t.index, t["adjusted"], "o", color="#1f5f8b", label="with each year's weather removed")
    x = np.array([t.index.min(), t.index.max()])
    ax.plot(x, nat["trend_2025_bu"] + nat["slope_bu_per_year"] * (x - REF_YEAR), "-", color="#c0392b",
            label=f"line of best fit: +{nat['slope_bu_per_year']:.1f} bu/acre per year")
    ax.set_ylabel("bushels per acre")
    ax.set_title("Corn yields climb every year as farming improves")
    ax.legend(frameon=False, fontsize=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
