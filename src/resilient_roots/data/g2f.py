"""Genomes to Fields (G2F) maize GxE trial data from the CyVerse Data Commons.

We start from the pre-cleaned G2F GxE Prediction Competition release
(DOI 10.25739/78mn-4394), which bundles phenotypes, inbred genotypes (VCF),
weather, soil, environmental covariates and field metadata across seasons.
Files are listed with WebDAV PROPFIND rather than hard-coded, so a renamed or
added file is picked up automatically.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

from resilient_roots.config import Crop, settings
from resilient_roots.data.http import download, session

SOURCE = "g2f_cyverse"
_DAV = "{DAV:}"


@dataclass(frozen=True)
class DavEntry:
    href: str
    is_dir: bool
    size: int | None


def parse_propfind(xml_text: str) -> list[DavEntry]:
    root = ET.fromstring(xml_text)
    out = []
    for resp in root.iter(f"{_DAV}response"):
        href = resp.findtext(f"{_DAV}href", default="")
        is_dir = resp.find(f".//{_DAV}resourcetype/{_DAV}collection") is not None
        size_txt = resp.findtext(f".//{_DAV}getcontentlength")
        out.append(DavEntry(href=href, is_dir=is_dir, size=int(size_txt) if size_txt else None))
    return out


def list_dir(url: str, sess=None) -> list[DavEntry]:
    """Immediate children of a WebDAV folder (the folder itself is excluded)."""
    sess = sess or session()
    r = sess.request("PROPFIND", url, headers={"Depth": "1"}, timeout=60)
    r.raise_for_status()
    self_path = urlparse(url).path.rstrip("/")
    return [e for e in parse_propfind(r.text) if unquote(e.href).rstrip("/") != unquote(self_path)]


def walk(url: str, sess=None) -> list[tuple[str, int | None]]:
    """All files under ``url`` as (absolute_url, size)."""
    sess = sess or session()
    files = []
    for e in list_dir(url, sess):
        child = urljoin(url, e.href)
        if e.is_dir:
            files += walk(child.rstrip("/") + "/", sess)
        else:
            files.append((child, e.size))
    return files


def fetch(crop: Crop, overwrite: bool = False, dry_run: bool = False) -> Path:
    if crop.trials_source != "g2f":
        raise ValueError(f"Crop '{crop.key}' has no G2F trial source (trials.source={crop.trials_source}).")
    cfg = settings()["g2f"]
    root = cfg["webdav_root"]
    dest_root = crop.raw_dir / "g2f"
    sess = session()
    targets = [(urljoin(root, name), None) for name in cfg["top_files"]]
    for folder in cfg["folders"]:
        targets += walk(urljoin(root, folder.rstrip("/") + "/"), sess)
    total = sum(s or 0 for _, s in targets)
    print(f"  G2F: {len(targets)} files, ~{total / 1e9:.2f} GB")
    for url, _size in targets:
        rel = unquote(urlparse(url).path).split(urlparse(root).path.rstrip("/") + "/", 1)[-1]
        if dry_run:
            print(f"    {rel}")
            continue
        download(url, dest_root / rel, SOURCE, overwrite=overwrite, sess=sess, timeout=600)
    return dest_root
