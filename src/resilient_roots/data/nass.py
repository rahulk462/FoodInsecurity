"""USDA NASS Quick Stats county estimates (acreage, yield, production).

Needs a free API key in the NASS_API_KEY environment variable:
https://quickstats.nass.usda.gov/api

Two Quick Stats programs are pulled (D-113):
- SURVEY: annual county estimates. Several states (New Jersey among them)
  stopped getting county estimates after 2016.
- CENSUS: Census of Agriculture county totals every five years, which still
  covers those counties. The census has no yield item, so yield is derived
  as production / harvested acres in ``wide``.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from resilient_roots.config import Crop, settings
from resilient_roots.data.http import record, session

SOURCE = "usda_nass"

# Quick Stats marks withheld values with codes like "(D)" (disclosure) or "(Z)".
SUPPRESSION_CODES = {"(D)", "(Z)", "(NA)", "(X)", "(S)", "(L)", "(H)"}

COLUMNS = ["fips", "year", "program", "metric", "value", "suppressed", "state_alpha", "county_name"]


def query_params(crop: Crop, metric: str, year: int, api_key: str, program: str = "SURVEY") -> dict[str, str]:
    p = {
        "key": api_key,
        "source_desc": program,
        "agg_level_desc": "COUNTY",
        "commodity_desc": crop.nass["commodity_desc"],
        "short_desc": crop.nass["short_desc"][metric],
        "year": str(year),
        "format": "JSON",
    }
    if program == "CENSUS":
        p["domain_desc"] = "TOTAL"  # the census also splits by farm size, operator type, ...
    return p


def tidy(records: list[dict], metric: str, program: str = "SURVEY") -> pd.DataFrame:
    """Turn raw Quick Stats rows into one row per county-year with a 5-digit FIPS."""
    if not records:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.DataFrame.from_records(records)
    # "Other (combined) counties" use county_ansi '' and county_code 998: drop them.
    df = df[df["county_ansi"].astype(str).str.strip() != ""].copy()
    raw = df["Value"].astype(str).str.strip()
    df["suppressed"] = raw.isin(SUPPRESSION_CODES)
    df["value"] = pd.to_numeric(raw.str.replace(",", "", regex=False).where(~df["suppressed"]), errors="coerce")
    df["fips"] = df["state_fips_code"].astype(str).str.zfill(2) + df["county_ansi"].astype(str).str.zfill(3)
    df["year"] = df["year"].astype(int)
    df["metric"] = metric
    df["program"] = program
    return df[COLUMNS].reset_index(drop=True)


def _get(sess: requests.Session, url: str, params: dict, retries: int = 4) -> requests.Response | None:
    """One Quick Stats call. Returns None when the query has no rows."""
    for attempt in range(retries):
        try:
            r = sess.get(url, params=params, timeout=180)
        except requests.RequestException:
            if attempt == retries - 1:
                raise
            time.sleep(5 * 2**attempt)
            continue
        if r.status_code == 400:
            # NASS answers 400 both for "no data" and for an item that does not
            # exist in this program (e.g. yield in the census): both mean no rows.
            return None
        if r.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
            time.sleep(5 * 2**attempt)
            continue
        r.raise_for_status()
        return r
    return None


def jobs(crop: Crop, cfg: dict) -> list[tuple[str, str, int]]:
    """(program, metric, year) for every Quick Stats call of a full pull."""
    out = [("SURVEY", m, y) for m in crop.nass["short_desc"] for y in range(cfg["years"][0], cfg["years"][1] + 1)]
    out += [("CENSUS", m, y) for m in crop.nass["short_desc"] if m != "yield" for y in cfg.get("census_years", [])]
    return out


def fetch(crop: Crop, overwrite: bool = False) -> Path:
    cfg = settings()["nass"]
    api_key = os.environ.get(cfg["api_key_env"])
    if not api_key:
        raise RuntimeError(
            f"Set {cfg['api_key_env']} to a Quick Stats API key "
            "(free at https://quickstats.nass.usda.gov/api)."
        )
    dest = crop.raw_dir / "nass" / f"nass_county_{crop.key}_{cfg['years'][0]}_{cfg['years'][1]}.parquet"
    if dest.exists() and not overwrite:
        print(f"  skip (exists) {dest}")
        build(crop, dest)
        return dest
    sess = session()
    frames = []
    for program, metric, year in jobs(crop, cfg):
        r = _get(sess, cfg["api_url"], query_params(crop, metric, year, api_key, program))
        if r is None:
            print(f"  {crop.key} {program.lower()} {metric} {year}: no data")
            continue
        frames.append(tidy(r.json().get("data", []), metric, program))
        print(f"  {crop.key} {program.lower()} {metric} {year}: {len(frames[-1]):,} counties")
    long = pd.concat(frames, ignore_index=True)
    dupes = long.duplicated(["fips", "year", "program", "metric"]).sum()
    if dupes:
        raise ValueError(f"{dupes} duplicate county-year rows from Quick Stats; check the query filters")
    dest.parent.mkdir(parents=True, exist_ok=True)
    long.to_parquet(dest, index=False)
    record(dest, cfg["api_url"] + " (paged by program/metric/year)", SOURCE)
    build(crop, dest)
    return dest


def build(crop: Crop, raw: Path) -> Path:
    """Write ``data/processed/<crop>/nass_county.parquet``: the ``wide`` table."""
    out = crop.processed_dir / "nass_county.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    wide(pd.read_parquet(raw)).to_parquet(out, index=False)
    print(f"  wrote {out}")
    return out


def wide(long: pd.DataFrame, program: str | None = None) -> pd.DataFrame:
    """One row per county-year (and program) with yield / area_harvested / production columns.

    Census rows get yield = production / area_harvested, since the census
    publishes no yield. Pass ``program`` to keep only SURVEY or CENSUS rows.
    """
    if "program" not in long.columns:
        long = long.assign(program="SURVEY")
    if program is not None:
        long = long[long["program"] == program]
    keys = ["fips", "year", "program"]
    # groupby/unstack (not pivot_table) so suppressed "(D)" counties stay as NaN rows
    out = long.groupby(keys + ["metric"])["value"].first().unstack("metric")
    out.columns.name = None
    out = out.reset_index()
    for col in ("yield", "area_harvested", "production"):
        if col not in out.columns:
            out[col] = np.nan
    derived = out["production"] / out["area_harvested"]
    out["yield"] = out["yield"].fillna(derived.where(out["program"] == "CENSUS"))
    return out.replace({np.inf: np.nan})


# ---------------------------------------------------------------- planting progress (D-1404)
PROGRESS_DESC = {"corn": "CORN - PROGRESS, MEASURED IN PCT PLANTED"}


def fetch_progress(crop: Crop, overwrite: bool = False) -> Path:
    """Weekly state 'percent planted' from NASS Crop Progress, then the median planting date.

    Writes the raw weekly rows to data/raw/<crop>/nass/ and one row per state-year
    with ``plant50_doy`` (day of year when half the crop was planted) to
    data/processed/<crop>/planting_dates.parquet.
    """
    cfg = settings()["nass"]
    dest = crop.raw_dir / "nass" / f"nass_state_{crop.key}_planting_progress.parquet"
    if not dest.exists() or overwrite:
        api_key = os.environ.get(cfg["api_key_env"])
        if not api_key:
            raise RuntimeError(f"Set {cfg['api_key_env']} to a Quick Stats API key.")
        sess, frames = session(), []
        for year in range(cfg["years"][0], cfg["years"][1] + 1):
            params = {"key": api_key, "source_desc": "SURVEY", "agg_level_desc": "STATE",
                      "commodity_desc": crop.nass["commodity_desc"], "short_desc": PROGRESS_DESC[crop.key],
                      "year": str(year), "format": "JSON"}
            r = _get(sess, cfg["api_url"], params)
            rows = [] if r is None else r.json().get("data", [])
            print(f"  {crop.key} planting progress {year}: {len(rows)} state-weeks")
            if rows:
                df = pd.DataFrame.from_records(rows)
                frames.append(pd.DataFrame({
                    "state_fips": df["state_fips_code"].astype(str).str.zfill(2),
                    "state_alpha": df["state_alpha"], "year": df["year"].astype(int),
                    "week_ending": pd.to_datetime(df["week_ending"]),
                    "pct_planted": pd.to_numeric(df["Value"].astype(str).str.replace(",", ""), errors="coerce")}))
        long = pd.concat(frames, ignore_index=True)
        dest.parent.mkdir(parents=True, exist_ok=True)
        long.to_parquet(dest, index=False)
        record(dest, cfg["api_url"] + " (state crop progress, one call per year)", SOURCE)
    out = crop.processed_dir / "planting_dates.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    median_planting(pd.read_parquet(dest)).to_parquet(out, index=False)
    print(f"  wrote {out}")
    return out


def median_planting(long: pd.DataFrame, level: float = 50.0) -> pd.DataFrame:
    """Day of year when ``level`` % of the crop was planted, by linear interpolation between weeks."""
    rows = []
    for (st, sa, y), g in long.dropna(subset=["pct_planted"]).groupby(["state_fips", "state_alpha", "year"]):
        g = g.sort_values("week_ending")
        doy = g["week_ending"].dt.dayofyear.to_numpy(float)
        pct = np.maximum.accumulate(g["pct_planted"].to_numpy(float))
        if pct.max() < level or pct.min() > level:
            continue  # survey started after / ended before the midpoint
        rows.append({"state_fips": st, "state_alpha": sa, "year": int(y),
                     "plant50_doy": float(np.interp(level, pct, doy))})
    return pd.DataFrame(rows)
