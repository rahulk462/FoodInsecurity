"""Phase 2: clean the G2F field-trial data.

Inputs are the G2F competition files under ``data/raw/<crop>/g2f``. Outputs
(``data/processed/<crop>/``):

* ``plots_clean.parquet``  plot-level yields that passed every filter
* ``hybrid_env.parquet``   one row per hybrid x environment (mean of clean plots)
* ``environments.parquet`` one row per environment: site, year, coordinates,
  planting date, flags and why an environment was dropped
* ``clean_report.json``    counts removed at each step

See docs/methods.md D-201..D-208 for the reasons behind each rule.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

from resilient_roots.config import Crop

TRAIN = "Training_data"
TEST = "Testing_data"


@dataclass
class CleanRules:
    robust_z_max: float = 3.5        # plot yield outlier, within environment (D-203)
    min_stand_frac: float = 0.5      # stand < 50% of env median = damaged plot (D-203)
    max_lodged_frac: float = 0.5     # > 50% of plants lodged = damaged plot (D-203)
    min_hybrids_per_env: int = 50    # D-204
    min_repeatability: float = 0.1   # D-204, only where an env has replicates
    drop_treatments: tuple = ("disease",)  # D-205


def g2f_dir(crop: Crop):
    return crop.raw_dir / "g2f"


def env_id(s: pd.Series) -> pd.Series:
    """Standardised environment id: SITE_YEAR, upper case, no spaces (D-201)."""
    return s.astype(str).str.strip().str.upper().str.replace(r"\s+", "", regex=True)


def split_env(env: pd.Series) -> pd.DataFrame:
    m = env.str.extract(r"^(?P<site>.+)_(?P<year>\d{4})$")
    m["year"] = m["year"].astype(int)
    return m


def load_genotyped_hybrids(crop: Crop) -> set[str]:
    path = g2f_dir(crop) / TRAIN / "5_Genotype_Data_All_2014_2025_Hybrids_numerical.txt"
    ids = pd.read_csv(path, sep="\t", skiprows=1, usecols=[0]).iloc[:, 0]
    return set(ids.astype(str))


def _meta(crop: Crop) -> pd.DataFrame:
    frames = []
    for folder, fname in [(TRAIN, "2_Training_Meta_Data_2014_2023.csv"),
                          (TEST, "2_Testing_Meta_Data_2024.csv")]:
        m = pd.read_csv(g2f_dir(crop) / folder / fname)
        frames.append(m)
    m = pd.concat(frames, ignore_index=True)
    lat = m.filter(regex=r"^Weather_Station_Latitude").iloc[:, 0]
    lon = m.filter(regex=r"^Weather_Station_Longitude").iloc[:, 0]
    lat1 = m.filter(regex=r"^Latitude_of_Field_Corner_#1").iloc[:, 0]
    lon1 = m.filter(regex=r"^Longitude_of_Field_Corner_#1").iloc[:, 0]
    out = pd.DataFrame({
        "env": env_id(m["Env"]),
        "city": m["City"],
        "treatment": m["Treatment"].fillna("Standard"),
        "irrigated_flag": m["Irrigated"].astype(str).str.lower().eq("yes"),
        # Field corner first, weather station as fallback (D-202).
        "lat": pd.to_numeric(lat1, errors="coerce").fillna(pd.to_numeric(lat, errors="coerce")),
        "lon": pd.to_numeric(lon1, errors="coerce").fillna(pd.to_numeric(lon, errors="coerce")),
        "comments": m.filter(like="Issue/comment").fillna("").astype(str).agg(" | ".join, axis=1)
                     .str.strip(" |"),
    })
    out = out.drop_duplicates("env").reset_index(drop=True)
    # D-202: a site's field moves a little between years; fill a missing year
    # from the same site's median coordinates in other years.
    site = out["env"].str.replace(r"_\d{4}$", "", regex=True)
    for c in ("lat", "lon"):
        out[c] = out[c].fillna(out.groupby(site)[c].transform("median"))
    return out


def robust_z(x: pd.Series) -> pd.Series:
    med = x.median()
    mad = (x - med).abs().median() * 1.4826
    if not mad or np.isnan(mad):
        return pd.Series(0.0, index=x.index)
    return (x - med) / mad


def repeatability(plots: pd.DataFrame) -> float:
    """Entry-mean repeatability from a one-way ANOVA of hybrids within one env."""
    g = plots.groupby("hybrid")["yield_mg_ha"]
    n = g.size()
    reps = n[n > 1]
    if len(reps) < 10:
        return np.nan
    sub = plots[plots["hybrid"].isin(reps.index)]
    g = sub.groupby("hybrid")["yield_mg_ha"]
    k = len(reps)
    N = len(sub)
    grand = sub["yield_mg_ha"].mean()
    ss_b = (g.size() * (g.mean() - grand) ** 2).sum()
    ss_w = ((sub["yield_mg_ha"] - g.transform("mean")) ** 2).sum()
    ms_b, ms_w = ss_b / (k - 1), ss_w / (N - k)
    n0 = (N - (g.size() ** 2).sum() / N) / (k - 1)
    var_g = max((ms_b - ms_w) / n0, 0.0)
    nbar = N / k
    denom = var_g + ms_w / nbar
    return float(var_g / denom) if denom > 0 else np.nan


def _dates(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, format="mixed", errors="coerce")


def clean(crop: Crop, rules: CleanRules | None = None, write: bool = True) -> dict[str, pd.DataFrame]:
    rules = rules or CleanRules()
    report: dict[str, object] = {"rules": asdict(rules)}
    raw = pd.read_csv(g2f_dir(crop) / TRAIN / "1_Training_Trait_Data_2014_2023.csv", low_memory=False)
    report["plots_raw"] = len(raw)

    p = pd.DataFrame({
        "env": env_id(raw["Env"]),
        "year": raw["Year"].astype(int),
        "site": raw["Field_Location"].astype(str).str.strip().str.upper(),
        "experiment": raw["Experiment"],
        "rep": raw["Replicate"], "block": raw["Block"], "plot": raw["Plot"],
        "range": raw["Range"], "pass": raw["Pass"],
        "hybrid": raw["Hybrid"].astype(str).str.strip(),
        "parent1": raw["Hybrid_Parent1"].astype("string").str.strip(),
        "parent2": raw["Hybrid_Parent2"].astype("string").str.strip(),
        "date_planted": _dates(raw["Date_Planted"]),
        "date_harvested": _dates(raw["Date_Harvested"]),
        "stand": raw["Stand_Count_plants"],
        "root_lodged": raw["Root_Lodging_plants"],
        "stalk_lodged": raw["Stalk_Lodging_plants"],
        "pollen_dap": raw["Pollen_DAP_days"],
        "silk_dap": raw["Silk_DAP_days"],
        "plant_height_cm": raw["Plant_Height_cm"],
        "grain_moisture": raw["Grain_Moisture"],
        "yield_mg_ha": raw["Yield_Mg_ha"],
    })

    # D-206: parents from the pedigree; fill gaps by splitting the hybrid name.
    split = p["hybrid"].str.split("/", n=1, expand=True)
    p["parent1"] = p["parent1"].fillna(split[0])
    p["parent2"] = p["parent2"].fillna(split[1])

    steps = []

    def drop(mask: pd.Series, why: str):
        nonlocal p
        steps.append({"step": why, "plots_removed": int(mask.sum())})
        p = p[~mask].copy()

    drop(p["yield_mg_ha"].isna() | (p["yield_mg_ha"] <= 0), "missing or non-positive yield")
    env_stand = p.groupby("env")["stand"].transform("median")
    drop(p["stand"].notna() & (p["stand"] < rules.min_stand_frac * env_stand), "stand below half the env median")
    lodged = p[["root_lodged", "stalk_lodged"]].sum(axis=1, min_count=1)
    drop(p["stand"].gt(0) & (lodged / p["stand"] > rules.max_lodged_frac), "over half the plants lodged")
    z = p.groupby("env")["yield_mg_ha"].transform(robust_z)
    drop(z.abs() > rules.robust_z_max, f"yield outlier |robust z| > {rules.robust_z_max}")
    geno = load_genotyped_hybrids(crop)
    drop(~p["hybrid"].isin(geno), "hybrid has no genotype data")

    # Environment-level filters.
    meta = _meta(crop)
    envs = (p.groupby("env")
              .agg(site=("site", "first"), year=("year", "first"),
                   n_plots=("yield_mg_ha", "size"), n_hybrids=("hybrid", "nunique"),
                   mean_yield=("yield_mg_ha", "mean"),
                   date_planted=("date_planted", "median"),
                   date_harvested=("date_harvested", "median"),
                   silk_dap=("silk_dap", "median"), pollen_dap=("pollen_dap", "median"))
              .reset_index())
    envs["repeatability"] = envs["env"].map(p.groupby("env").apply(repeatability, include_groups=False))
    envs = envs.merge(meta, on="env", how="left")
    reason = pd.Series("", index=envs.index)
    tr = envs["treatment"].str.lower()
    for word in rules.drop_treatments:
        reason[tr.str.contains(word, na=False) & (reason == "")] = f"treatment: {word}"
    # D-205: irrigated envs are kept and flagged; Phase 4 zeroes their water-stress terms.
    envs["irrigated"] = envs["irrigated_flag"].fillna(False).astype(bool) | tr.str.contains("irrigat", na=False)
    reason[(envs["n_hybrids"] < rules.min_hybrids_per_env) & (reason == "")] = \
        f"fewer than {rules.min_hybrids_per_env} hybrids"
    reason[(envs["repeatability"] < rules.min_repeatability) & (reason == "")] = \
        f"repeatability below {rules.min_repeatability}"
    reason[(envs["lat"].isna()) & (reason == "")] = "no coordinates"
    reason[(envs["lon"] > -60) & (reason == "")] = "outside the United States"
    envs["drop_reason"] = reason.replace("", pd.NA)
    envs["managed_stress"] = tr.str.contains("drought|dry|stress|late", na=False)
    envs["source"] = "train"
    kept = envs.loc[envs["drop_reason"].isna(), "env"]
    steps.append({"step": "environment filters",
                  "plots_removed": int((~p["env"].isin(kept)).sum()),
                  "envs_removed": envs["drop_reason"].value_counts().to_dict()})
    p = p[p["env"].isin(kept)].copy()

    he = (p.groupby(["env", "hybrid"])
            .agg(year=("year", "first"), parent1=("parent1", "first"), parent2=("parent2", "first"),
                 yield_mg_ha=("yield_mg_ha", "mean"), n_plots=("yield_mg_ha", "size"),
                 silk_dap=("silk_dap", "mean"), pollen_dap=("pollen_dap", "mean"))
            .reset_index())
    he["source"] = "train"

    # D-207: 2024 testing environments, observed hybrid means only.
    obs = pd.read_csv(g2f_dir(crop) / TEST / "7_Testing_Observed_Values.csv").dropna(subset=["Yield_Mg_ha"])
    obs = obs[obs["Yield_Mg_ha"] > 0]
    t = pd.DataFrame({"env": env_id(obs["Env"]), "hybrid": obs["Hybrid"].astype(str).str.strip(),
                      "yield_mg_ha": obs["Yield_Mg_ha"]})
    t = t[t["hybrid"].isin(geno)]
    t = t[t.groupby("env")["yield_mg_ha"].transform(robust_z).abs() <= rules.robust_z_max]
    sp = t["hybrid"].str.split("/", n=1, expand=True)
    t = t.assign(year=split_env(t["env"])["year"], parent1=sp[0], parent2=sp[1], n_plots=np.nan,
                 silk_dap=np.nan, pollen_dap=np.nan, source="test2024")
    tenv = (t.groupby("env").agg(n_hybrids=("hybrid", "nunique"), mean_yield=("yield_mg_ha", "mean"))
             .reset_index())
    tenv = tenv.join(split_env(tenv["env"])).merge(meta, on="env", how="left")
    planted = pd.read_csv(g2f_dir(crop) / TEST / "2_Testing_Meta_Data_2024.csv")
    if "Date_Planted" in planted:
        tenv = tenv.merge(pd.DataFrame({"env": env_id(planted["Env"]),
                                        "date_planted": _dates(planted["Date_Planted"])}), on="env", how="left")
    tenv["source"] = "test2024"
    tenv["irrigated"] = (tenv["irrigated_flag"].fillna(False).astype(bool)
                         | tenv["treatment"].str.lower().str.contains("irrigat", na=False))
    tenv["drop_reason"] = np.where(tenv["n_hybrids"] < rules.min_hybrids_per_env,
                                   f"fewer than {rules.min_hybrids_per_env} hybrids", None)
    tenv["managed_stress"] = tenv["treatment"].str.lower().str.contains("drought|dry|stress|late", na=False)
    t = t[t["env"].isin(tenv.loc[tenv["drop_reason"].isna(), "env"])]
    he = pd.concat([he, t[he.columns]], ignore_index=True)
    envs = pd.concat([envs, tenv], ignore_index=True)
    envs["kept"] = envs["drop_reason"].isna()

    report.update({
        "steps": steps,
        "plots_clean": len(p),
        "hybrid_env_rows": len(he),
        "environments_kept": int(envs["kept"].sum()),
        "environments_total": len(envs),
        "hybrids": int(he["hybrid"].nunique()),
        "years": sorted(int(y) for y in he["year"].unique()),
    })
    out = {"plots_clean": p, "hybrid_env": he, "environments": envs}
    if write:
        crop.processed_dir.mkdir(parents=True, exist_ok=True)
        for k, df in out.items():
            df.to_parquet(crop.processed_dir / f"{k}.parquet", index=False)
        (crop.processed_dir / "clean_report.json").write_text(json.dumps(report, indent=2, default=str))
    out["report"] = report
    return out
