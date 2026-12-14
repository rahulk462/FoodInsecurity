"""New Jersey food bank and pantry locations (hand-collected).

The list lives in ``data/manual/nj_food_network.csv`` and is committed to the
repo because it is collected by hand. Every row needs a source URL and a
verified date; ``validate`` reports rows that are not ready to map.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from resilient_roots.config import MANUAL_DIR

PATH = MANUAL_DIR / "nj_food_network.csv"
REQUIRED = ["name", "network", "type", "street", "city", "state", "zip", "county_fips", "source_url", "verified_on"]
TYPES = {"food_bank", "pantry", "soup_kitchen", "mobile_pantry", "other"}


def load(path: Path = PATH) -> pd.DataFrame:
    return pd.read_csv(path, dtype={"zip": str, "county_fips": str})


def validate(df: pd.DataFrame) -> pd.DataFrame:
    """Return one row per problem: (row, column, issue)."""
    problems = []
    for col in REQUIRED:
        if col not in df:
            problems.append({"row": None, "column": col, "issue": "missing column"})
    for i, row in df.iterrows():
        for col in REQUIRED:
            if col in df and (pd.isna(row[col]) or str(row[col]).strip() == ""):
                problems.append({"row": i, "column": col, "issue": "blank"})
        if "type" in df and pd.notna(row.get("type")) and row["type"] not in TYPES:
            problems.append({"row": i, "column": "type", "issue": f"not one of {sorted(TYPES)}"})
        fips = str(row.get("county_fips", ""))
        if fips and fips != "nan" and not (len(fips) == 5 and fips.startswith("34")):
            problems.append({"row": i, "column": "county_fips", "issue": "not a 5-digit NJ FIPS"})
    return pd.DataFrame(problems, columns=["row", "column", "issue"])
