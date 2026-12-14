"""CMIP6-LOCA2 county climate projections (USGS ScienceBase).

Data release: "CMIP6-LOCA2 spatial summaries of counties (TIGER 2023) from
1950-2100 for the Contiguous United States", DOI 10.5066/P1N9IRWC. Every
model, scenario and county (TIGER ``GEOID``) is inside a handful of large
NetCDF files attached to one ScienceBase item, so files are chosen by name
from ``config/settings.yaml`` (climate.files).

Download links (D-110): small files have a plain ``url`` on
``www.sciencebase.gov``. The large NetCDFs live in ScienceBase cloud storage;
their ``downloadUri`` opens a browser app behind a captcha, so we ask the
ScienceBase API (``api.sciencebase.gov``, via the official ``sciencebasepy``
client) for signed S3 links instead. That needs a ScienceBase sign-in:
put the JSON from ScienceBase Manager's "Copy API Key" button in the
``SCIENCEBASE_TOKEN`` environment variable.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from resilient_roots.config import RAW_DIR, settings
from resilient_roots.data.http import download, session

SOURCE = "usgs_loca2_county"
SB_API = "https://www.sciencebase.gov/catalog"


def item_files(item_id: str, sess, retries: int = 4) -> list[dict]:
    for attempt in range(retries):
        r = sess.get(f"{SB_API}/item/{item_id}", params={"format": "json"}, timeout=60)
        if r.status_code < 500 or attempt == retries - 1:
            break
        time.sleep(2 ** (attempt + 1))  # ScienceBase returns occasional 502s
    r.raise_for_status()
    item = r.json()
    files = list(item.get("files", []))
    for facet in item.get("facets", []):
        files += facet.get("files", [])
    return files


TOKEN_ENV = "SCIENCEBASE_TOKEN"


def is_cloud(f: dict) -> bool:
    """Large files sit in ScienceBase cloud storage and need signed links."""
    return f.get("pathOnDisk") == "__s3__" or "catalog/file/get" not in f.get("url", "")


def signed_links(item_id: str, names: list[str]) -> dict[str, str]:
    """Signed S3 download links for cloud files, using the user's ScienceBase token."""
    raw = os.environ.get(TOKEN_ENV)
    if not raw:
        raise RuntimeError(
            f"{TOKEN_ENV} is not set. Sign in at https://sciencebase.usgs.gov/manager, "
            "click 'Copy API Key', and save the copied JSON as that environment variable."
        )
    import sciencebasepy

    sb = sciencebasepy.SbSession()
    sb.add_token(json.loads(raw))
    links = sb.generate_S3_download_links(item_id, names)
    return dict(zip(names, links))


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
        kind = "cloud, needs token" if is_cloud(f) else "direct"
        print(f"    {f['name']} ({(f.get('size') or 0) / 1e6:,.1f} MB, {kind})")
    if dry_run:
        return dest_root
    for f in [f for f in chosen if not is_cloud(f)]:
        download(f["url"], dest_root / f["name"], SOURCE, overwrite=overwrite, sess=sess, timeout=900)
    cloud = [f["name"] for f in chosen if is_cloud(f) and (overwrite or not (dest_root / f["name"]).exists())]
    if cloud:
        links = signed_links(cfg["sciencebase_item"], cloud)
        for name in cloud:
            # Record the stable catalog URL in the manifest, not the expiring signed link.
            download(links[name], dest_root / name, SOURCE, overwrite=overwrite, sess=sess, timeout=3600,
                     record_url=f"{SB_API}/item/{cfg['sciencebase_item']}#{name}")
    return dest_root
