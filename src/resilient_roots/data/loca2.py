"""CMIP6-LOCA2 county climate projections (USGS ScienceBase).

Data release: "CMIP6-LOCA2 spatial summaries of counties (TIGER 2023) from
1950-2100 for the Contiguous United States", DOI 10.5066/P1N9IRWC. County
time series are NetCDF files keyed by the TIGER ``GEOID`` (5-digit FIPS).

The release is organised as a ScienceBase item with child items; this module
walks the item tree via the ScienceBase JSON API and downloads files whose
names match the scenarios and variables we need.
"""
from __future__ import annotations

import re
from pathlib import Path

from resilient_roots.config import RAW_DIR, settings
from resilient_roots.data.http import download, session

SOURCE = "usgs_loca2_county"
SB_API = "https://www.sciencebase.gov/catalog"

# Variables needed for Phase 4/7 stress features: daily-derived temperature,
# precipitation, and the water-balance (ET / soil moisture) products.
DEFAULT_PATTERNS = [r"tasmax", r"tasmin", r"pr\b|_pr_|precip", r"thresh", r"mwbm|aet|pet|soil"]


def item_files(item_id: str, sess) -> tuple[list[dict], list[str]]:
    r = sess.get(f"{SB_API}/item/{item_id}", params={"format": "json"}, timeout=60)
    r.raise_for_status()
    item = r.json()
    files = list(item.get("files", []))
    for facet in item.get("facets", []):
        files += facet.get("files", [])
    kids = sess.get(
        f"{SB_API}/items", params={"parentId": item_id, "format": "json", "max": 200, "fields": "id,title"}, timeout=60
    )
    kids.raise_for_status()
    return files, [k["id"] for k in kids.json().get("items", [])]


def select(files: list[dict], scenarios: list[str], patterns: list[str]) -> list[dict]:
    """Keep files whose name mentions a wanted variable and (if it names one) a wanted scenario."""
    keep = []
    for f in files:
        name = f.get("name", "").lower()
        if not any(re.search(p, name) for p in patterns):
            continue
        named_ssp = re.findall(r"ssp\d{3}", name)
        if named_ssp and not set(named_ssp) & set(scenarios):
            continue
        keep.append(f)
    return keep


def fetch(overwrite: bool = False, dry_run: bool = False, patterns: list[str] | None = None) -> Path:
    cfg = settings()["climate"]
    sess = session()
    dest_root = RAW_DIR / "climate" / "loca2_county"
    stack, seen, chosen = [cfg["sciencebase_item"]], set(), []
    while stack:
        item_id = stack.pop()
        if item_id in seen:
            continue
        seen.add(item_id)
        files, kids = item_files(item_id, sess)
        chosen += [(item_id, f) for f in select(files, cfg["scenarios"], patterns or DEFAULT_PATTERNS)]
        stack += kids
    print(f"  LOCA2: {len(chosen)} files selected from {len(seen)} ScienceBase items")
    for item_id, f in chosen:
        dest = dest_root / item_id / f["name"]
        if dry_run:
            print(f"    {item_id}/{f['name']} ({f.get('size', 0) / 1e6:.1f} MB)")
            continue
        download(f["url"], dest, SOURCE, overwrite=overwrite, sess=sess, timeout=900)
    return dest_root
