"""CMIP6-LOCA2 county climate projections (USGS ScienceBase).

Data release: "CMIP6-LOCA2 spatial summaries of counties (TIGER 2023) from
1950-2100 for the Contiguous United States", DOI 10.5066/P1N9IRWC. Every
model, scenario and county (TIGER ``GEOID``) is inside a handful of large
NetCDF files attached to one ScienceBase item, so files are chosen by name
from ``config/settings.yaml`` (climate.files).

Download links: the ScienceBase JSON gives each file a ``downloadUri`` on
``sciencebase.usgs.gov`` (large S3-backed files) or a ``url`` on
``www.sciencebase.gov`` (small files). Both hosts must be reachable.
"""
from __future__ import annotations

from pathlib import Path

from resilient_roots.config import RAW_DIR, settings
from resilient_roots.data.http import download, session

SOURCE = "usgs_loca2_county"
SB_API = "https://www.sciencebase.gov/catalog"


def item_files(item_id: str, sess) -> list[dict]:
    r = sess.get(f"{SB_API}/item/{item_id}", params={"format": "json"}, timeout=60)
    r.raise_for_status()
    item = r.json()
    files = list(item.get("files", []))
    for facet in item.get("facets", []):
        files += facet.get("files", [])
    return files


def file_url(f: dict) -> str:
    """Prefer the direct download link; fall back to the catalog URL."""
    return f.get("downloadUri") or f["url"]


def select(files: list[dict], wanted: list[str]) -> list[dict]:
    """Files named in ``wanted``, in that order. Raises if any is missing."""
    by_name = {f.get("name"): f for f in files}
    missing = [w for w in wanted if w not in by_name]
    if missing:
        raise KeyError(f"Not in the ScienceBase item: {missing}. Available: {sorted(by_name)}")
    return [by_name[w] for w in wanted]


def fetch(overwrite: bool = False, dry_run: bool = False, names: list[str] | None = None) -> Path:
    cfg = settings()["climate"]
    sess = session()
    dest_root = RAW_DIR / "climate" / "loca2_county"
    chosen = select(item_files(cfg["sciencebase_item"], sess), names or cfg["files"])
    total = sum(f.get("size") or 0 for f in chosen)
    print(f"  LOCA2: {len(chosen)} files, {total / 1e9:.2f} GB")
    for f in chosen:
        if dry_run:
            print(f"    {f['name']} ({(f.get('size') or 0) / 1e6:,.1f} MB) <- {file_url(f)}")
            continue
        download(file_url(f), dest_root / f["name"], SOURCE, overwrite=overwrite, sess=sess, timeout=900)
    return dest_root
