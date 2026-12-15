# Data sources (Phase 1)

| Source | What we use | Access | How to get it |
|---|---|---|---|
| Genomes to Fields GxE Prediction Competition 2025 (CyVerse), DOI [10.25739/78mn-4394](https://doi.org/10.25739/78mn-4394) | Hybrid yield and flowering, inbred genotypes (VCF), weather, soil, EC covariates, site metadata | Open | `rr-fetch --source g2f --crop corn` |
| USDA NASS Quick Stats | County corn grain yield, harvested acres, production | Free API key | Get a key at <https://quickstats.nass.usda.gov/api>, `export NASS_API_KEY=...`, then `rr-fetch --source nass --crop corn` |
| CMIP6-LOCA2 monthly, UC San Diego open server (<https://cirrus.ucsd.edu/~pierce/LOCA2/>), aggregated to counties by us (D-111) | Monthly tasmax, tasmin, precipitation per county, 7 models (CanESM5 without precipitation), SSP2-4.5/5-8.5, 1950–2100 | Open | `rr-fetch --source loca2` (default; ~50 GB streamed through the cloud machine and deleted as it goes, ~1.5 h, needs `--source tiger` first) |
| Alternative: USGS CMIP6-LOCA2 county summaries, DOI [10.5066/P1N9IRWC](https://doi.org/10.5066/P1N9IRWC) | County temperature and precipitation projections, threshold metrics, water balance | Free ScienceBase sign-in (`SCIENCEBASE_TOKEN`, see D-110); hosts `www.sciencebase.gov`, `api.sciencebase.gov` | `rr-fetch --source loca2 --dry-run` first (~7.4 GB), then without `--dry-run` |
| Census cartographic boundary files (2023, 1:500k) | County polygons and FIPS codes | Open | `rr-fetch --source tiger` (also writes `data/processed/counties.parquet` and `.gpkg`) |
| County Health Rankings & Roadmaps, measure v139 (Map the Meal Gap county rate), releases 2019–2025 | County food insecurity rate and count | Open | `rr-fetch --source food-insecurity` (writes `data/processed/food_insecurity.parquet`). The full Feeding America MMG workbook is optional; see D-107. |
| NJ food banks and pantries | Locations for the NJ layer | Hand-collected | Fill `data/manual/nj_food_network.csv`; check with `rr-fetch --source manual-check` |

## Running everything

```bash
pip install -e ".[climate,dev]"      # or: conda env create -f environment.yml
export NASS_API_KEY=...              # only needed for NASS
rr-fetch --source all --crop corn
```

Each source is independent: a failure in one is reported and the others still
run. Every file is logged to `data/raw/MANIFEST.jsonl`.
