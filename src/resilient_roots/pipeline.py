"""``rr-run``: run analysis steps (Phase 2 onward) for one crop.

    rr-run --crop corn --step clean        # Phase 2
    rr-run --crop corn --step all          # every step in order
"""
from __future__ import annotations

import argparse
import importlib
import json

from resilient_roots.config import available_crops, load_crop

# step name -> (module, function, phase). Each function takes a Crop.
STEPS: dict[str, tuple[str, str, int]] = {
    "clean": ("resilient_roots.trials.clean", "clean", 2),
    "genotypes": ("resilient_roots.genomics.matrix", "build", 3),
    "stress": ("resilient_roots.envs.stress", "build", 4),
    "models": ("resilient_roots.models.gp", "run", 5),
    "resilience": ("resilient_roots.genomics.resilience", "build", 6),
    "trend": ("resilient_roots.risk.trend", "build", 14),  # tech trend + farm weather model (D-14xx), feeds risk
    "risk": ("resilient_roots.risk.county", "project", 7),
    "overlay": ("resilient_roots.risk.overlay", "build", 8),
    "nj": ("resilient_roots.nj.layer", "build", 9),
    "reports": ("resilient_roots.reports.county", "build", 10),
    "export": ("resilient_roots.export.static", "build", 11),
    "tradeoff": ("resilient_roots.analysis.tradeoff", "build", 13),  # extra analysis (D-13xx)
}


def run_step(name: str, crop) -> object:
    mod, fn, _ = STEPS[name]
    return getattr(importlib.import_module(mod), fn)(crop)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Resilient Roots analysis pipeline")
    p.add_argument("--crop", default="corn", choices=available_crops())
    p.add_argument("--step", required=True, choices=list(STEPS) + ["all"])
    args = p.parse_args(argv)
    crop = load_crop(args.crop)
    if crop.trials_source is None:
        p.error(f"crop '{crop.key}' has no trial data source configured yet")
    todo = list(STEPS) if args.step == "all" else [args.step]
    for name in todo:
        print(f"[{name}] crop={crop.key} (phase {STEPS[name][2]})")
        out = run_step(name, crop)
        if isinstance(out, dict) and "report" in out:
            print(json.dumps(out["report"], indent=1, default=str)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
