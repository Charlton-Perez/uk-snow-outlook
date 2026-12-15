# UK snow outlook

Twice-daily UK snow-risk outlook for the next 15 days from ECMWF's ensembles: **IFS ENS**
(physics-based) and **AIFS ENS** (machine learning), shown side by side and combined. It runs on
GitHub Actions and is published with GitHub Pages.

The site shows:
- the daily chance of ≥1 cm or ≥5 cm of fresh snow, lying snow and temperature for 13 UK places,
  for IFS, AIFS or both combined
- a UK map of the chance of snow on at least one day
- the share of UK land expected to see snow, day by day, for each model
- ECMWF's official ensemble snowfall-probability charts

## Quick start

```bash
# needs Python 3.10+ and uv
python3 site/build.py --from 2026-12-20 --to 2026-12-29
python3 -m http.server -d public 8000   # open http://localhost:8000
```

## Deploy

1. Push this repo to GitHub.
2. Settings → Pages → Source: **GitHub Actions**.
3. Actions → *Build and deploy snow outlook* → **Run workflow**, or wait for the schedule
   (10:17 and 22:17 UTC).

## Using with Claude Code

The `.claude/skills/` folder holds three skills that Claude Code picks up automatically when
started in this repo:

| Skill | What it does |
|---|---|
| `uk-snow-risk` | Fetches IFS ENS and AIFS ENS snow fields and computes probabilities and charts (this project) |
| `ecmwf-open-data` | Finds and downloads ECMWF Open Data (by ECMWF, Apache-2.0) |
| `ecmwf-opencharts-wms` | Official ECMWF OpenCharts and WMS maps (by ECMWF, Apache-2.0) |

`CLAUDE.md` has the project conventions and pitfalls.

## Data and licences

Forecast data: © ECMWF, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The
probabilities on the site are derived from ECMWF Open Data and are not an official ECMWF
product. The ECMWF skills in `.claude/skills/ecmwf-*` are © ECMWF under the Apache License 2.0
(see their `LICENSE` files). Choose a licence for the rest of this repo before making it public.
