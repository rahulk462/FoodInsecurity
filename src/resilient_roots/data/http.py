"""Small download helpers shared by every source.

Every downloaded file gets a line in ``data/raw/MANIFEST.jsonl`` with its URL,
size, SHA-256 and retrieval time, so a later run can show exactly which
version of each source the results came from.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from resilient_roots.config import RAW_DIR

USER_AGENT = "resilient-roots-data/0.1 (research pipeline)"
MANIFEST = RAW_DIR / "MANIFEST.jsonl"


def session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    return s


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def record(path: Path, url: str, source: str, manifest: Path = MANIFEST) -> None:
    manifest.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "source": source,
        "path": str(path.relative_to(manifest.parent)) if path.is_relative_to(manifest.parent) else str(path),
        "url": url,
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
        "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    with open(manifest, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def _looks_like_payload(path: Path, content_type: str) -> bool:
    """Catch HTML pages (sign-in, captcha) saved under a data file name."""
    if path.suffix.lower() in {".html", ".htm"}:
        return True
    if "text/html" in content_type.lower():
        return False
    with open(path, "rb") as fh:
        head = fh.read(512).lstrip().lower()
    return not (head.startswith(b"<!doctype html") or head.startswith(b"<html"))


def download(
    url: str,
    dest: Path,
    source: str,
    *,
    overwrite: bool = False,
    sess: requests.Session | None = None,
    retries: int = 4,
    timeout: int = 120,
    record_url: str | None = None,
) -> Path:
    """Stream ``url`` to ``dest``; skip if it already exists unless ``overwrite``."""
    if dest.exists() and not overwrite:
        print(f"  skip (exists) {dest}")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    sess = sess or session()
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(retries):
        try:
            with sess.get(url, stream=True, timeout=timeout) as r:
                r.raise_for_status()
                with open(tmp, "wb") as fh:
                    for chunk in r.iter_content(1 << 20):
                        fh.write(chunk)
            tmp.replace(dest)
            if not _looks_like_payload(dest, r.headers.get("Content-Type", "")):
                dest.unlink()
                raise RuntimeError(f"{url} returned a web page, not a data file")
            record(dest, record_url or url, source)
            print(f"  saved {dest} ({dest.stat().st_size:,} bytes)")
            return dest
        except requests.HTTPError as exc:
            if exc.response is not None and 400 <= exc.response.status_code < 500:
                raise RuntimeError(f"HTTP {exc.response.status_code} for {url} (not retried)") from exc
            wait = 2 ** (attempt + 1)
            print(f"  {type(exc).__name__} on {url}; retry in {wait}s")
            time.sleep(wait)
        except requests.exceptions.ProxyError as exc:
            raise RuntimeError(f"Proxy refused {url}; is the host allowed in this environment?") from exc
        except requests.RequestException as exc:
            wait = 2 ** (attempt + 1)
            print(f"  {type(exc).__name__} on {url}; retry in {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"Failed to download {url} after {retries} attempts")
