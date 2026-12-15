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
*Superseded by D-107: the request form is skipped for now.*
County files need a request form, so they are saved by hand to
`data/manual/feeding_america/` (git-ignored if the license forbids
redistribution; see open question Q-1). The loader accepts changing column
names across releases. Rates are stored as fractions (0–1).

**D-106 (2026-12-14) — NJ food network is hand-collected with provenance.**
`data/manual/nj_food_network.csv` requires a source URL and a verified date
per site; `fetch --source manual-check` lists rows not ready to map. Seed rows
contain only organisation names; addresses are deliberately blank until
verified.

**D-107 (2026-12-14) — Food insecurity from County Health Rankings, not the MMG request form.**
County Health Rankings & Roadmaps (CHR) republishes Feeding America's Map the
Meal Gap county food insecurity rate as measure v139 in its free national
analytic CSVs, so no request form is needed. We pull CHR releases 2019–2025
(`rr-fetch --source food-insecurity`) into
`data/processed/food_insecurity.parquet` (fips, release_year, data_year,
fi_rate, fi_count, CI). A CHR release carries MMG data from three years
earlier (2025 release = 2022 data), recorded as `data_year`. Trade-off: CHR
has the overall rate and count only, no child rate or meal-cost figures, and
fewer years than the full MMG workbook. The MMG loader (`load_mmg`) is kept in
case the full workbook is requested later. Q-1 is moot for CHR data (public).
Caveats seen in the real files: the national median jumps from 0.112 (2024
release) to 0.142 (2025 release), reflecting the post-pandemic rise and MMG
method updates, so releases are not a clean time series; use the latest
release for the overlay. Connecticut rows use the old 8 county FIPS (09001–
09015), which do not join to TIGER 2023 planning regions; the 2025 release
also has the planning-region rows. Alaska 02261 (pre-2019 split) appears in
early releases only.

**D-108 (2026-12-14) — LOCA2 files chosen by name; ~7.4 GB default pull.**
The real ScienceBase item has no child items and no per-scenario files: all 27
models and every scenario sit inside six NetCDF files, so the old
name-pattern/scenario filter matched nothing useful. The file list is now
explicit in `config/settings.yaml`: the monthly pr/tas/tasmax/tasmin file, the
annual threshold file (has GDD10 and TXge95F, i.e. days ≥ 35 °C), the monthly
water-balance file (aet, pet, ET deficit), and the Livneh observed baseline.
Scenario subsetting moves to Phase 7 when the NetCDFs are opened. Large files
download from `sciencebase.usgs.gov` (the `downloadUri` in the ScienceBase
JSON), a different host from `www.sciencebase.gov`.

**D-109 (2026-12-14) — G2F competition release as downloaded.**
The real release (CyVerse path moved to `/iplant/projects/commons_repo/...`)
is 18 files, 144 MB: 173,960 plots, 272 environments, 5,205 hybrids,
2014–2023 training seasons plus 2024 test environments with observed yields.
Genotypes come as hybrid-level calls (VCF and a 0/1/2 numeric matrix):
5,899 hybrids × 2,425 SNPs, already filtered by the competition organisers.
Parent inbreds are listed per plot (`Hybrid_Parent1/2`) and in
`key_inbreds_G2F_2014-2025.txt`. See Q-3.

**D-110 (2026-12-14) — LOCA2 cloud files need a ScienceBase sign-in.**
The large LOCA2 NetCDFs sit in ScienceBase cloud storage. Their public
`downloadUri` opens a browser app behind a captcha, so a script cannot use it.
We use USGS's own `sciencebasepy` client to ask `api.sciencebase.gov` for
signed S3 links, authenticated with the user's ScienceBase API key (JSON from
ScienceBase Manager's "Copy API Key", stored as the `SCIENCEBASE_TOKEN`
environment variable, never committed). Small files still download directly.
The manifest records the stable catalog URL, not the expiring signed link.
Downloads that come back as an HTML page are now rejected and deleted.

**D-111 (2026-12-14) — Climate projections from UC San Diego's open LOCA2 server, aggregated by us.**
ScienceBase sign-in did not work for us (D-110), so the default climate source
is now the LOCA2 authors' own file server,
`cirrus.ucsd.edu/~pierce/LOCA2/CONUS_regions_split/`, which needs no sign-in
and holds the same CMIP6-LOCA2 data the USGS county release was built from.
We pull the monthly-mean files (tasmax, tasmin, pr) for seven models spanning
low to high climate sensitivity (ACCESS-CM2, CanESM5, EC-Earth3, GFDL-ESM4,
IPSL-CM6A-LR, MIROC6, MPI-ESM1-2-HR; member r1i1p1f1), historical 1950–2014
plus SSP2-4.5 and SSP5-8.5 to 2100: about 1,300 files and 50 GB, streamed on
the cloud machine and deleted once averaged (never more than a few hundred MB
on disk at once). CanESM5 has no monthly precipitation files on the server
(daily only), so its `pr_mm_day` is empty; use the other six models for
anything involving rainfall. The real run covers all 3,109 CONUS counties.
Sanity check: July max temperature at Champaign, IL averages ~30 °C in
1991–2014; median county July warming by 2070–99 is 2.1–4.5 °C (SSP2-4.5)
and 4.1–7.2 °C (SSP5-8.5) across models. County value = mean of the 1/16° cells whose centres fall in the
county; 14 counties too small to hold a centre use the nearest cell. The
10 CONUS regions overlap, so each cell is counted once. Output:
`data/processed/climate/loca2_county_monthly/` (one parquet per model) (fips, model, member,
scenario, year, month, tasmax_c, tasmin_c, pr_mm_day). Trade-offs against the
USGS release: seven models instead of 27 (add names in `config/settings.yaml`
to widen the spread); no precomputed daily threshold counts (days ≥ 35 °C) or
water-balance ET deficit, so Phase 4/7 heat and drought terms must come from
monthly means (e.g. July–August mean tasmax, growing-season precipitation and
a Hargreaves PET estimate from tasmax/tasmin) or from the 1.1 GB daily files
for a narrower set of counties. The `west105` region has no tasmin files; the
overlapping `west` region covers those counties, so no county lacks tasmin.
We rejected NASA NEX-GDDP-CMIP6 on AWS: daily global files with one chunk per
day, so a CONUS subset still downloads whole files (~250 MB each, measured
at ~3 MB/s), several hundred GB for the same coverage.
The USGS path still works (`climate.source: usgs`) for anyone with a
ScienceBase sign-in.

**D-112 (2026-12-15) — Downloaded data is kept in the project's shared files.**
The cloud machine that runs the pipeline is wiped after a thread goes idle,
and data is not committed (D-002). After a real run, `data/raw/` (except
streamed climate files, which are never kept) and the processed tables are
copied to the project's shared file storage under `data/` (~1 GB), so later
threads restore them instead of downloading again. That storage refuses very
large single files, which is one reason the climate table is split by model.

**D-113 (2026-12-15) — NASS county corn: annual survey plus Census of Agriculture.**
`rr-fetch --source nass` pulls Quick Stats county rows for grain yield,
harvested acres and production (`config/crops.yaml`), one call per
program/metric/year, 2000–2025 (2025 county estimates were out by Dec 2026).
The annual SURVEY program has no county estimates for New Jersey (and some
other states) after 2016; Quick Stats only has NJ state totals since then.
So we also pull the CENSUS program (Census of Agriculture, 2002/2007/2012/2017/
2022, `domain_desc=TOTAL`), which still covers all 16–17 NJ corn counties.
The census has no yield item, so census yield = production / harvested acres.
Where both programs report a county-year (8,437 cases), census-derived yield
tracks the survey yield closely (r = 0.96, median ratio 0.98), so census rows
are usable for crop weighting where the survey is missing. Rows are tagged
`program`; nothing is mixed silently. "Other (combined) counties" rows are
dropped; suppressed census values like "(D)" (3,247 rows) are kept as missing
with `suppressed=True`. A NASS 400 response means "no rows" and is skipped.
Outputs: `data/raw/corn/nass/nass_county_corn_2000_2025.parquet` (long) and
`data/processed/corn/nass_county.parquet` (one row per county-year-program).
Known quirks for Phase 2/7: a few survey rows report yield 0 with no acreage
(e.g. 06023 in 2002/2005), and county coverage shrinks over time (~1,980
counties in 2000, ~1,210 in 2025) as NASS cut county estimates.

## Open questions

- **Q-1:** Map the Meal Gap terms of use: can the county file be committed, or
  must it stay local? (Default until answered: keep it local.)
- **Q-2:** Which G2F seasons to include. Default: all seasons in the
  competition release.
- **Q-3:** The competition genotypes are hybrid-level and pre-filtered to
  2,425 SNPs. That is enough for GBLUP (Phase 5), but thin for the Phase 6
  stability GWAS. Default: use them for v1; pull the full G2F inbred GBS
  release later if the Manhattan plot is too sparse.
