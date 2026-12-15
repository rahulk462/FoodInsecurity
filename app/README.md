# Resilient Roots web app

Next.js (static export) + deck.gl. No login, no API keys, no map-tile service: every
page is static HTML/JS reading the precomputed files in `public/data/` (Phase 11).

```bash
cd app
npm install
npm run dev        # http://localhost:3000
npm run build      # static site in app/out/
```

Refresh the data after rerunning the pipeline: `rr-run --crop corn --step export`
from the repo root, then rebuild.

## Deploy (Vercel)

1. vercel.com → Add New Project → import `rahulk462/FoodInsecurity`.
2. Set **Root Directory** to `app`. Framework preset: Next.js (auto-detected). No environment variables.
3. Deploy, then add a custom domain under Project → Settings → Domains.

Any static host also works: upload the contents of `app/out/` after `npm run build`.

## Pages

| Path | What |
|---|---|
| `/` | National map: 3D counties (height = crop risk; colour = crop risk, food insecurity or overlap), scenario picker, county panel with stress projection, best/worst hybrids with ranges, report download |
| `/nj/` | New Jersey view, local colour scale, food-network points (once verified), county table with notes |
| `/hybrids/` | Searchable yield-vs-stability quadrant plot of 4,512 hybrids |
| `/genome/` | Manhattan plot of the stability scan; click a ringed peak for nearby B73 v5 genes |
| `/story/` | Story page (draft; Rahul's text to fill in) |
| `/methods/` | Methods, accuracy table and limitations in plain language |
