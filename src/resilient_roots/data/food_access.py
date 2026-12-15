"""County food access from the USDA ERS Food Access Research Atlas (D-805).

Source: the Atlas's 2019 Large Retailer Access Map (LRAM): supermarkets,
supercenters and large grocery stores, on 2010 census tracts. A tract is
"low income, low access" (LILA) when it is low income and at least 500 people
or a third of residents live more than 1 mile (urban) or 10 miles (rural)
from the nearest such store, in a straight line.

``build`` aggregates tracts to counties and writes
``data/processed/food_access.parquet`` with columns:

* ``pop2010``          residents (2010 census, the Atlas's base)
* ``lila_pop``         residents of LILA tracts
* ``lila_share``       lila_pop / pop2010
* ``la_lowinc_pop``    low-income residents beyond 1 mile (urban) / 10 miles (rural)
* ``la_lowinc_share``  la_lowinc_pop / pop2010  (headline measure)
* ``n_tracts``, ``n_lila_tracts``

Tracts whose 2010 county code is not a TIGER 2023 county (Connecticut's old
counties, now planning regions, and a few renamed or split counties) are
placed by their 2010 internal point.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import pandas as pd

from resilient_roots.config import PROCESSED_DIR, RAW_DIR, settings
from resilient_roots.data.http import download

RAW = RAW_DIR / "food_access"
ZIP = RAW / "fara_2019_lram.zip"
OUTPUT = PROCESSED_DIR / "food_access.parquet"
SOURCE = "usda_ers_food_access_atlas"
COLS = ["CensusTract", "Urban", "Pop2010", "LILATracts_1And10", "LALOWI1_10"]


def fetch(overwrite: bool = False) -> Path:
    return download(settings()["food_access"]["url"], ZIP, SOURCE, overwrite=overwrite)


def read_tracts(zip_path: Path = ZIP) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path) as z, z.open(settings()["food_access"]["data_file"]) as f:
        t = pd.read_csv(f, dtype={"CensusTract": str}, usecols=COLS, encoding="latin-1")
    t["CensusTract"] = t["CensusTract"].str.zfill(11)
    # Low-access counts are blank where a tract is not low access: treat as 0.
    return t.rename(columns={"CensusTract": "tract", "Pop2010": "pop", "LILATracts_1And10": "lila",
                             "LALOWI1_10": "la_lowinc"}).fillna({"la_lowinc": 0, "lila": 0})


def tract_points(states: list[str], overwrite: bool = False) -> pd.DataFrame:
    """2010 tract internal points (tract, lat, lon) for the given state FIPS codes."""
    import geopandas as gpd
    url = settings()["food_access"]["tract_url"]
    out = []
    for st in states:
        p = download(url.format(state=st), RAW / f"tl_2010_{st}_tract10.zip", SOURCE, overwrite=overwrite)
        g = gpd.read_file(p, ignore_geometry=True)
        out.append(pd.DataFrame({"tract": g["GEOID10"], "lat": g["INTPTLAT10"].astype(float),
                                 "lon": g["INTPTLON10"].astype(float)}))
    return pd.concat(out, ignore_index=True)


def assign_county(t: pd.DataFrame, counties_gdf, points: pd.DataFrame | None = None) -> pd.Series:
    """5-digit TIGER county FIPS per tract; stale codes placed by internal point."""
    import geopandas as gpd
    fips = t["tract"].str[:5].copy()
    stale = ~fips.isin(set(counties_gdf["fips"]))
    if stale.any():
        if points is None:
            points = tract_points(sorted(fips[stale].str[:2].unique()))
        pts = t.loc[stale, ["tract"]].merge(points, on="tract", how="left")
        g = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts["lon"], pts["lat"]), crs=4326)
        # Nearest county rather than "within": a few coastal internal points sit in water.
        j = gpd.sjoin_nearest(g.to_crs(5070), counties_gdf[["fips", "geometry"]].to_crs(5070), how="left")
        j = j.drop_duplicates("tract").set_index("tract")["fips"]
        fips[stale] = t.loc[stale, "tract"].map(j)
    return fips


def aggregate(t: pd.DataFrame, fips: pd.Series) -> pd.DataFrame:
    t = t.assign(fips=fips, lila=t["lila"].astype(int))
    g = t.groupby("fips").agg(pop2010=("pop", "sum"), n_tracts=("tract", "size"),
                              n_lila_tracts=("lila", "sum"), la_lowinc_pop=("la_lowinc", "sum"))
    g["lila_pop"] = t[t["lila"] == 1].groupby("fips")["pop"].sum().reindex(g.index).fillna(0)
    pop = g["pop2010"].where(g["pop2010"] > 0)
    g["lila_share"] = g["lila_pop"] / pop
    g["la_lowinc_share"] = g["la_lowinc_pop"] / pop
    return g.reset_index()


def build(zip_path: Path = ZIP) -> pd.DataFrame:
    import geopandas as gpd
    counties = gpd.read_file(PROCESSED_DIR / "counties.gpkg")
    t = read_tracts(zip_path)
    fips = assign_county(t, counties)
    unplaced = int(fips.isna().sum())
    out = aggregate(t, fips)
    out["release"] = settings()["food_access"]["release"]
    out.to_parquet(OUTPUT, index=False)
    print(f"  food access: {len(out)} counties from {len(t)} tracts; {unplaced} tracts not placed")
    return out
