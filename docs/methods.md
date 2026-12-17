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

## Phase 2: Clean the field data

Run: `rr-run --crop corn --step clean` (`src/resilient_roots/trials/clean.py`).
Outputs in `data/processed/corn/`: `plots_clean.parquet`,
`hybrid_env.parquet`, `environments.parquet`, `clean_report.json`.

**D-201 (2026-12-15) — Environment id = SITE_YEAR.**
Every file uses the G2F `Env` code (e.g. `IAH1A_2014`), upper-cased and with
spaces removed. G2F splits one location into `IAH1a/b/c` when several fields
are planted; these stay separate environments. Site = text before `_YEAR`.

**D-202 (2026-12-15) — Trial coordinates: field corner, then weather station, then same site.**
Field corner #1 is used where reported, otherwise the weather-station position.
Fifteen site-years had neither; they take the median position of the same site
in other years (fields move a few hundred metres between years, which is
irrelevant at county scale). One environment still had none and is dropped.
The German site `GEH1` (and any other env east of 60° W) is dropped: it can't
be matched to US county climate.

**D-203 (2026-12-15) — Plot filters.**
In order: (1) yield missing or ≤ 0 (9,039 plots); (2) stand count < 50% of the
environment median (1,114; poor emergence or damage); (3) root + stalk lodging
> 50% of the stand (8,396; storm-flattened plots whose yield measures
harvest loss rather than genetics); (4) yield more than 3.5 robust z-scores
(median/MAD) from the environment median (968); (5) hybrid without genotype
data (1,793). Lodging and stand are only used when recorded.

**D-204 (2026-12-15) — Environment filters: ≥ 50 hybrids and repeatability ≥ 0.1.**
Repeatability is the entry-mean repeatability from a one-way ANOVA of
replicated hybrids within the environment. Twenty environments had ≈ 0, i.e.
replicate 1 and replicate 2 of the same hybrid were uncorrelated (checked
directly: e.g. ARH1_2017 r = −0.06, IAH4_2019 r = −0.03, while a normal
environment such as IAH1_2019 has r = 0.62). Their yields carry no genetic
signal, so they are dropped. Environments with < 50 hybrids (small satellite
trials) are dropped because a within-environment correlation from them is
too noisy for Phase 5 metrics.

**D-205 (2026-12-15) — Disease trials dropped; irrigated and managed-stress trials kept and flagged.**
The four NYH1 "Disease trial" environments were inoculated, so yield reflects
the disease, not weather. Irrigated environments (25 kept, mostly southern
sites from 2022 on) are kept because they are the hottest sites and Phase 4/7
need that heat range; `irrigated = True` tells Phase 4 to set their
water-deficit term to zero. Drought, dryland and late-planting trials are kept
with `managed_stress = True`; they are real stress environments.

**D-206 (2026-12-15) — Parents from the pedigree; competition genotypes are already hybrid-level.**
Each hybrid's two parents come from `Hybrid_Parent1/2` (or by splitting the
hybrid name at `/` where missing; 2% of rows). The competition release ships
genotypes already computed per hybrid (5,899 hybrids × 2,425 SNPs, coded
0/0.5/1) rather than per inbred, so "keep hybrids whose parents are both
genotyped" becomes "keep hybrids that have a genotype row" (98% of plots).
Parents are kept in `hybrid_env.parquet` for later family-level summaries.

**D-207 (2026-12-15) — Hybrid × environment means, and 2024 added from the test set.**
Phase 5+ works on one value per hybrid × environment: the mean of its clean
plots (most environments have 1–2 reps; a mixed model with spatial terms is
a later refinement). The competition's 2024 testing environments are added
from `7_Testing_Observed_Values.csv` (hybrid means only, no flowering dates;
outliers removed with the same robust-z rule). Rows carry `source`
(`train` | `test2024`).

**D-208 (2026-12-15) — Result.**
173,960 raw plots → 137,839 clean plots (2014–2023); 101,570 hybrid ×
environment means across 261 environments (2014–2024, 21–27 per year) and
5,891 genotyped hybrids. 33 environments dropped (20 low repeatability,
5 < 50 hybrids, 4 disease, 3 outside the US, 1 no coordinates); reasons are
in `environments.parquet:drop_reason`.

## Phase 3: Genotype matrix

Run: `rr-run --crop corn --step genotypes` (`src/resilient_roots/genomics/matrix.py`).
Outputs in `data/processed/corn/genomics/`.

**D-301 (2026-12-15) — Use the competition's hybrid genotypes (PHG-imputed, B73 v5).**
The release's numeric file codes each hybrid × SNP as 0 / 0.5 / 1 (share of
the alternate allele); we multiply by 2 to get 0/1/2 dosage. The calls come
from the Maize Practical Haplotype Graph aligned to **B73 RefGen_v5**
(Zm-B73-REFERENCE-NAM-5.0, gene ids `Zm00001eb…`), per the competition README.
Phase 6 must look up candidate genes in the v5 annotation, not v4.

**D-302 (2026-12-15) — Hybrid genotype = average of parent dosages.**
The release already did this step (hybrid rows were "derived from inbred
genotype data"), so we use the hybrid rows directly. `hybrid_from_parents()`
implements the same rule for any future inbred-level release.

**D-303 (2026-12-15) — SNP QC: missingness > 20% or MAF < 0.05 dropped; mean imputation.**
2,425 SNPs → 2,243 (123 for missingness, 59 for MAF). No hybrid had > 50%
missing calls. Remaining gaps (≈ 3% of calls) take the SNP's mean dosage.

**D-304 (2026-12-15) — G = VanRaden method 1.**
G = ZZ′ / 2Σp(1−p), Z = X − 2p, over the 5,891 phenotyped hybrids (mean
diagonal 0.90, mean off-diagonal ≈ 0). Saved as float32 `G.npy` with row ids
in `G_ids.txt`. The matrix is not full rank (2,243 SNPs < 5,891 hybrids), so
Phase 5 fits GBLUP in marker space (ridge) where that is cheaper.

**D-305 (2026-12-15) — Population structure follows the tester.**
PC1 and PC2 explain 11.6% and 9.8% of variance; clusters line up with the
tester (second) parent, as expected for G2F's tester-cross design
(`docs/figures/phase3_pca.png`). Phase 5 cross-validation therefore reports
results that are not inflated by close relatives only where folds group by
parent; see D-50x.

![PCA](figures/phase3_pca.png)

## Phase 4: Environmental stress features

Run: `rr-run --crop corn --step stress` (`src/resilient_roots/envs/stress.py`).
Outputs: `data/processed/corn/env_stress.parquet`, `stress_scaling.json`,
`stress_sites.png` (copy in `docs/figures/phase4_stress_sites.png`).

**D-401 (2026-12-15) — Flowering date = planting date + days to silking.**
Environment median silking DAP; where silking is missing (2024 and some sites),
pollen DAP + 1, then the same site's median DAP, then the overall median
(67 days). For counties (Phase 7), flowering day-of-year comes from a linear
fit on trial latitude: DOY ≈ 18.0 + 4.45 × latitude (residual SD 11 days;
≈ 15 July at 40° N).

**D-402 (2026-12-15) — Two feature sets: daily (for models) and portable (for the index).**
The county projections have only monthly mean daily max/min temperature and
precipitation (D-111), so a stress index built from daily trial weather could
not be applied to counties. The stress index is therefore defined on
*portable* features computed from 12 monthly means by one function,
`portable_features()`, that scores trials and counties alike:
expected days > 35 °C within ±14 days of flowering, mean daily max in that
window, and the water deficit Σ(Hargreaves PET − rain) within ±30 days of
flowering. Daily-resolution versions (prefixed `d_`: GDD over the season, heat
days, rain, deficit, VPD from NASA POWER humidity) are kept as environmental
covariates for Phase 5. Portable and daily versions agree closely across the
258 environments (r = 0.91 heat days, 0.97 tmax, 0.96 deficit).

**D-403 (2026-12-15) — Hot days from monthly means via a normal approximation.**
Expected days with tmax > 35 °C = days × P(N(monthly mean, σ) > 35), with
σ = 2.84 °C, the standard deviation of daily max around its monthly mean in
June–August across all trial weather. The same σ is used for counties.

**D-404 (2026-12-15) — Stress index = mean of three z-scores; scaling frozen for counties.**
z-scores use the mean and SD over the 258 trial environments (saved in
`stress_scaling.json`) so a county's index is on the trials' scale and Phase 7
can tell when a county falls outside the trial range. GDD is a covariate, not
part of the index (more heat units are not in themselves a stress).
PC1 of the three z-scores is the cross-check: it explains 70% of variance,
loads on all three, and correlates 0.995 with the composite, so the simpler
composite is used.

**D-405 (2026-12-15) — Irrigated trials have water deficit set to 0.**
Their heat terms are kept; the raw deficit is stored as `water_deficit_raw_mm`.
Counties are scored as rain-fed (most US corn is not irrigated; a Phase 7
caveat for Nebraska, Kansas and the High Plains).

**D-406 (2026-12-15) — Low / medium / high stress = tertiles.**
Cut points −0.49 and 0.27 (z). Mean environment yield is 10.3, 10.3 and
8.7 Mg/ha in the three classes; heat days 0.2 / 0.9 / 6.0; deficit 9 / 91 /
155 mm. The index correlates −0.35 with environment mean yield. TXH2 2015–17
have no weather file and get no index (3 of 261 environments).

## Phase 5: Genomic prediction models

Run: `rr-run --crop corn --step models` (`src/resilient_roots/models/gp.py`,
≈ 1 min on 4 cores). Outputs in `data/processed/corn/models/`:
`cv_results.csv` (table below), `cv_folds.csv`, `hybrid_effects.parquet`,
`marker_effects.parquet`, `final_model.json`.

**D-501 (2026-12-15) — One record per hybrid × environment; deviations from the environment mean.**
97,960 records (the 3 environments without weather are left out), 5,887
hybrids, 258 environments. Genetic models predict the deviation from the
environment mean; the environment mean comes from the training data (known
environment) or is predicted (new environment).

**D-502 (2026-12-15) — GBLUP in marker form; G×E as SNP principal components × covariates.**
Model A is ridge regression on all 2,243 centred SNPs, which is GBLUP with the
VanRaden G (D-304). Model B adds a ridge regression of environment means on
five covariates, used only when the environment is new. Model C adds a
reaction norm: the top 50 SNP principal components (70% of SNP variance)
multiplied by the five covariates, i.e. the Jarquín et al. (2014) G∘Ω kernel
written in feature space. This gives each hybrid a genomic slope on each
covariate, which Phases 6–7 reuse. Normal equations with separate penalties
for the SNP and G×E blocks; the SNP block is accumulated per hybrid
(Z′ diag(n) Z), so 98k records solve in seconds.

**D-503 (2026-12-15) — Covariates are the portable Phase 4 features.**
Expected heat days at flowering, flowering-window max temperature, water
deficit, season GDD and flowering-window rain, all from monthly means
(D-402), so the fitted model can be driven by county projections in Phase 7.
Daily-only covariates (VPD) are not used, for that reason.

**D-504 (2026-12-15) — Cross-validation.**
CV1 = 5 folds by hybrid (all records of a test hybrid held out). CV0 = 5
folds by year (≈ 2 years per fold; whole years held out, which is stricter than
random environments because sites share weather within a year). CV00 = test
records whose year *and* hybrid are both held out, trained only on records
with neither. Penalties are tuned once per scheme on an inner 80/20 hybrid
split of the first fold's training data (grid λ_g ∈ {0.3…30},
λ_GE ∈ {3…300}); chosen λ_g = 3. Metric: Pearson r between predicted and
observed yield within each test environment (≥ 20 test records), averaged
over environments, and overall RMSE. Seed 2026.

**D-505 (2026-12-15) — Results: what G×E adds.**

| Scheme | Model | Within-env r (± SD over folds) | RMSE (Mg/ha) |
|---|---|---|---|
| CV0 | Environment mean only | — (constant within env) | 2.95 |
| CV0 | Env mean + hybrid mean | 0.330 ± 0.084 | 2.91 |
| CV0 | A: GBLUP (SNPs) | 0.295 ± 0.079 | 2.89 |
| CV0 | B: A + env covariates | 0.295 ± 0.079 | 2.74 |
| CV0 | C: A + B + G×E reaction norm | 0.291 ± 0.081 | 2.75 |
| CV00 | Environment mean only | — (constant within env) | 2.91 |
| CV00 | Env mean + hybrid mean | — (constant within env) | 2.91 |
| CV00 | A: GBLUP (SNPs) | 0.224 ± 0.089 | 2.88 |
| CV00 | B: A + env covariates | 0.224 ± 0.089 | 2.77 |
| CV00 | C: A + B + G×E reaction norm | 0.229 ± 0.087 | 2.79 |
| CV1 | Environment mean only | — (constant within env) | 1.72 |
| CV1 | Env mean + hybrid mean | — (constant within env) | 1.72 |
| CV1 | A: GBLUP (SNPs) | 0.312 ± 0.015 | 1.64 |
| CV1 | B: A + env covariates | 0.312 ± 0.015 | 1.64 |
| CV1 | C: A + B + G×E reaction norm | 0.334 ± 0.014 | 1.62 |

Reading: genomics predicts unseen hybrids with r ≈ 0.31 within an
environment, in line with published G2F results. The G×E reaction norm adds
+0.022 (0.312 → 0.334, about 7%) for new hybrids in known environments, and
nothing measurable when the environment itself is new (CV0, CV00), where the
error is dominated by not knowing the environment mean: covariates explain
only 23% of the variance in environment means. Covariates do cut RMSE for new
environments (2.89 → 2.74 Mg/ha). The hybrid-mean baseline beats GBLUP in CV0
(0.33 vs 0.29) because the same hybrids were seen in other years; genomics
matters when the hybrid is new. Caveat: CV1 folds split by hybrid, not by
parent, so half-sibs of a test hybrid are in training; this matches how the
model is used here (ranking G2F hybrids) but overstates accuracy for wholly
new families.

**D-506 (2026-12-15) — Final model for Phases 6–7.**
Model C refitted on all records with the CV1 penalties (λ_g = 3,
λ_GE = 300). Residual SD within environment 1.57 Mg/ha; residual SD of
environment means around the covariate fit 2.13 Mg/ha (both feed Phase 7
uncertainty). Per-hybrid main effects and covariate slopes are in
`hybrid_effects.parquet`; SNP effects in `marker_effects.parquet`.

## Phase 6: Resilience scores

Run: `rr-run --crop corn --step resilience` (`src/resilient_roots/genomics/resilience.py`).
Outputs in `data/processed/corn/resilience/`: `hybrid_resilience.parquet`,
`stability_scan.parquet`, `candidate_genes.csv`, `quadrant.png`,
`manhattan.png` (copies in `docs/figures/`).

**D-601 (2026-12-15) — Finlay–Wilkinson on the stress index, relative to the average hybrid.**
For each hybrid: (yield − environment mean) = a + b × (stress index − mean).
b is the hybrid's sensitivity *relative to the average hybrid*: 0 = average,
positive = holds up better under stress, negative = drops more. Using the
deviation from the environment mean removes the environment effect, which
matters because hybrids were tested in different sets of environments. The
absolute slope (`abs_slope`) adds the common slope of environment means on
stress: −1.00 Mg/ha per unit of stress index. Adjusted mean yield = grand
mean + a (yield at average stress). Hybrids need ≥ 8 environments spanning
≥ 1 unit of stress: 4,512 of 5,887 hybrids qualify.

**D-602 (2026-12-15) — Resilience score = average of z(adjusted mean) and z(shrunk slope).**
Equal weight on yield and stability. Quadrants split at the medians of
both. The two components are uncorrelated after shrinkage (r = 0.01), so the
score is not just yield in disguise.

**D-603 (2026-12-15) — Slopes are shrunk by their precision before ranking.**
Raw slopes (SD 0.77) are mostly sampling noise: the estimated true-slope
variance is 0.11 (SD 0.33), against a mean squared standard error ≈ 0.49.
Without shrinkage the top ranks went to hybrids seen in only 8 environments
with standard errors of 1–2 Mg/ha. Empirical-Bayes shrinkage multiplies each
slope by τ²/(τ² + se²). Raw slopes are kept as `fw_slope_raw`.

**D-604 (2026-12-15) — Stability scan: mixed-model (EMMAX-style) single-SNP test.**
Trait = raw FW slope. A plain regression with 5 PCs was badly inflated
(genomic control λ = 7.6, hundreds of "hits"): related hybrids share testers
and were tested in the same environments. The scan therefore uses a
kinship random effect (VanRaden G) with REML variance ratio plus 3 PCs:
λ = 0.89, no inflation. SNP heritability of the slope is 0.24.
**No SNP passes Bonferroni** (p < 2.2 × 10⁻⁵ for 2,243 SNPs); the smallest
p is 6.7 × 10⁻⁴. Stability looks polygenic at this marker density (see Q-3).
The top 10 independent peaks (≥ 1 Mb apart) are reported as *suggestive* only.

**D-605 (2026-12-15) — Candidate genes from MaizeGDB B73 v5, ±250 kb.**
Gene models (`Zm-B73-REFERENCE-NAM-5.0-GMs-GOTerms.csv.gz`, annotation
Zm00001eb.1) match the genotype coordinates (D-301), so no liftover is
needed. `download.maizegdb.org` was added to the cloud environment's allowed
hosts. ±250 kb is roughly the scale of linkage disequilibrium decay in
temperate maize. 140 genes fall in the windows; with no significant
peak, these are leads for curiosity, not findings.

| Peak SNP | p | Nearest named gene (v5) | Genes within ±250 kb |
|---|---|---|---|
| S7_141756990 | 6.7e-04 | bhlh136 (Zm00001eb317460, 43 kb) | 13 |
| S5_210261934 | 9.4e-04 | Zm00001d017821 (Zm00001eb252540, 88 kb) | 20 |
| S9_27837811 | 1.4e-03 | acb2 (Zm00001eb378890, 0 kb) | 14 |
| S3_38037412 | 1.6e-03 | pzb21 (Zm00001eb127970, 36 kb) | 8 |
| S6_68175871 | 1.9e-03 | NP_001151357.1 (Zm00001eb268970, 17 kb) | 10 |
| S4_178069434 | 2.0e-03 | pcna2 (Zm00001eb192050, 38 kb) | 18 |
| S9_146916548 | 2.1e-03 | gpm1 (Zm00001eb398020, 0 kb) | 14 |
| S5_162295166 | 2.7e-03 | arid6 (Zm00001eb240740, 92 kb) | 9 |
| S6_171701195 | 3.8e-03 | rlk10 (Zm00001eb293660, 0 kb) | 26 |
| S3_171380890 | 3.8e-03 | xat8 (Zm00001eb144500, 0 kb) | 8 |

## Phase 7: County crop-risk projections

Run: `rr-run --crop corn --step risk` (`src/resilient_roots/risk/county.py`,
≈ 1.5 min). Outputs in `data/processed/corn/risk/`:
`county_annual_stress.parquet` (county × model × scenario × year),
`county_risk.parquet` (county × scenario × period), `county_hybrid_yield.parquet`,
`risk_report.json`, `crop_risk_map.png` (copy in `docs/figures/`).

**D-701 (2026-12-15) — Periods and baseline.**
Baseline 1991–2020, mid-century 2036–2065, late century 2070–2099
(`config/settings.yaml`). LOCA2 "historical" ends in 2014, so the baseline is
historical 1991–2014 plus the scenario's own 2015–2020. Each year is scored
separately and then averaged, because hot days respond non-linearly to
temperature.

**D-702 (2026-12-15) — Six climate models.**
CanESM5 has no monthly precipitation on the LOCA2 server (D-111), so it can't
give a drought term and is skipped. Period values are the median across the
remaining six models; the model minimum and maximum are kept for intervals.

**D-703 (2026-12-15) — Same stress index as the trials; no extrapolation.**
County features come from `portable_features_array()`, the vectorised form of
the Phase 4 function (a test checks they agree exactly), with the trials'
z-score scaling and the flowering-date latitude fit (clipped to the trial
range of flowering dates). A county-period is projected only if its three
index features and the index itself are inside the range seen across the 258
trial environments; otherwise it is flagged (`in_trial_range = False`,
`out_of_range_features`). In range: 90% of counties at baseline, 89% at
SSP2-4.5 mid-century, 61% at SSP5-8.5 late century. Out-of-range counties are
mostly the arid West (water deficit beyond any trial), which grows little
corn, and, by late century, the hottest southern counties.

**D-704 (2026-12-15) — Hybrid yields from Finlay–Wilkinson lines, not Model C.**
Projected yield for hybrid i = grand mean + aᵢ + (common slope + bᵢ) ×
(county stress − trial mean stress), using Phase 6's shrunk slopes. This is
the roadmap's "yield under projected stress" with exactly one climate input,
the range-checked index. Model C (Phase 5) was not used here because its
environment-mean part explains only 23% of environment variation and its
five correlated covariates have unstable signs (e.g. a positive tmax and a
negative GDD coefficient) that would be pushed beyond the data in a warmer
climate. Shown per county: the 5 most and 5 least resilient hybrids among
those tested in ≥ 12 environments, plus the average hybrid. Interval =
10th–90th percentile over all model-years in the period (the range of
"ordinary bad" to "ordinary good" years); it does not include uncertainty in
the slopes themselves.

**D-705 (2026-12-15) — Crop-risk score = corn production at risk, ranked 0–100.**
Yield change of the average hybrid = common slope (−1.00 Mg/ha per unit) ×
change in stress vs the county's own baseline ÷ trial grand mean (9.7 Mg/ha).
Using the change from the county's own LOCA2 baseline cancels most of the
bias between LOCA2 and the NASA POWER weather the trials used. Bushels at risk
= harvested acres × county yield × projected loss. Score = percentile rank of
bushels at risk among projected counties, per scenario and period; in-range
counties without corn score 0, out-of-range counties have no score. The
yield change itself (`yield_change_pct_avg_hybrid`, with model low/high) is
kept so the app can show intensity without the acreage weighting.

**D-706 (2026-12-15) — Corn footprint.**
Mean NASS survey harvested acres and yield 2018–2025; where the survey has no
county estimate (e.g. New Jersey, D-113), the latest Census of Agriculture
(2022, else 2017).

**D-707 (2026-12-15) — Result.**
Median change in stress for corn counties: +0.57 (SSP2-4.5 mid-century),
+0.90 (SSP2-4.5 late), +0.76 (SSP5-8.5 mid), +1.91 (SSP5-8.5 late). For the
average hybrid that is a production-weighted loss of about 6%, 10%, 9% and
23% (within the projected counties), the same order as published estimates
for US corn under warming. Under SSP2-4.5 mid-century the most resilient
hybrids are projected at a median 10.9 Mg/ha across counties, the least
resilient at 6.9. The highest scores sit in the western Corn Belt and
northern Plains (South Dakota, North Dakota, Nebraska, western Iowa), where
large corn acreage meets the largest stress increase. Caveats: all counties
are scored as rain-fed (D-405), so irrigated Nebraska/Kansas acreage is
over-exposed; management, CO₂ fertilisation and adaptation (planting dates,
new hybrids) are not modelled. *Superseded for the headline by Phase 14
(D-1408): technology trend + farm-yield weather model.*

## Phase 8: Food insecurity overlay

Run: `rr-run --crop corn --step overlay` (`src/resilient_roots/risk/overlay.py`).
Outputs in `data/processed/corn/overlay/`: `county_overlay.parquet`,
`top_overlap_counties.csv`, `overlay_report.json`, `overlap_map.png`
(copy in `docs/figures/phase8_overlap_map.png`).

**D-801 (2026-12-15) — Latest CHR release only, joined by 5-digit FIPS.**
2025 release (Map the Meal Gap 2022 data), per D-107. All 3,109 CONUS
counties in the risk table have a rate (Connecticut's planning-region rows are
in the 2025 release). County population = food-insecure count ÷ rate.

**D-802 (2026-12-15) — Overlap score = √(crop-risk percentile × food-insecurity percentile).**
A geometric mean on a 0–100 scale: 95 and 95 give 95, 95 and 5 give 22, so a
county scores high only when both are high. Computed per scenario and period
for counties that have a crop-risk score. A 3 × 3 bivariate class (tertiles
among corn-growing counties) drives the map. Interpretation: places where the
local farm economy is exposed to climate stress on corn *and* many households
already struggle to afford food. It is not a claim that local corn feeds local
residents; most field corn goes to feed, ethanol and export.

**D-803 (2026-12-15) — Sanity checks on every county.**
Flags: estimated population < 5,000 (rate is noisy); acres only from the
Census of Agriculture; projected loss < 2% (high score driven by acreage
alone); climate models disagree on the change by more than twice its size;
corn on < 2% of land. Among the top 25 (SSP2-4.5 mid-century): 2 small
populations (Tensas LA, Corson SD), 4 wide model spreads, none of the other
flags. Crop risk and food insecurity are negatively correlated across all
counties (r = −0.29): the big corn counties of the upper Midwest have low food
insecurity, so the overlap picks out the exceptions.

**D-804 (2026-12-15) — Result: the Mississippi Delta stands out.**
The top overlap counties are almost all in the lower Mississippi Valley
(Delta counties of Mississippi, Louisiana, Arkansas and the Missouri
Bootheel), where heavy corn acreage, a 6–8% projected loss for the average
hybrid and food-insecurity rates of 19–25% coincide. Outside the Delta:
Union KY, Robeson NC, and two reservation counties, Thurston NE and Corson SD.

| # | County | Overlap | Crop risk | Food insecurity | Yield change | Flags |
|---|---|---|---|---|---|---|
| 1 | Washington, MS | 91 | 84 | 22% | -7.5% | — |
| 2 | Madison, LA | 89 | 81 | 22% | -6.7% | wide model spread |
| 3 | Leflore, MS | 89 | 84 | 21% | -7.4% | — |
| 4 | Morehouse, LA | 88 | 85 | 19% | -7.9% | — |
| 5 | Franklin, LA | 88 | 88 | 19% | -7.3% | — |
| 6 | Tensas, LA | 88 | 80 | 21% | -6.9% | small population |
| 7 | Union, KY | 87 | 86 | 19% | -6.5% | — |
| 8 | East Carroll, LA | 87 | 76 | 23% | -6.7% | wide model spread |
| 9 | Lee, AR | 87 | 78 | 21% | -7.7% | — |
| 10 | Sunflower, MS | 87 | 81 | 20% | -7.6% | — |
| 11 | Yazoo, MS | 86 | 76 | 22% | -7.3% | — |
| 12 | Mississippi, MO | 86 | 78 | 20% | -7.1% | — |
| 13 | Thurston, NE | 86 | 90 | 18% | -7.7% | — |
| 14 | Phillips, AR | 86 | 75 | 22% | -7.1% | — |
| 15 | Stoddard, MO | 85 | 87 | 18% | -8.4% | — |

**D-805 (2026-12-15) — Food access: USDA Food Access Research Atlas 2019.**
Rahul chose to replace a full NJ pantry list with a nationwide food-access
measure. Source: the USDA ERS Food Access Research Atlas, 2019 Large Retailer
Access Map (supermarkets, supercenters and large grocery stores; 2010 census
tracts), downloaded from www.ers.usda.gov (`rr-fetch --source food-access`,
module `data/food_access.py`). Headline county measure: the share of residents
who have low incomes *and* live more than 1 mile (urban tracts) or 10 miles
(rural tracts) from such a store in a straight line (`LALOWI1_10` summed over
tracts ÷ 2010 population). We also keep the share of people living in
"low income, low access" tracts (`LILATracts_1And10`). Tracts whose 2010
county code is not a TIGER 2023 county (Connecticut's old counties, now
planning regions) are placed in the county nearest their 2010 internal point;
all 72,531 tracts are placed and 3,144 counties covered.
*Why not the newer 2025 SNAP-authorized Retailer Access Map (released July
2026)?* It counts distance to any SNAP-authorized store, convenience and dollar
stores included, which says little about access to a full grocery. Also, its
tract low-income counts add up to 71% of all US residents (235 of 331 million),
far above the roughly one-third in the 2019 file, so its low-income low-access
counts do not look usable yet. Revisit when ERS revises it.

**D-806 (2026-12-15) — Food access is context, not part of the overlap score.**
The overlap score stays crop risk × food insecurity (D-802), so the Phase 8
ranking is unchanged. Food access is shown next to it (map layer, county
panel, reports, NJ table). It does agree with the ranking: in the 25 top overlap
counties the median share of low-income, low-access residents is 17%, against
7% for all counties. Across counties it correlates only weakly with food
insecurity (r = 0.21), so it adds information rather than repeating it.

## Phase 9: New Jersey local layer

Run: `rr-run --crop corn --step nj` (`src/resilient_roots/nj/layer.py`).
Outputs in `data/processed/corn/nj/`: `nj_counties.parquet` (headline scenario,
with notes), `nj_counties_all_scenarios.parquet`, `nj_county_notes.csv`,
`nj_food_sites_verified.csv`, `nj_report.json`, `nj_map.png`
(copy in `docs/figures/phase9_nj_map.png`).

**D-901 (2026-12-15) — NJ corn comes from the Census of Agriculture.**
NASS has no NJ county survey estimates after 2016 (D-113), so all 17 corn
counties use 2022 (else 2017) census acres: 64,175 acres of grain corn in
total, led by Salem (16,141), Warren (13,688) and Hunterdon (6,478). Essex,
Hudson, Passaic and Union report none. NJ is inside the trial climate range
in every scenario and period, so every county is projected.

**D-902 (2026-12-15) — Plain-language notes are generated, not hand-written.**
`county_note()` writes three or four short sentences per county from the
table (corn acres and land share, projected yield change with the
climate-model range, food-insecurity rate vs the NJ median, and a warning when
the climate is outside the trial range). Generated text keeps the notes in
step with the numbers when the pipeline is rerun; Phase 10 reuses it.

**D-903 (2026-12-15) — Food-network points: only verified rows are mapped.**
Pantry access is computed as the share of residents (and estimated
food-insecure residents, tract population × county rate) whose 2020 census
tract centre of population (`CenPop2020_Mean_TR34`, 2,181 tracts) is more
than 2 miles in a straight line from the nearest verified site. This is the
same idea as the roadmap's "Pop Around a Point" step, done with tract
population centres so it needs no extra service. It runs automatically once
`data/manual/nj_food_network.csv` has verified rows with coordinates.
**Status: not yet computed.** The six seed rows have no verified address, and
an automated pull from OpenStreetMap (Overpass API) failed: the cloud
network's egress resets connections to overpass-api.de even after the host
was allowed. See Q-4.
**Update (D-905).** The list now has 20 verified sites; access is still
not reported, for the reason given there.

**D-905 (2026-12-15) — 20 pantry sites loaded; no "far from a pantry" numbers yet.**
Rahul exported the Community FoodBank of NJ "Find Food" locator around Short
Hills as a PDF: 20 partner pantries and meal programs in Essex and Union
counties (the export stops at the nearest results). Addresses were geocoded
with the Census geocoder (19 of 20); one (Oheb Shalom, 170 Scotland Rd) did not
match and was placed from TIGER 2023 address ranges. Every row cites the
locator and the export date. Pulling the full list from cfbnj.org directly was
not possible: the site refuses automated requests. Because the list covers only
part of two counties, the "residents more than 2 miles from a pantry" figure
would count missing pantries as gaps (it showed 100% for most counties). So it
is only computed for counties listed in
`new_jersey.pantry_list_complete_counties` in config/settings.yaml, which is
empty for now. Reports list only the pantries inside the county, labelled as a
partial list. Statewide, the USDA food-access measure (D-805) takes its place.


**D-904 (2026-12-15) — Result.**
NJ's projected corn loss is modest: −3.7% to −6.5% for the average hybrid at
SSP2-4.5 mid-century (median −4.5%), smaller than the Corn Belt because NJ
summers are wetter. The overlap is highest in the southwest: Salem and
Cumberland combine NJ's largest corn acreage with food-insecurity rates
of 12–13%.

| County | Corn acres | Stress change | Avg-hybrid yield change | Food insecurity | Crop risk | Overlap |
|---|---|---|---|---|---|---|
| Salem | 16,141 | +0.55 | -5.7% | 12% | 53 | 38 |
| Cumberland | 4,580 | +0.45 | -4.7% | 13% | 33 | 36 |
| Atlantic | 633 | +0.43 | -4.4% | 12% | 16 | 21 |
| Warren | 13,688 | +0.41 | -4.2% | 10% | 47 | 19 |
| Cape May | 194 | +0.39 | -4.1% | 12% | 8 | 14 |
| Gloucester | 5,072 | +0.63 | -6.5% | 9% | 43 | 14 |
| Mercer | 1,899 | +0.50 | -5.2% | 10% | 23 | 14 |
| Camden | 186 | +0.57 | -5.9% | 11% | 8 | 12 |
| Middlesex | 1,428 | +0.53 | -5.4% | 9% | 19 | 11 |
| Ocean | 125 | +0.40 | -4.1% | 11% | 7 | 10 |
| Sussex | 4,788 | +0.37 | -3.8% | 8% | 33 | 10 |
| Monmouth | 2,539 | +0.44 | -4.5% | 8% | 26 | 9 |
| Burlington | 5,336 | +0.49 | -5.1% | 8% | 35 | 8 |
| Hunterdon | 6,478 | +0.46 | -4.8% | 7% | 38 | 4 |
| Somerset | 854 | +0.57 | -5.8% | 7% | 16 | 4 |
| Morris | 198 | +0.41 | -4.3% | 8% | 9 | 4 |
| Bergen | 36 | +0.40 | -4.1% | 9% | 0 | 1 |
| Essex | 0 | +0.43 | -4.5% | 12% | 0 | 0 |
| Hudson | 0 | +0.44 | -4.5% | 13% | 0 | 0 |
| Passaic | 0 | +0.36 | -3.7% | 12% | 0 | 0 |
| Union | 0 | +0.46 | -4.7% | 9% | 0 | 0 |

## Phase 10: Plain-English county reports

Run: `rr-run --crop corn --step reports` (`src/resilient_roots/reports/`,
≈ 15 s for all 3,109 CONUS counties). Output: one self-contained HTML page per
county in `data/processed/corn/reports/<fips>.html` plus `index.html`. PDF:
`python -m resilient_roots.reports.pdf <fips> ...` prints chosen pages to
Letter-size PDF with headless Chromium (Playwright for Node).

**D-1001 (2026-12-15) — One template, five blocks.**
`templates/county.html.j2`: (1) a one-sentence summary and three numbers
(corn acres, mid-century yield change, food-insecurity rate); (2) "How the
risk grows over time", a bar chart of the typical variety's yield change for
2050/2085 × moderate/high emissions with the climate-model range;
(3) "Which corn varieties hold up best", the three most resilient, a typical
variety and the two least resilient with typical and bad/good-year yields;
(4) food insecurity and where to get help; (5) "What to keep in mind". Inline
CSS and SVG only, so a page works offline, on a phone, and prints to one page.

**D-1002 (2026-12-15) — Writing rules.**
No technical terms on the page: "typical variety" not "average hybrid",
"bad year – good year" not "10th–90th percentile", "moderate / high emissions"
not "SSP2-4.5 / SSP5-8.5", tons per hectare without abbreviations. Sentences
are short and the summary sentence uses three plain levels (small < 4%,
moderate 4–8%, large > 8% loss). Technical names stay in the footer for
readers who want to trace them. The hybrids are labelled as experimental test
crosses, not seed for sale.

**D-1003 (2026-12-15) — Caveats are chosen per county.**
Always: estimates not forecasts; losses may be too high (D-1306); rain-fed assumption; no farmer adaptation;
food-insecurity data year. Added when they apply: census-only acreage, fewer
than 5,000 residents, wide climate-model disagreement, climate outside the
trial range (then no yield numbers are shown at all).

**D-1004 (2026-12-15) — Pantries: verified NJ sites only; elsewhere a pointer.**
NJ pages list the five nearest verified sites from
`data/manual/nj_food_network.csv` once that file has verified rows (Q-4).
Every other page points to Feeding America's food bank finder and 211 rather
than listing unverified locations.

**Open task (roadmap):** have someone outside STEM read one report and say
what is confusing. Suggested pages: Salem County NJ (`34033.html`) and
Washington County MS (`28151.html`).

## Phase 11: Precompute for the app

Run: `rr-run --crop corn --step export` (`src/resilient_roots/export/static.py`,
≈ 15 s). Writes `app/public/data/` and copies the county reports to
`app/public/reports/`.

**D-1101 (2026-12-15) — App data is committed; analysis data is not.**
D-002 keeps raw and processed data out of git. The app's static files are the
exception: they are small, derived, and needed for a deploy that cannot run
the Python pipeline. Total: counties GeoJSON 2.0 MB (≈ 0.6 MB gzipped, which
static hosts serve automatically), hybrid rankings 0.37 MB, Manhattan data
0.07 MB, NJ 0.01 MB, 3,109 per-county detail files 9.3 MB total (≈ 3 KB each,
loaded one at a time when a county is clicked), reports 21 MB of HTML
(≈ 7 KB each, fetched one at a time).

**D-1102 (2026-12-15) — Geometry: CONUS only, simplified 1.5 km, 4 decimals.**
Polygons are simplified in EPSG:5070 (metres) with topology preserved, then
written in WGS84 with coordinates rounded to 4 decimals (≈ 10 m). Alaska,
Hawaii and the territories are left out because LOCA2 covers CONUS only.
Properties use short keys to keep the file small: `id`, `n` (name), `s`
(state), `fi` (food-insecurity rate), `ac` (corn acres) and, per scenario/
period key `m50`, `m85`, `h50`, `h85` (moderate/high emissions × 2050/2085):
`r…` crop-risk score, `o…` overlap score, `y…` yield change %, `i…` inside
trial range (1/0).

**D-1103 (2026-12-15) — Per-county detail is split into one file per county.**
`county/<fips>.json` holds the trend for the four scenario/period cells
(stress, change, yield change with model range, risk, overlap, heat days,
water deficit) and the 11 projected hybrids per cell. Splitting keeps the
first page load to the GeoJSON alone.

**D-1104 (2026-12-15) — Hybrid explorer and genome view data.**
`hybrids.json` lists the 4,512 ranked hybrids (tester, environments, adjusted
mean, shrunk slope, score, rank, quadrant) as rows plus column names.
`manhattan.json` holds all 2,243 SNPs (chromosome, position, −log10 p, effect),
the Bonferroni line, λ, slope heritability, and the 10 suggestive peaks with up
to 15 nearest B73 v5 genes each.

## Phase 12: Web app

Code in `app/` (see `app/README.md`). Build: `cd app && npm install && npm run build`.

**D-1201 (2026-12-15) — Next.js static export + deck.gl, no basemap.**
The roadmap's "flashy" option, but exported as a fully static site
(`output: "export"`), so it loads fast, needs no server or login, and can be
hosted anywhere. deck.gl draws the 3D counties (height = crop-risk score,
colour = crop risk, food insecurity or overlap) over state outlines. There is
no Mapbox/MapLibre basemap: it would need a tile service and an API key, and
county shapes plus state lines are enough context for this map. Mostly-ambient
lighting keeps the colour scale readable on extruded columns.

**D-1202 (2026-12-15) — Pages.**
National map with county panel (stress projection with model range, best and
worst hybrids with bad/good-year ranges, report download); New Jersey view
with a local colour scale (6–14%) and county table with the Phase 9 notes;
hybrid explorer (canvas scatter of 4,512 hybrids, search by name or parent,
click for details); genome view (Manhattan plot, click a peak for genes with
MaizeGDB links); story page (outline with placeholders, since the family story
is Rahul's to write); methods and limitations in plain language with the
cross-validation table.

**D-1205 (2026-12-15) — Story page uses Rahul's own text.**
Rewritten from Rahul's own text about Thatha (a plant genetics researcher in
India's Green Revolution in the 1970s), volunteering at a food pantry, and
his dad's remark, lightly edited for the web. College-application material
(courses, faculty, campus) is left out at his request. Nothing about his
family beyond what he wrote is added.

**D-1203 (2026-12-15) — Checked in headless Chromium.**
Desktop (1280 px) and phone (390 px) screenshots of every page with no console
errors. On phones the county panel becomes a bottom sheet and the menu
scrolls sideways.

**D-1206 (2026-12-15) — Vercel settings pinned in `app/vercel.json`.**
Framework `nextjs`, install `npm ci`, build `npm run build`, and
`engines.node >= 20.9` (Next 16's minimum), so Vercel builds the same way
whatever the project's dashboard preset says. Checked with a fresh clone of
main: `npm ci && npm run build` succeeds and writes the static site to `out/`.

**D-1204 (2026-12-15) — Deployment is Rahul's step.**
Deploying to Vercel needs his Vercel account (import the repo, root directory
`app`, no environment variables) and a domain choice. Steps are in
`app/README.md`.

## Phase 13 (extra): Does stress resilience cost yield?

Run: `rr-run --crop corn --step tradeoff` (`src/resilient_roots/analysis/tradeoff.py`,
≈ 1 min). Outputs in `data/processed/corn/discovery/`: `tradeoff_report.json`,
`rg_robustness.csv`, `rg_year_jackknife.csv`, `rg_placebo.csv`,
`hybrid_low_high_means.csv`, `tradeoff.png`, `stability_value.png` (copies in
`docs/figures/phase13_*.png`). Written up in `docs/paper/`.

**D-1301 (2026-12-15) — Question and tests fixed before looking at results.**
Rahul asked for a new result from the project's own data. Three candidate
questions were considered: (a) do the hybrids that hold up under stress give
up yield, and does stress re-rank hybrids; (b) do counties with larger
projected losses already have worse food access; (c) how strongly yield
responds to the stress index within a site (year to year) rather than across
sites. (a) was chosen as the main question because it links the genetics
(Phases 5–6) to the county projections (Phase 7) and has a clear statistical
test; (b) and (c) are reported as side checks whatever they show. The tests,
splits and thresholds below were written into the module before the main
result was read; none were changed afterwards except adding the within-year
placebo (D-1303), which was added because the odd/even-year placebo showed
that year structure alone lowers r_g.

**D-1302 (2026-12-15) — Genetic correlation between low- and high-stress environments.**
Yield is the hybrid's deviation from the environment mean (as in Phase 6).
Environments are split at the median stress index (129 / 129). For hybrids
with ≥ 4 environments in each half (3,144 hybrids),
r_g = r(mean low, mean high) / √(rel_low · rel_high), where each reliability
is the Spearman–Brown-corrected correlation between two random halves of the
hybrid's environments in that class (Falconer 1952; Burdon 1977 type-B
correlation). 95% interval: 500 bootstrap resamples of hybrids. A simulation
test checks that the estimator recovers a known r_g (tests/test_tradeoff.py).

**D-1303 (2026-12-15) — Placebos.**
200 random 50/50 environment splits give r_g centred on 1.00 (95% range
0.96–1.04), so the estimator is unbiased when the split means nothing.
A structured split with no stress meaning, odd vs even years, gives
r_g = 0.90 (0.86–0.93), lower than the stress split: putting a hybrid's two
classes in different years (seed lots, tester sets, management) re-ranks
hybrids at least as much as stress does. So the fair comparison for stress is
*within a year*: hybrid-year units with ≥ 2 environments per class
(7,185 units), compared with 100 random within-year splits.

**D-1304 (2026-12-15) — Result: stress re-ranks hybrids only slightly; no meaningful trade-off.**
- r_g (median split) = 0.94 (95% CI 0.91–0.98); within-year 0.95
  (0.91–0.99) against a within-year placebo of 1.02 (0.96–1.07), one-sided
  p = 0.04. Stress does cause some re-ranking, but it is small: hybrid
  rankings under low and high stress are nearly the same.
- Robust across 9 variants (extreme terciles 0.90, rain-fed only 0.97, PC1
  0.97, heat features only 0.93, water deficit only 0.98, low vs high
  environment-mean yield 0.96, ≥ 8 per class 0.96) and a leave-one-year-out
  jackknife (0.94–0.97). Heat splits re-rank more than water-deficit splits.
- Hybrids in the top 10% on one half of their low-stress trials kept 89% of
  their edge under high stress (95% CI 79–101%; 0.89 vs 0.99 Mg/ha on an
  independent low-stress replicate) and sat at the 78th percentile under high
  stress on average.
- Cross-fitted yield level vs stress slope (level from one half of each
  hybrid's environments, slope from the other; 4,268 hybrids; 20 splits):
  r = −0.07 (≈ −0.10 to −0.04). Higher-yielding hybrids lose very slightly
  more under stress; the effect explains < 1% of the variation.

**D-1305 (2026-12-15) — How much is a better stress response worth as the climate warms?**
Reliability-corrected SD of hybrid yield level: 0.77 Mg/ha. SD of true
stress slopes: 0.33 Mg/ha per stress unit from Phase 6's Finlay–Wilkinson
variance (likely an overestimate, because hybrid × year noise is not in the
slope standard errors), or 0.20 implied by the within-year r_g and the
1.26-unit gap between the classes' mean stress. A hybrid 1 SD better in slope
gains SD_b × ΔS against a stress increase ΔS; a hybrid 1 SD better in level
gains 0.77 everywhere. Using the median projected ΔS for corn counties
(D-707), a better stress response is worth 14–24% of a better yield level by
mid-century under moderate emissions, 19–33% under high emissions, 23–39% by
late century (moderate) and 48–83% by late century (high). Break-even needs a
stress increase of 2.3–4.0 units, beyond the median projection in every
scenario. Using the change in stress rather than the absolute county stress
avoids the LOCA2 vs trial-weather level bias (D-705). Note: the Phase 7
"most vs least resilient" panel differs by 2.8 Mg/ha in level and 1.27 in
slope because the resilience score selects partly on slope; that panel
overstates what slope differences are worth for a typical hybrid choice.

**D-1306 (2026-12-15) — Side checks (reported as found).**
(c) Within-site sensitivity. Environment-mean yield on the stress index:
pooled slope −1.01 (SE 0.20, used for projections); with site fixed effects
−0.38 (0.25, p = 0.13); with site and year fixed effects −0.58 (0.25,
p = 0.02); SEs clustered by site. Much of the pooled slope comes from
differences between sites (soils, management, latitude), so the Phase 7 loss
figures should be read as an upper-middle estimate: with the within-site
slopes they would be roughly 40–60% as large. Not changed in the pipeline;
flagged as a limitation, in the paper's abstract and conclusion, and as an
"always" caveat on every county report (D-1003).
(b) Exposure vs food access. Across corn counties, larger projected loss goes
with a higher share of low-income, low-access residents nationally (Spearman
0.27 at SSP2-4.5 mid-century, p < 10⁻³⁰), but within states the correlation
is only 0.07 (and −0.005 at SSP5-8.5 late century). It is a between-region
pattern (rural Plains counties are both far from supermarkets and in the
fastest-warming corn areas), not evidence that, within a state, the most
exposed counties have worse access. Food insecurity itself is not
consistently related to projected loss (Spearman −0.16 to 0.20 by scenario).
Not presented as a finding.

## Phase 14 (extra): Technology trend and farm-yield weather model

Asked for on 2026-12-17: climate is not the only thing that moves yields. Seed,
equipment and methods improve every year, so projections should be "trend +
climate". Rahul asked for a line of best fit for the technology gain, first
differencing (year-to-year yield changes against year-to-year weather changes,
so weather and the trend don't get mixed up), and daily maximum temperature,
planting dates, pests and soils as factors.

Run: `rr-fetch --source nclimgrid`, `rr-fetch --source nass-progress --crop corn`
(once), then `rr-run --crop corn --step trend` (≈ 3.5 min; `src/resilient_roots/risk/trend.py`)
before `--step risk`. Outputs in `data/processed/corn/trend/`:
`county_year_weather.parquet`, `county_trend.parquet`, `county_climate_effect.parquet`
(and `_by_model`), `trend_report.json`, `national_trend.png` (copy in
`docs/figures/phase14_national_trend.png`).

**D-1401 (2026-12-17) — Observed county weather: NOAA nClimGrid-Daily.**
A yield-vs-weather model needs the weather each county actually had in each
year. LOCA2 runs don't line up with real years. NOAA's nClimGrid-Daily (5 km
gridded station data) is published already averaged to counties (EpiNOAA
v1.0.0, one parquet per month, AWS open-data bucket `noaa-nclimgrid-daily-pds`,
no key). We pulled 1999-12 to 2025-12: 30.6 M county-days, 3,107 counties
(`src/resilient_roots/data/nclimgrid.py`). Season = 1 Apr–30 Sep (leap days
dropped). Features per county-year:
* `gdd`: degree-days 10–29 °C; `edd`: degree-days above 29 °C ("extreme heat").
  Both come from daily max and min temperature by the single-sine method.
  The 29 °C threshold follows Schlenker & Roberts (2009, PNAS) for corn. This is how daily
  maximum temperature enters: a day at 35 °C max adds far more than one at 30 °C.
* `prcp`, `prcp2`: season rain (mm) and its square (too little and too much both hurt).
* `winter_tmin`: Dec–Feb mean daily minimum, the pest proxy (D-1405).
* `plant50_doy`: the state's median planting date (D-1404).
* `hot_days35`: days with max ≥ 35 °C (reported only).

**D-1402 (2026-12-17) — First-difference model (the weather effects).**
Δ log yieldₜ = g + Σ βₖ Δ featureₖ,ₜ for consecutive NASS *survey* years in
each county (2000–2025). Weights are harvested acres (geometric mean of the two
years). SEs are clustered by year, because one year's weather hits many counties.
Differencing drops everything fixed about a county (soil, irrigation share,
typical management), and a steady technology gain becomes the constant g. So
the β's can't absorb the trend. 29,268 county-year changes, 1,894 counties, R² 0.32.
Effects per unit (% yield, SE):

| factor | FD (used) | FD without planting date | levels: county effects + state trends |
|---|---|---|---|
| extreme heat, per degree-day > 29 °C | **−0.55 (0.10)** | −0.49 (0.08) | −0.54 (0.13) |
| growing degree-day 10–29 °C | +0.019 (0.011) | +0.015 (0.007) | +0.025 (0.017) |
| rain, per mm (linear; squared term −0.046 per 1000 mm²) | +0.053 (0.026) | +0.054 (0.021) | +0.047 (0.031) |
| winter min temp, per °C (pest proxy) | −0.29 (0.30) | −0.34 (0.30) | −0.12 (0.31) |
| planting date, per day later | −0.01 (0.15) | – | −0.09 (0.15) |

The heat effect matches Schlenker & Roberts (about −0.6% per degree-day) and is
stable over time: −0.56 (2001–2012) vs −0.53 (2013–2025). The levels model
gives the same answer, so differencing isn't changing the story; it just
makes the trend separation explicit. The constant g = +1.3%/yr (SE 0.9) is
the average yearly technology gain in log terms. The bushel trend line
(D-1403) is the one used.

**D-1403 (2026-12-17) — Technology trend: line of best fit per county.**
Each yield is first put back to the county's average weather:
y × exp(−β·(W − county mean W)). Missing features count as average. Then a
straight line, yield = a + b × (year − 2025), is fitted per county with ≥ 10
survey years. NASS survey years plus Census of Agriculture years the survey lacks
are used (NJ: survey to 2016, census 2017 and 2022). Slopes are shrunk toward the acre-weighted state slope
with weight τ²/(τ² + se²), τ² by method of moments within the state.
New Jersey's spread is all noise, so NJ counties take the state slope of 1.67 bu/acre/yr.
Counties without a line use their state's slope through their recent yield (D-706).
1,866 counties have lines; the median slope is +2.2 bu/acre/yr.
Nationally (acre-weighted) the weather-adjusted line climbs **+1.93 bu/acre per
year** (SE 0.14; raw yields +1.96, SE 0.26). That's in line with USDA's long-run
corn trend, and removing weather halves the SE. 2025 trend value: 184 bu/acre.
The trend is linear in bushels, a conservative choice compared with a constant-%
(exponential) trend. It is extrapolated: to 2050 (25 years) and 2085 (60
years). The late-century numbers depend on this heavily.

**D-1404 (2026-12-17) — Planting dates.**
NASS Crop Progress weekly "% planted", by state, 2000–2025 (45 states; NJ from
2014). The date half the crop is planted is found by linear interpolation
(`nass.fetch_progress`, `data/processed/corn/planting_dates.parquet`). With state effects and a
linear trend, a 1 °C warmer April–May (corn-acre-weighted county max temp)
moves planting **2.7 days earlier** (SE 0.4). The trend itself is +0.3
days/yr later. In the projection, Δplanting = −2.65 × Δspring max temp. Planting
date barely matters for yield in the FD model, though (−0.01%/day, SE 0.15).
Wet springs delay planting *and* cut yields, which confounds it. So the
planting effect is about +0.1% at mid-century. In the G2F trials, same-site
earlier planting gives −0.013 Mg/ha per day later (SE 0.017; 214 envs), also
not clear.

**D-1405 (2026-12-17) — Pests and soils.**
*Pests:* no national county pest-damage data exists for 2000–2025, so warmer
winters stand in for pest pressure (better overwintering of insects and
pathogens). The FD coefficient is −0.29%/°C, not statistically different from
0. It adds about −0.6% at mid-century and −1% to −1.7% late century. More GDD
(extra pest generations) is already inside the heat terms. This proxy is weak.
Literature estimates are larger (Deutsch et al. 2018, *Science*: insect losses to
maize rise about 10–25% per °C of warming). They aren't added because they
can't be checked against this data.
*Soils:* county soil is fixed over time, so first differencing removes its
level effect; the county trend intercepts absorb it. SSURGO county soils
aren't reachable from the cloud environment. In 138 non-irrigated G2F
environments with a soil test (32 sites), environment yield ~ year + stress ×
(organic matter, % sand) (z-scored, SEs clustered by site): stress −0.67
Mg/ha per unit (SE 0.25), organic matter +0.65 per SD (0.26), stress ×
organic matter +0.22 (0.43), stress × sand −0.18 (0.36). The signs fit the
idea that organic matter buffers stress and sand worsens it, but neither
interaction is significant, so soils don't change the projection.

**D-1406 (2026-12-17) — Projection: delta method on daily weather.**
For each LOCA2 model (six; CanESM5 skipped as in D-702), scenario and period,
the change in monthly mean max/min temperature (°C) and the ratio of monthly
rain (clipped 0.5–2) are taken relative to 2000–2025 (historical + scenario
2015–2025). The reference years are the same as the observed weather. These
changes are added to each county's *observed daily* 2000–2025 weather, and the
features recomputed. This keeps real day-to-day swings, so extra hot days
come from real heat waves rather than a fitted distribution. Climate effect
= exp(Σ βₖ Δ mean featureₖ) − 1, split into heat, rain, pests-proxy and
planting parts. Median across models, with min and max as the range. Then,
per county:
tech-trend yield(period mid-year) = a + b × (mid-year − 2025);
projected yield = tech-trend yield × (1 + climate effect).
New `county_risk.parquet` columns: `climate_yield_change_pct` (+ `_low/_high`),
`effect_*_pct`, `trend_yield_today_bu`, `trend_slope_bu_per_year`,
`trend_source`, `tech_trend_yield_bu`, `tech_gain_pct`, `projected_yield_bu`
(+ `_low/_high`), `projected_change_vs_today_pct`. The Phase 7 trial-based
numbers are kept as `trial_yield_change_pct` (+ `_low/_high`).

**D-1407 (2026-12-17) — Range check.**
A county-period is projected only if its future mean extreme heat stays at or
below the 99th percentile of county-years in the panel (275 degree-days above 29 °C). In range:
94% of counties at SSP2-4.5 mid-century, 88% late; 91% / 67% under SSP5-8.5.
The hybrid projections keep the trial range check (D-703).

**D-1408 (2026-12-17) — Headline switched to the farm-yield model.**
The app, reports, NJ notes, overlay and crop-risk score now use
`climate_yield_change_pct`. It is estimated from 26 years of real county yields, which
already include irrigation and farmer behaviour, and it carries the
requested factors. Bushels at risk = acres × *tech-trend* yield in that
period × climate loss. So the risk is measured against what farms would
otherwise grow then, not today's yield. The hybrid comparisons and the
Phase 13 trade-off analysis still use the trial model.

**D-1409 (2026-12-17) — Result.**
Corn-production-weighted, counties with corn and in range:

| | climate effect | of which heat | pests proxy | planting | tech gain vs 2025 | net vs 2025 |
|---|---|---|---|---|---|---|
| SSP2-4.5, 2036–2065 | −13.4% | −12.7% | −0.6% | +0.1% | +28.6% | **+11.5%** |
| SSP2-4.5, 2070–2099 | −24.4% | −23.5% | −1.0% | +0.1% | +66.5% | +26.8% |
| SSP5-8.5, 2036–2065 | −20.2% | −19.5% | −0.7% | +0.1% | +28.6% | +2.8% |
| SSP5-8.5, 2070–2099 | −55.5% | −54.7% | −1.7% | +0.1% | +70.8% | −24.0% |

Rain changes add about −0.1%. The farm-yield climate loss is about twice the
trial-based one (−13.4% vs −6.3% at SSP2-4.5 mid-century). Two reasons: degree-days
above 29 °C respond sharply to warming, and the trial index averaged heat with
weaker drought terms. The Phase 13 side check had suggested the trial slope
overstated losses; the farm data says the opposite for heat. So the climate
loss is larger, but technology growth more than offsets it under moderate
emissions; under high emissions, late century, it doesn't.
**Salem County, NJ** (SSP2-4.5 mid-century): the climate loss is now −15% (models
−11% to −22%), up from −5.7% with the trial model. Trend yield 160 bu/acre in 2025 (state
slope +1.67/yr) → 203 with technology alone → **172 bu/acre** with climate
(models 158–181), **+7% vs today**. Highest crop-risk scores moved from the
western Corn Belt / Dakotas (D-707) to central Illinois and eastern Nebraska. That's
where the largest corn production meets the largest rise in extreme heat.
Caveats: farmers may adapt to lasting heat beyond what year-to-year swings
show (e.g. Burke & Emerick 2016 find little long-run adaptation, but it can't
be ruled out); one national heat coefficient is used for every county;
CO₂ fertilisation is not modelled; the trend is assumed to continue linearly.

**D-1410 (2026-12-17) — Factor switches in the app.**
Rahul asked why the losses rose and said the site didn't show the factors
easily, so the app now has on/off switches. `trend.decompose()` stores each
factor's effect (`part_edd_pct`, `part_gdd_pct`, `part_rain_pct`,
`part_pests_proxy_pct`, `part_planting_pct`) as the median across climate
models of its log effect. Those medians don't quite add up to the median total
(median gap 0.2 points, at most about 2.5), so the gap is shared out in
proportion to each part's size. The parts then multiply back exactly to
`climate_yield_change_pct`. The export adds codes `fe fg fr fl fp` (parts),
`ft` (technology gain vs 2025) and `fo` (old trial-model change), plus `j`
(trial range flag), per scenario. The app multiplies (1 + part) over the factors
that are switched on. The map's new default layer, "Yield change", colours
counties −40% to +40% vs today. Counties with no trend line are left grey while
the trend is on. Soils appear as a disabled switch (no clear effect, D-1405).
Why the losses rose (Salem, SSP2-4.5 mid-century): about +36 degree-days above
29 °C give −18%, the longer warm season gives +4%, and rain, pests and planting
together are under 1%, for a net −15%. The trial index's −6% came from monthly
averages blended with a dryness term that barely moves.

**D-1411 (2026-12-17) — Graphics show every factor, not heat alone.**
Rahul's point: charts that show only the climate loss make the damage look worse than it is.
The county reports now lead with the net change versus today. Their main chart has one bar per factor
(better farming, extreme heat, warmer season, rain, planting, pests; soils listed as "no clear effect"),
all on one scale, plus the net, and a table gives the same for the four scenario-periods.
New figures: `risk/factor_breakdown.png` (`docs/figures/phase14_factor_breakdown.png`;
production-weighted factor effects for four scenarios) and `risk/net_change_map.png`
(`phase14_net_change_map.png`). The NJ map's second panel is now the net change. In the app,
the county panel's headline and period chart show the net change, and the NJ table lists net first.
The paper's Table 2 and Figures 5–6 are updated. The crop-risk score is unchanged: it still
measures bushels lost to climate, a risk measure.

**D-1412 (2026-12-17) — No falling technology trend.**
90 counties (mostly Montana and Colorado, where the state slopes are −1.0 and −0.5 bu/acre/yr)
had a falling weather-adjusted yield line. That most likely reflects shrinking irrigated acreage,
not technology going backwards, and extrapolating it painted those counties as large losers.
Projected slopes are floored at 0 (`trend_slope_fitted` keeps the raw value). The headline
technology gain becomes +29.0% (was +28.6%) and the net +11.9% (was +11.5%) at SSP2-4.5 mid-century.
Salem is unchanged.

## Open questions

- **Q-1:** Map the Meal Gap terms of use: can the county file be committed, or
  must it stay local? (Default until answered: keep it local.)
- **Q-2:** Which G2F seasons to include. Answered by D-207: all of 2014–2024.
- **Q-3:** The competition genotypes are hybrid-level and pre-filtered to
  2,425 SNPs. That is enough for GBLUP (Phase 5), but thin for the Phase 6
  stability GWAS. Default: use them for v1; pull the full G2F inbred GBS
  release later if the Manhattan plot is too sparse. Update (D-604): no
  significant peak at 2,243 SNPs, so a denser panel is the next step for
  the genome view.
- **Q-4:** NJ food bank and pantry locations (D-903). Partly answered
  (D-905): 20 sites in Essex and Union from Rahul's locator export. Rahul then
  chose the USDA Food Access Research Atlas as the statewide food-access layer
  (D-805), so a complete pantry list is no longer needed. More exports can be
  added to `data/manual/nj_food_network.csv` at any time.
