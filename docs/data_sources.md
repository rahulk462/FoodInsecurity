# Data sources (Phase 1)

| Source | What we use | Access | How to get it |
|---|---|---|---|
| Genomes to Fields GxE Prediction Competition 2025 (CyVerse), DOI [10.25739/78mn-4394](https://doi.org/10.25739/78mn-4394) | Hybrid yield and flowering, inbred genotypes (VCF), weather, soil, EC covariates, site metadata | Open | `rr-fetch --source g2f --crop corn` |
| USDA NASS Quick Stats | County corn grain yield, harvested acres, production | Free API key | Get a key at <https://quickstats.nass.usda.gov/api>, `export NASS_API_KEY=...`, then `rr-fetch --source nass --crop corn` |
| USGS CMIP6-LOCA2 county summaries, DOI [10.5066/P1N9IRWC](https://doi.org/10.5066/P1N9IRWC) | County temperature and precipitation projections, threshold metrics, water balance | Open | `rr-fetch --source loca2 --dry-run` first (files are large), then without `--dry-run` |
| Census cartographic boundary files (2023, 1:500k) | County polygons and FIPS codes | Open | `rr-fetch --source tiger` (also writes `data/processed/counties.parquet` and `.gpkg`) |
| Feeding America Map the Meal Gap | County food insecurity rate and count | Request form | Request at <https://www.feedingamerica.org/research/map-the-meal-gap/by-county>, save the workbook in `data/manual/feeding_america/`. Fallback: County Health Rankings national CSV republishes the MMG county rate. |
| NJ food banks and pantries | Locations for the NJ layer | Hand-collected | Fill `data/manual/nj_food_network.csv`; check with `rr-fetch --source manual-check` |

## Running everything

```bash
pip install -e ".[climate,dev]"      # or: conda env create -f environment.yml
export NASS_API_KEY=...              # only needed for NASS
rr-fetch --source all --crop corn
```

Each source is independent: a failure in one is reported and the others still
run. Every file is logged to `data/raw/MANIFEST.jsonl`.
