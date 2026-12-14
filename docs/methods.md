# Methods and decision log

Every analysis decision goes here, newest at the bottom of each phase, with a
short reason. Format: **D-NNN (date) — decision.** Why. What it affects.

## Phase 0: Setup

**D-001 (2026-12-14) — Python-first pipeline, R optional.**
The main pipeline is a Python package (`src/resilient_roots`) so the same code
runs in notebooks, scripts and the app build. R (`r/install_packages.R`:
rrBLUP, sommer, BGLR) is kept only to cross-check GBLUP results in Phase 5.

**D-002 (2026-12-14) — Raw and processed data are not committed.**
`data/raw/` and `data/processed/` are git-ignored and rebuilt by scripts. Only
hand-collected inputs (`data/manual/`) are committed, because they cannot be
re-downloaded. Every download is logged to `data/raw/MANIFEST.jsonl` with URL,
size, SHA-256 and time, so results can be traced to an exact file version.

**D-003 (2026-12-14) — The crop is a parameter.**
All crop-specific details (NASS query strings, GDD base/cap, heat-stress
threshold, flowering window, trial source) live in `config/crops.yaml`. Code
calls `load_crop(key)` and every CLI takes `--crop`. Corn is the only active
crop; soybeans and wheat are placeholders with NASS settings filled in and no
GxE trial source yet. Crop-specific files go under `data/raw/<crop>/`.

**D-004 (2026-12-14) — Corn agronomy defaults.**
GDD base 10 °C / cap 30 °C (the standard 50/86 °F corn method). Heat-stress day
= daily max > 35 °C, per the roadmap. Flowering window ±14 days around mid-silking
(revisit in Phase 4 once silking dates are in hand). Wheat/soy values are
literature placeholders and must be checked before use.

## Phase 1: Data acquisition

**D-101 (2026-12-14) — Start from the pre-cleaned G2F competition release.**
Use the Genomes to Fields 2025 GxE Prediction Competition data (2024 trials,
DOI 10.25739/78mn-4394) instead of assembling raw yearly G2F releases. It
already joins phenotypes, inbred VCF genotypes, weather, soil, EC covariates
and metadata across seasons, which saves most of the Phase 2 cleaning. Raw
yearly releases remain a fallback if a needed field (e.g. plot-level damage
notes) was dropped. Files are discovered by WebDAV listing, not hard-coded.

**D-102 (2026-12-14) — Climate projections from USGS CMIP6-LOCA2 county summaries.**
Instead of scraping NOAA Climate Explorer, use the USGS data release
"CMIP6-LOCA2 spatial summaries of counties (TIGER 2023)" (DOI 10.5066/P1N9IRWC):
27 CMIP6 models, SSP2-4.5/3-7.0/5-8.5, 1950–2100, already aggregated to county
GEOIDs, with threshold metrics and a water-balance model (ET, soil moisture).
Climate Explorer is built on the same LOCA downscaling, so the numbers are
consistent, but this release is bulk-downloadable and model-by-model, which
Phase 7 needs for uncertainty intervals. Default scenarios: SSP2-4.5 and SSP5-8.5.

**D-103 (2026-12-14) — Census TIGER 2023 county boundaries (1:500k).**
2023 matches the LOCA2 county GEOIDs exactly (this matters for Connecticut,
whose 2022+ planning regions replaced its counties). The 500k file is the
analysis geometry; Phase 11 simplifies it for the web.

**D-104 (2026-12-14) — NASS county estimates 2000–2024, survey only.**
Pull `CORN, GRAIN` yield, harvested acres and production at county level.
"Other (combined) counties" rows are dropped. Withheld values such as `(D)`
are kept as missing with `suppressed = True` rather than treated as zero, so
Phase 7 can tell "no corn" from "corn, but undisclosed".

**D-105 (2026-12-14) — Food insecurity: Feeding America Map the Meal Gap.**
County files need a request form, so they are saved by hand to
`data/manual/feeding_america/` (git-ignored if the license forbids
redistribution; see open question Q-1). The loader accepts changing column
names across releases. Rates are stored as fractions (0–1).

**D-106 (2026-12-14) — NJ food network is hand-collected with provenance.**
`data/manual/nj_food_network.csv` requires a source URL and a verified date
per site; `fetch --source manual-check` lists rows not ready to map. Seed rows
contain only organisation names; addresses are deliberately blank until
verified.

## Open questions

- **Q-1:** Map the Meal Gap terms of use: can the county file be committed, or
  must it stay local? (Default until answered: keep it local.)
- **Q-2:** Which G2F seasons to include. Default: all seasons in the
  competition release.
