"""CMIP6-LOCA2 monthly projections from UC San Diego, averaged to counties.

Source: the LOCA2 authors' open file server (no sign-in),
https://cirrus.ucsd.edu/~pierce/LOCA2/CONUS_regions_split/
Layout: <model>/<region>/0p0625deg/<member>/<scenario>/<var>/<file>.nc. Each
CONUS region (10 of them) has monthly-mean files per 30-year block. These are
the same LOCA2 data the USGS county release was built from (D-111).

For each file we compute the county mean of every 1/16-degree grid cell whose
centre lies in the county (counties too small to hold a cell centre take the
cell nearest their centroid). Regions overlap at their edges, so each grid
cell is counted once, by the first region (alphabetical) that contains it.
Raw files are deleted once aggregated; the URL, size and SHA-256 of each is
still logged to data/raw/MANIFEST.jsonl.

Output: data/processed/climate/loca2_county_monthly/model=<name>.parquet (one
file per model, ~110 MB each; ``pd.read_parquet`` on the folder reads them all), columns
fips, model, member, scenario, year, month, tasmax_c, tasmin_c, pr_mm_day.
"""
from __future__ import annotations

import re
import tempfile
import pickle
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from resilient_roots.config import PROCESSED_DIR, settings
from resilient_roots.data.http import download, session

SOURCE = "ucsd_loca2_monthly"
OUT_DIR = PROCESSED_DIR / "climate"
OUTPUT = OUT_DIR / "loca2_county_monthly"  # one parquet file per model; pd.read_parquet(OUTPUT) reads all
PART_DIR = OUT_DIR / "loca2_parts"
GRID_CACHE = OUT_DIR / "loca2_county_grid.pkl"

_GRID = None  # set in each worker process


def _init_worker(path: str) -> None:
    global _GRID
    with open(path, "rb") as fh:
        _GRID = pickle.load(fh)


def _work(f: "RemoteFile", tmp: str) -> Path:
    return process(f, _GRID, Path(tmp), session())

NON_CONUS = {"02", "15", "60", "66", "69", "72", "78"}
_HREF = re.compile(r'href="([^"?/][^"]*)"')


@dataclass(frozen=True)
class RemoteFile:
    model: str
    region: str
    member: str
    scenario: str
    var: str
    url: str

    @property
    def stem(self) -> str:
        return self.url.rsplit("/", 1)[-1].removesuffix(".nc")


def listdir(url: str, sess) -> list[str]:
    r = sess.get(url, timeout=60)
    r.raise_for_status()
    return [h for h in _HREF.findall(r.text) if not h.startswith(("http", "mailto"))]


def is_monthly_series(name: str, region: str) -> bool:
    """Monthly time series for this region; skip daily files and .clim climatologies."""
    return name.endswith(".nc") and ".monthly" in name and ".clim" not in name and f".{region}." in name


def in_periods(name: str, periods: list[list[int]]) -> bool:
    """Keep a file if its year span (e.g. 2045-2074) overlaps any wanted period."""
    m = re.search(r"\.(\d{4})-(\d{4})\.", name)
    if not m:
        return False
    a, b = int(m.group(1)), int(m.group(2))
    return any(a <= hi and b >= lo for lo, hi in periods)


def plan(cfg: dict | None = None, sess=None) -> list[RemoteFile]:
    """Walk the UCSD index for the configured models, scenarios, variables and periods."""
    cfg = cfg or settings()["climate"]["ucsd"]
    sess = sess or session()
    root = cfg["base_url"].rstrip("/") + "/"
    periods = [list(p) for p in settings()["climate"]["periods"].values()]
    out: list[RemoteFile] = []
    for model in cfg["models"]:
        regions = sorted(d.rstrip("/") for d in listdir(f"{root}{model}/", sess) if d.endswith("/"))
        for region in regions:
            base = f"{root}{model}/{region}/0p0625deg/"
            members = sorted(d.rstrip("/") for d in listdir(base, sess) if d.endswith("/"))
            member = cfg.get("member") if cfg.get("member") in members else members[0]
            for scen in ["historical", *cfg["scenarios"]]:
                for var in cfg["variables"]:
                    vdir = f"{base}{member}/{scen}/{var}/"
                    try:
                        names = listdir(vdir, sess)
                    except Exception:
                        print(f"    missing {model}/{region}/{member}/{scen}/{var}")
                        continue
                    for n in names:
                        if is_monthly_series(n, region) and in_periods(n, periods):
                            out.append(RemoteFile(model, region, member, scen, var, vdir + n))
    return out


# --- county weights ----------------------------------------------------------

class CountyGrid:
    """Maps 1/16-degree cells to counties, each cell owned by one region."""

    def __init__(self, counties_gpkg: Path):
        import geopandas as gpd

        c = gpd.read_file(counties_gpkg)[["fips", "geometry"]]
        # LOCA2 covers the contiguous US only: leave out AK, HI and territories.
        self.counties = c[~c["fips"].str[:2].isin(NON_CONUS)].reset_index(drop=True)
        self.fips = self.counties["fips"].to_numpy()
        self.owner: dict[tuple[int, int], str] = {}
        self.region_maps: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    @staticmethod
    def key(lat: np.ndarray, lon: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return np.round(lat * 16).astype(int), np.round(lon * 16).astype(int)

    def add_region(self, region: str, lat: np.ndarray, lon: np.ndarray) -> None:
        """Assign this region's not-yet-owned cells to counties (call regions in sorted order)."""
        import geopandas as gpd

        lon2, lat2 = np.meshgrid(np.where(lon > 180, lon - 360, lon), lat)
        ki, kj = self.key(lat2.ravel(), lon2.ravel())
        flat = np.arange(lat2.size)
        mine = np.array([self.owner.setdefault((a, b), region) == region for a, b in zip(ki, kj)])
        pts = gpd.GeoDataFrame(
            {"cell": flat[mine]}, geometry=gpd.points_from_xy(lon2.ravel()[mine], lat2.ravel()[mine]), crs="EPSG:4326"
        ).to_crs(self.counties.crs)
        hit = gpd.sjoin(pts, self.counties, predicate="within", how="inner")
        self.region_maps[region] = (hit["cell"].to_numpy(), hit["index_right"].to_numpy())

    def fill_empty(self, region_grids: dict[str, tuple[np.ndarray, np.ndarray]]) -> None:
        """Counties with no cell centre: use the nearest owned cell to the centroid."""
        import geopandas as gpd

        covered = set(np.concatenate([c for _, c in self.region_maps.values()]).tolist())
        empty = [i for i in range(len(self.fips)) if i not in covered]
        if not empty:
            return
        cents = self.counties.iloc[empty].copy()
        cents["geometry"] = cents.to_crs("EPSG:5070").centroid.to_crs(self.counties.crs)
        rows = []
        for region, (lat, lon) in region_grids.items():
            lon2, lat2 = np.meshgrid(np.where(lon > 180, lon - 360, lon), lat)
            cells, _ = self.region_maps[region]
            owned = np.unique(cells)
            rows.append(gpd.GeoDataFrame(
                {"region": region, "cell": owned},
                geometry=gpd.points_from_xy(lon2.ravel()[owned], lat2.ravel()[owned]), crs="EPSG:4326",
            ))
        allcells = pd.concat(rows, ignore_index=True).to_crs("EPSG:5070")
        near = gpd.sjoin_nearest(cents.to_crs("EPSG:5070"), allcells, how="left")
        near = near[~near.index.duplicated()]
        added = 0
        for idx, r in near.iterrows():
            if pd.isna(r.get("region")):
                continue
            cells, cidx = self.region_maps[r["region"]]
            self.region_maps[r["region"]] = (np.append(cells, int(r["cell"])), np.append(cidx, idx))
            added += 1
        print(f"    {added} small counties use their nearest grid cell")

    def aggregate(self, region: str, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """values: (time, lat*lon). Returns per-county (sum, count) arrays of shape (time, n_counties)."""
        from scipy.sparse import csr_matrix

        cells, cidx = self.region_maps[region]
        n = len(self.fips)
        w = csr_matrix((np.ones(len(cells)), (cells, cidx)), shape=(values.shape[1], n))
        ok = np.isfinite(values) & (np.abs(values) < 1e19)  # drop NaN and fill values
        sums = w.T.dot(np.where(ok, values, 0.0).T).T
        counts = w.T.dot(ok.astype(np.float64).T).T
        return np.asarray(sums), np.asarray(counts)


# --- conversion --------------------------------------------------------------

def to_units(var: str, x: np.ndarray, units: str) -> tuple[str, np.ndarray]:
    u = (units or "").strip()
    if var in ("tasmax", "tasmin"):
        return f"{var}_c", x - 273.15 if u in ("K", "degK", "kelvin") else x
    if var == "pr":
        return "pr_mm_day", x * 86400.0 if "s-1" in u or "s^-1" in u else x
    return var, x


def read_grid(path: Path) -> tuple[str, np.ndarray, np.ndarray, np.ndarray, pd.DatetimeIndex, str]:
    import xarray as xr

    with xr.open_dataset(path, decode_timedelta=False) as ds:
        name = next(v for v in ds.data_vars if ds[v].ndim == 3)
        da = ds[name]
        vals = da.values.reshape(da.shape[0], -1).astype(np.float64)
        return name, vals, ds["lat"].values, ds["lon"].values, pd.DatetimeIndex(ds["time"].values), da.attrs.get("units", "")


def process(f: RemoteFile, grid: CountyGrid, tmp: Path, sess) -> Path:
    part = PART_DIR / f.model / f"{f.stem}.parquet"
    if part.exists():
        return part
    local = tmp / f"{f.stem}.nc"
    download(f.url, local, SOURCE, sess=sess, timeout=900, overwrite=True)
    try:
        _, vals, _, _, times, units = read_grid(local)
    finally:
        local.unlink(missing_ok=True)
    col, vals = to_units(f.var, vals, units)
    sums, counts = grid.aggregate(f.region, vals)
    t_idx, c_idx = np.nonzero(counts)
    df = pd.DataFrame({
        "fips": grid.fips[c_idx], "model": f.model, "member": f.member, "scenario": f.scenario,
        "region": f.region, "var": col, "year": times.year[t_idx].astype("int16"),
        "month": times.month[t_idx].astype("int8"),
        "sum": sums[t_idx, c_idx].astype("float64"), "n": counts[t_idx, c_idx].astype("int32"),
    })
    part.parent.mkdir(parents=True, exist_ok=True)
    tmp_part = part.with_suffix(".tmp")
    df.to_parquet(tmp_part, index=False)
    tmp_part.replace(part)  # a killed run never leaves a half-written part
    return part


def build_grid(files: list[RemoteFile], tmp: Path, sess) -> CountyGrid:
    """Read one file per region for the lat/lon axes, then assign cells to counties.

    The result is cached in GRID_CACHE (delete it to rebuild).
    """
    if GRID_CACHE.exists():
        with open(GRID_CACHE, "rb") as fh:
            return pickle.load(fh)
    grid = CountyGrid(PROCESSED_DIR / "counties.gpkg")
    axes: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for region in sorted({f.region for f in files}):
        f = min((x for x in files if x.region == region), key=lambda x: len(x.url))
        local = tmp / f"axes_{region}.nc"
        download(f.url, local, SOURCE, sess=sess, timeout=900, overwrite=True)
        _, _, lat, lon, _, _ = read_grid(local)
        local.unlink()
        axes[region] = (lat, lon)
        grid.add_region(region, lat, lon)
    grid.fill_empty(axes)
    grid.counties = None  # geometry is not needed after mapping; keeps the cache small
    with open(GRID_CACHE, "wb") as fh:
        pickle.dump(grid, fh)
    return grid


def combine() -> Path:
    """Merge per-file parts into one parquet file per model (bounded memory, small files)."""
    keys = ["fips", "model", "member", "scenario", "year", "month", "var"]
    cols = ["fips", "model", "member", "scenario", "year", "month", "tasmax_c", "tasmin_c", "pr_mm_day"]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    rows, counties = 0, set()
    for model_dir in sorted(p for p in PART_DIR.iterdir() if p.is_dir()):
        df = pd.concat(
            [pd.read_parquet(p, columns=keys + ["sum", "n"]) for p in sorted(model_dir.glob("*.parquet"))],
            ignore_index=True,
        )
        df = df[~df["fips"].str[:2].isin(NON_CONUS)]
        for c in ("fips", "model", "member", "scenario", "var"):
            df[c] = df[c].astype("category")
        g = df.groupby(keys, observed=True)[["sum", "n"]].sum()
        del df
        wide = (g["sum"] / g["n"]).astype("float32").unstack("var").reset_index()
        wide.columns.name = None
        for c in ("fips", "model", "member", "scenario"):
            wide[c] = wide[c].astype(str)
        for c in cols[6:]:
            if c not in wide:
                wide[c] = np.float32("nan")
        out = OUTPUT / f"model={model_dir.name}.parquet"
        wide[cols].to_parquet(out.with_suffix(".tmp"), index=False, compression="zstd")
        out.with_suffix(".tmp").replace(out)
        rows += len(wide)
        counties |= set(wide["fips"].unique())
        print(f"    {model_dir.name}: {len(wide):,} rows")
    print(f"  wrote {OUTPUT} ({rows:,} rows, {len(counties):,} counties)")
    return OUTPUT


def fetch(overwrite: bool = False, dry_run: bool = False, workers: int | None = None) -> Path:
    cfg = settings()["climate"]["ucsd"]
    sess = session()
    files = plan(cfg, sess)
    print(f"  LOCA2 (UCSD): {len(files)} monthly files for {len(cfg['models'])} models")
    if dry_run:
        for f in files[:20]:
            print(f"    {f.url}")
        return OUTPUT
    if overwrite and PART_DIR.exists():
        import shutil
        shutil.rmtree(PART_DIR)
    if not (PROCESSED_DIR / "counties.gpkg").exists():
        raise FileNotFoundError("Run rr-fetch --source tiger first (needs data/processed/counties.gpkg)")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT_DIR) as td:
        tmp = Path(td)
        grid = build_grid(files, tmp, sess)
        todo = [f for f in files if not (PART_DIR / f.model / f"{f.stem}.parquet").exists()]
        print(f"  {len(files) - len(todo)} files already aggregated, {len(todo)} to go")
        failed = []
        # Processes, not threads: NetCDF decoding holds the GIL, so threads ran one at a time.
        with ProcessPoolExecutor(workers or cfg.get("workers", 4), initializer=_init_worker,
                                 initargs=(str(GRID_CACHE),)) as pool:
            futs = {pool.submit(_work, f, str(tmp)): f for f in todo}
            for i, fut in enumerate(as_completed(futs), 1):
                try:
                    fut.result()
                except Exception as exc:
                    failed.append(futs[fut])
                    print(f"    FAILED {futs[fut].stem}: {exc}")
                if i % 10 == 0:
                    print(f"    {i}/{len(todo)} files aggregated")
    if failed:
        raise RuntimeError(f"{len(failed)} files failed; re-run to retry only those")
    return combine()
