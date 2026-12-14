"""County food insecurity rates.

Primary source (D-107): County Health Rankings & Roadmaps (CHR) national
analytic CSVs. Their "Food Insecurity" measure (v139) is Feeding America's
Map the Meal Gap (MMG) county rate, republished each year with no request
form. ``fetch`` downloads the releases listed in config/settings.yaml and
``build`` writes ``data/processed/food_insecurity.parquet`` with columns:
fips, release_year, data_year, fi_rate, fi_count, fi_ci_low, fi_ci_high.

Optional upgrade: the full MMG workbook (child rates, more years) needs a
request form at https://www.feedingamerica.org/research/map-the-meal-gap/by-county.
If you get it, save it under ``data/manual/feeding_america/`` and read it with
``load_mmg``; column names change between MMG releases, so it matches them
loosely and normalises to: fips, year, fi_rate, fi_count, child_fi_rate.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from resilient_roots.config import MANUAL_DIR, PROCESSED_DIR, RAW_DIR, settings
from resilient_roots.data.http import download, session

MMG_DIR = MANUAL_DIR / "feeding_america"
CHR_DIR = RAW_DIR / "food_insecurity" / "chr"
CHR_SOURCE = "county_health_rankings"
OUTPUT = PROCESSED_DIR / "food_insecurity.parquet"


# --- County Health Rankings (primary) ------------------------------------

def chr_url(release: int, cfg: dict | None = None) -> str:
    cfg = cfg or settings()["food_insecurity"]
    return cfg["chr_base_url"].rstrip("/") + cfg["chr_releases"][release]


def fetch(overwrite: bool = False, releases: list[int] | None = None) -> list[Path]:
    cfg = settings()["food_insecurity"]
    sess = session()
    paths = []
    for rel in releases or sorted(cfg["chr_releases"]):
        dest = CHR_DIR / f"chr_analytic_{rel}.csv"
        paths.append(download(chr_url(rel, cfg), dest, CHR_SOURCE, overwrite=overwrite, sess=sess))
    return paths


def read_chr(path: Path, measure: str = "v139", lag: int = 3) -> pd.DataFrame:
    """One CHR analytic CSV -> tidy county rows for ``measure``.

    Row 1 of the file holds long labels, row 2 the variable codes we key on.
    State (xx000) and national (00000) rows are dropped. Counties where CHR
    reports no value are kept with fi_rate = NaN so gaps stay visible.
    """
    df = pd.read_csv(path, header=1, dtype=str, low_memory=False)
    need = ["fipscode", "year", f"{measure}_rawvalue"]
    if not set(need) <= set(df.columns):
        raise ValueError(f"{path.name}: missing {set(need) - set(df.columns)}")
    out = pd.DataFrame({
        "fips": df["fipscode"].str.strip().str.zfill(5),
        "release_year": pd.to_numeric(df["year"], errors="coerce").astype("Int64"),
        "fi_rate": pd.to_numeric(df[f"{measure}_rawvalue"], errors="coerce"),
        "fi_count": pd.to_numeric(df.get(f"{measure}_numerator"), errors="coerce"),
        "fi_ci_low": pd.to_numeric(df.get(f"{measure}_cilow"), errors="coerce"),
        "fi_ci_high": pd.to_numeric(df.get(f"{measure}_cihigh"), errors="coerce"),
    })
    out = out[out["fips"].str.fullmatch(r"\d{5}") & ~out["fips"].str.endswith("000")]
    out["data_year"] = out["release_year"] - lag
    cols = ["fips", "release_year", "data_year", "fi_rate", "fi_count", "fi_ci_low", "fi_ci_high"]
    return out[cols].reset_index(drop=True)


def build(paths: list[Path] | None = None) -> Path:
    cfg = settings()["food_insecurity"]
    paths = paths or sorted(CHR_DIR.glob("chr_analytic_*.csv"))
    if not paths:
        raise FileNotFoundError(f"No CHR files in {CHR_DIR}; run rr-fetch --source food-insecurity")
    df = pd.concat([read_chr(p, cfg["chr_measure"], cfg["chr_data_lag_years"]) for p in paths], ignore_index=True)
    df = df.sort_values(["fips", "release_year"]).reset_index(drop=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUTPUT, index=False)
    summary = df.groupby("release_year")["fi_rate"].agg(["count", "median"])
    print(f"  wrote {OUTPUT} ({len(df):,} county-years)")
    for yr, r in summary.iterrows():
        print(f"    release {yr}: {int(r['count']):,} counties with a rate, median {r['median']:.3f}")
    return OUTPUT


# --- Map the Meal Gap workbook (optional, request form) ----------------------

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


def load_mmg(path: Path | None = None) -> pd.DataFrame:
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
