"""Command line entry point for Phase 1 downloads.

Examples
--------
    python -m resilient_roots.data.fetch --source tiger
    python -m resilient_roots.data.fetch --source food-insecurity
    python -m resilient_roots.data.fetch --source food-access
    python -m resilient_roots.data.fetch --source nass --crop corn
    python -m resilient_roots.data.fetch --source g2f --crop corn --dry-run
    python -m resilient_roots.data.fetch --source nclimgrid            # observed daily county weather
    python -m resilient_roots.data.fetch --source nass-progress --crop corn  # state planting progress
    python -m resilient_roots.data.fetch --source all --crop corn
"""
from __future__ import annotations

import argparse
import sys

from resilient_roots.config import available_crops, load_crop
from resilient_roots.config import settings
from resilient_roots.data import food_access, food_insecurity, g2f, loca2, loca2_ucsd, nass, nclimgrid, nj_food_network, tiger

SOURCES = ["tiger", "food-insecurity", "food-access", "nass", "g2f", "loca2", "nclimgrid", "nass-progress", "manual-check"]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Resilient Roots data acquisition (Phase 1)")
    p.add_argument("--source", choices=SOURCES + ["all"], required=True)
    p.add_argument("--crop", default="corn", choices=available_crops())
    p.add_argument("--overwrite", action="store_true", help="re-download files that already exist")
    p.add_argument("--dry-run", action="store_true", help="list files without downloading (g2f, loca2)")
    args = p.parse_args(argv)
    crop = load_crop(args.crop)
    todo = SOURCES if args.source == "all" else [args.source]
    failed = []
    for src in todo:
        print(f"[{src}] crop={crop.key}")
        try:
            if src == "tiger":
                path = tiger.fetch(args.overwrite)
                tiger.build_county_table(path)
            elif src == "food-insecurity":
                food_insecurity.build(food_insecurity.fetch(args.overwrite))
            elif src == "food-access":
                food_access.build(food_access.fetch(args.overwrite))
            elif src == "nass":
                nass.fetch(crop, args.overwrite)
            elif src == "g2f":
                g2f.fetch(crop, args.overwrite, args.dry_run)
            elif src == "loca2":
                if settings()["climate"].get("source", "ucsd") == "ucsd":
                    loca2_ucsd.fetch(args.overwrite, args.dry_run)
                else:
                    loca2.fetch(args.overwrite, args.dry_run)
            elif src == "nclimgrid":
                nclimgrid.fetch(args.overwrite)
                nclimgrid.build_daily()
            elif src == "nass-progress":
                nass.fetch_progress(crop, args.overwrite)
            elif src == "manual-check":
                issues = nj_food_network.validate(nj_food_network.load())
                print(f"  NJ food network: {len(issues)} open issues")
        except Exception as exc:  # keep going so one blocked source doesn't stop the rest
            print(f"  FAILED: {type(exc).__name__}: {exc}")
            failed.append(src)
    if failed:
        print(f"Failed sources: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
