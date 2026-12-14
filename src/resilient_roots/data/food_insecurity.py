"""Feeding America Map the Meal Gap (MMG) county food insecurity rates.

MMG county files are distributed through a request form, so this module does
not download anything. Request the data at
https://www.feedingamerica.org/research/map-the-meal-gap/by-county
and save the workbook under ``data/manual/feeding_america/``.

Fallback without the form: County Health Rankings republishes the MMG county
food insecurity rate in its annual national CSV (see docs/data_sources.md).

Column names change between MMG releases, so ``load`` matches them loosely
and normalises to: fips, year, fi_rate, fi_count, child_fi_rate.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from resilient_roots.config import MANUAL_DIR

MMG_DIR = MANUAL_DIR / "feeding_america"

# canonical name -> regexes tried against lower-cased column headers, in order
COLUMN_PATTERNS = {
    "fips": [r"^fips$", r"fips"],
    "year": [r"^year$"],
    "fi_rate": [r"^overall food insecurity rate", r"^food insecurity rate"],
    "fi_count": [r"# of food insecure persons overall", r"number of food insecure persons", r"food insecure persons"],
    "child_fi_rate": [r"^child food insecurity rate"],
}


def match_columns(columns: list[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    lowered = {c: re.sub(r"\s+", " ", str(c)).strip().lower() for c in columns}
    for canon, patterns in COLUMN_PATTERNS.items():
        for pat in patterns:
            hit = next((c for c, low in lowered.items() if re.search(pat, low) and c not in found.values()), None)
            if hit is not None:
                found[canon] = hit
                break
    return found


def _to_fraction(v) -> float:
    """MMG workbooks store rates as fractions (0.123); some exports use "12.3%"."""
    text = str(v).strip()
    is_pct = text.endswith("%")
    try:
        x = float(text.rstrip("%").replace(",", ""))
    except ValueError:
        return float("nan")
    return x / 100 if is_pct or x > 1 else x


def normalise(df: pd.DataFrame, year: int | None = None) -> pd.DataFrame:
    cols = match_columns(list(df.columns))
    missing = {"fips", "fi_rate"} - cols.keys()
    if missing:
        raise ValueError(f"Could not find columns {missing} in {list(df.columns)}")
    out = df[list(cols.values())].rename(columns={v: k for k, v in cols.items()})
    out["fips"] = pd.to_numeric(out["fips"], errors="coerce").astype("Int64").astype(str).str.zfill(5)
    out = out[out["fips"].str.fullmatch(r"\d{5}")]
    out = out[~out["fips"].str.endswith("000")]  # drop state / national rows
    if "year" not in out and year is not None:
        out["year"] = year
    for c in ("fi_rate", "child_fi_rate"):
        if c in out:
            out[c] = out[c].map(_to_fraction)
    return out.reset_index(drop=True)


def load(path: Path | None = None) -> pd.DataFrame:
    """Read every county sheet in the MMG workbook(s) and stack them."""
    paths = [path] if path else sorted(MMG_DIR.glob("*.xlsx")) + sorted(MMG_DIR.glob("*.csv"))
    if not paths:
        raise FileNotFoundError(f"No Map the Meal Gap files in {MMG_DIR}. See module docstring.")
    frames = []
    for p in paths:
        if p.suffix == ".csv":
            frames.append(normalise(pd.read_csv(p)))
            continue
        for sheet, df in pd.read_excel(p, sheet_name=None).items():
            if "county" not in sheet.lower():
                continue
            m = re.search(r"(20\d{2})", sheet)
            try:
                frames.append(normalise(df, int(m.group(1)) if m else None))
            except ValueError:
                continue
    return pd.concat(frames, ignore_index=True)
