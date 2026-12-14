"""USDA NASS Quick Stats county estimates (acreage, yield, production).

Needs a free API key in the NASS_API_KEY environment variable:
https://quickstats.nass.usda.gov/api
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

from resilient_roots.config import Crop, settings
from resilient_roots.data.http import record, session

SOURCE = "usda_nass"

# Quick Stats marks withheld values with codes like "(D)" (disclosure) or "(Z)".
SUPPRESSION_CODES = {"(D)", "(Z)", "(NA)", "(X)", "(S)", "(L)", "(H)"}


def query_params(crop: Crop, metric: str, year: int, api_key: str) -> dict[str, str]:
    return {
        "key": api_key,
        "source_desc": "SURVEY",
        "agg_level_desc": "COUNTY",
        "commodity_desc": crop.nass["commodity_desc"],
        "short_desc": crop.nass["short_desc"][metric],
        "year": str(year),
        "format": "JSON",
    }


def tidy(records: list[dict], metric: str) -> pd.DataFrame:
    """Turn raw Quick Stats rows into one row per county-year with a 5-digit FIPS."""
    if not records:
        return pd.DataFrame(columns=["fips", "year", "metric", "value", "suppressed"])
    df = pd.DataFrame.from_records(records)
    # "Other (combined) counties" use county_ansi '' and county_code 998: drop them.
    df = df[df["county_ansi"].astype(str).str.strip() != ""].copy()
    raw = df["Value"].astype(str).str.strip()
    df["suppressed"] = raw.isin(SUPPRESSION_CODES)
    df["value"] = pd.to_numeric(raw.str.replace(",", "", regex=False).where(~df["suppressed"]), errors="coerce")
    df["fips"] = df["state_fips_code"].astype(str).str.zfill(2) + df["county_ansi"].astype(str).str.zfill(3)
    df["year"] = df["year"].astype(int)
    df["metric"] = metric
    return df[["fips", "year", "metric", "value", "suppressed", "state_alpha", "county_name"]].reset_index(drop=True)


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
        return dest
    sess = session()
    frames = []
    for metric in crop.nass["short_desc"]:
        for year in range(cfg["years"][0], cfg["years"][1] + 1):
            r = sess.get(cfg["api_url"], params=query_params(crop, metric, year, api_key), timeout=120)
            if r.status_code == 400 and "no data" in r.text.lower():
                continue  # NASS returns 400 for empty results
            r.raise_for_status()
            frames.append(tidy(r.json().get("data", []), metric))
            print(f"  {crop.key} {metric} {year}: {len(frames[-1]):,} counties")
    long = pd.concat(frames, ignore_index=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    long.to_parquet(dest, index=False)
    record(dest, cfg["api_url"] + " (paged by metric/year)", SOURCE)
    return dest


def wide(long: pd.DataFrame) -> pd.DataFrame:
    """One row per county-year with yield / area_harvested / production columns."""
    # groupby/unstack (not pivot_table) so suppressed "(D)" counties stay as NaN rows
    out = long.groupby(["fips", "year", "metric"])["value"].first().unstack("metric")
    out.columns.name = None
    return out.reset_index().replace({np.inf: np.nan})
