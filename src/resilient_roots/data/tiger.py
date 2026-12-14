"""Census cartographic boundary county polygons and FIPS codes.

Source: https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html
"""
from __future__ import annotations

from pathlib import Path

from resilient_roots.config import PROCESSED_DIR, RAW_DIR, settings
from resilient_roots.data.http import download

SOURCE = "census_tiger"


def county_url(year: int, resolution: str) -> str:
    return (
        f"https://www2.census.gov/geo/tiger/GENZ{year}/shp/"
        f"cb_{year}_us_county_{resolution}.zip"
    )


def fetch(overwrite: bool = False) -> Path:
    cfg = settings()["census"]
    year, res = cfg["tiger_year"], cfg["county_resolution"]
    url = county_url(year, res)
    dest = RAW_DIR / "census" / Path(url).name
    return download(url, dest, SOURCE, overwrite=overwrite)


def build_county_table(zip_path: Path | None = None) -> Path:
    """Write data/processed/counties.parquet (GEOID, state, name) and counties.gpkg."""
    import geopandas as gpd

    if zip_path is None:
        cfg = settings()["census"]
        zip_path = RAW_DIR / "census" / Path(county_url(cfg["tiger_year"], cfg["county_resolution"])).name
    gdf = gpd.read_file(f"zip://{zip_path}")
    gdf = gdf.rename(columns={"GEOID": "fips", "STATEFP": "state_fips", "NAME": "county_name"})
    keep = ["fips", "state_fips", "county_name", "STUSPS", "ALAND", "geometry"]
    gdf = gdf[[c for c in keep if c in gdf.columns]].rename(columns={"STUSPS": "state_abbr", "ALAND": "land_area_m2"})
    gdf["fips"] = gdf["fips"].astype(str).str.zfill(5)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    gdf.to_file(PROCESSED_DIR / "counties.gpkg", driver="GPKG")
    out = PROCESSED_DIR / "counties.parquet"
    gdf.drop(columns="geometry").to_parquet(out, index=False)
    print(f"  wrote {out} ({len(gdf):,} counties)")
    return out
