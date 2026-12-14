# Resilient Roots

Which corn hybrids hold up under heat and drought, which counties' corn is most
at risk as the climate shifts, and where that risk overlaps with food
insecurity, with a close-up on New Jersey's food network.

The full build plan has 12 phases (setup → data → genomic prediction →
resilience scores → county risk → food insecurity overlay → NJ layer →
plain-English county reports → web app). Decisions are logged in
[`docs/methods.md`](docs/methods.md).

## Layout

```
config/          crops.yaml (crop is a parameter), settings.yaml
data/raw/        downloads (git-ignored, logged in MANIFEST.jsonl)
data/processed/  pipeline outputs (git-ignored)
data/manual/     hand-collected inputs (committed)
docs/            methods.md decision log, data_sources.md
notebooks/       exploration
src/resilient_roots/   the pipeline package
app/             web app (Phase 12)
r/               optional R setup for genomic prediction cross-checks
tests/
```

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[climate,dev]"
pytest
```

or `conda env create -f environment.yml`. Optional R packages:
`Rscript r/install_packages.R`.

## Getting the data

See [`docs/data_sources.md`](docs/data_sources.md). In short:

```bash
export NASS_API_KEY=...          # free key from USDA NASS
rr-fetch --source all --crop corn
```

Map the Meal Gap county data needs a request form and NJ pantry locations are
collected by hand; both go in `data/manual/`.
