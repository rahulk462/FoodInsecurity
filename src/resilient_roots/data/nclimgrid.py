"""Observed daily county weather: NOAA nClimGrid-Daily county averages (EpiNOAA).

The trend-and-weather yield model (Phase 14, D-14xx) needs *observed* weather for
every county and year that NASS reports a corn yield (2000-2025). LOCA2 runs are
climate-model weather, so their years do not line up with real seasons.

NOAA publishes nClimGrid-Daily (5 km gridded daily tmax, tmin, prcp from station
data) already averaged to counties, as one parquet file per month, on the NOAA
Open Data Dissemination bucket on AWS (no key):

    https://noaa-nclimgrid-daily-pds.s3.amazonaws.com/EpiNOAA/v1-0-0/parquet/cty/YEAR=2020/STATUS=scaled/202007.parquet

Each file has one row per county per day (fips, date, tmax, tmin, tavg, prcp; deg C
and mm). Values are strings in the release, so they are parsed here.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from resilient_roots.config import PROCESSED_DIR, RAW_DIR
from resilient_roots.data.http import download, session

SOURCE = "noaa_nclimgrid_daily_county"
BASE_URL = "https://noaa-nclimgrid-daily-pds.s3.amazonaws.com/EpiNOAA/v1-0-0/parquet/cty"
RAW = RAW_DIR / "climate" / "nclimgrid_cty"
DAILY = PROCESSED_DIR / "climate" / "nclimgrid_county_daily.parquet"
YEARS = (1999, 2025)  # 1999 for the winter (Dec) before the 2000 season


def month_url(year: int, month: int, status: str = "scaled") -> str:
    return f"{BASE_URL}/YEAR={year}/STATUS={status}/{year}{month:02d}.parquet"


def fetch(overwrite: bool = False, years: tuple[int, int] = YEARS, workers: int = 8) -> list[Path]:
    """Download one parquet per month. Recent months may only exist as 'prelim'."""
    sess = session()

    def one(ym):
        y, m = ym
        dest = RAW / f"{y}{m:02d}.parquet"
        try:
            return download(month_url(y, m), dest, SOURCE, overwrite=overwrite, sess=sess)
        except RuntimeError:
            return download(month_url(y, m, "prelim"), dest, SOURCE, overwrite=overwrite, sess=sess)

    todo = [(y, m) for y in range(years[0], years[1] + 1) for m in range(1, 13)]
    with ThreadPoolExecutor(workers) as ex:
        out = []
        futs = {ex.submit(one, ym): ym for ym in todo}
        for f, ym in futs.items():
            try:
                out.append(f.result())
            except RuntimeError as exc:  # e.g. months not yet published
                print(f"  {ym}: {exc}")
    return out


def read_month(path: Path) -> pd.DataFrame:
    d = pd.read_parquet(path, columns=["fips", "date", "tmax", "tmin", "prcp"])
    for c in ("tmax", "tmin", "prcp"):
        d[c] = pd.to_numeric(d[c], errors="coerce").astype("float32")
    d["fips"] = d["fips"].astype(str).str.zfill(5)
    return d


def build_daily(raw_dir: Path = RAW, dest: Path = DAILY) -> Path:
    """Stack the monthly files into one compact daily table (fips, date, tmax, tmin, prcp)."""
    files = sorted(raw_dir.glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"no nClimGrid files in {raw_dir}; run rr-fetch --source nclimgrid")
    d = pd.concat([read_month(f) for f in files], ignore_index=True)
    d = d.dropna(subset=["tmax", "tmin"]).drop_duplicates(["fips", "date"])
    d["fips"] = d["fips"].astype("category")
    dest.parent.mkdir(parents=True, exist_ok=True)
    d.sort_values(["fips", "date"]).to_parquet(dest, index=False)
    print(f"  wrote {dest} ({len(d):,} county-days, {d['fips'].nunique()} counties)")
    return dest


def load_daily(path: Path = DAILY) -> pd.DataFrame:
    d = pd.read_parquet(path)
    d["fips"] = d["fips"].astype(str)
    return d


def daily_array(d: pd.DataFrame, years: list[int], doy_lo: int, doy_hi: int):
    """Cube (county, year, day) of tmax, tmin, prcp for day-of-year window [doy_lo, doy_hi].

    Leap days are dropped so each year has the same days. Missing values stay NaN.
    """
    d = d[d["date"].dt.year.isin(years)]
    d = d[~((d["date"].dt.month == 2) & (d["date"].dt.day == 29))]
    doy = d["date"].dt.dayofyear.to_numpy()
    leap = d["date"].dt.is_leap_year.to_numpy() & (d["date"].dt.month > 2).to_numpy()
    doy = doy - leap
    keep = (doy >= doy_lo) & (doy <= doy_hi)
    d, doy = d[keep], doy[keep]
    fips = np.array(sorted(d["fips"].unique()))
    fi = np.searchsorted(fips, d["fips"].to_numpy())
    yi = np.searchsorted(np.array(years), d["date"].dt.year.to_numpy())
    di = doy - doy_lo
    shape = (len(fips), len(years), doy_hi - doy_lo + 1)
    out = {}
    for c in ("tmax", "tmin", "prcp"):
        a = np.full(shape, np.nan, dtype="float32")
        a[fi, yi, di] = d[c].to_numpy()
        out[c] = a
    return fips, out
