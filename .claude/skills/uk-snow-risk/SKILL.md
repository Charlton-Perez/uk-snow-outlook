---
name: uk-snow-risk
description: Combined IFS ENS + AIFS ENS snow-risk outlook for the UK (days 1-15) with probability tables, maps and charts plus official ECMWF snow charts. Use for UK snow risk, white Christmas or snow outlook questions.
---

# UK snow risk — combined IFS ENS + AIFS ENS

Compares ECMWF's physics ensemble (IFS ENS, 50 members) with its machine-learning ensemble
(AIFS ENS, 50 members) and pools them (100 members) to give snow probabilities for UK places,
a UK probability map, a UK-area time series, and official ECMWF snow-probability charts.

Builds on two ECMWF skills, which must be available: `ecmwf-open-data` (download) and
`ecmwf-opencharts-wms` (official charts). Data are free ECMWF Open Data (CC BY 4.0), no key needed.

## Workflow

```
- [ ] 1. Window: which days? Default = run day +1 to +15 (max 360 h from a 00/12 UTC run)
- [ ] 2. Fetch:   python3 scripts/fetch.py --outdir RUN [--from YYYY-MM-DD --to YYYY-MM-DD]
- [ ] 3. Analyse: uv run scripts/analyse.py --outdir RUN [--points "Name:lat:lon;..."]
- [ ] 4. Official chart(s): opencharts medium-ens-snow for key days (see below)
- [ ] 5. Look at the PNGs before sending; answer with the headline, per-model differences, caveats
```

Run scripts from the working directory (paths relative to this skill); write output to `RUN`.
Give fetch a timeout of 10 minutes; analyse takes ~1 min.

**fetch.py** picks the latest complete 00/12 UTC run (IFS ENS 06/18z stop at 144 h), downloads
`sf` (snowfall) and `2t` at daily steps for both
models, one step at a time with retries, plus the IFS land-sea mask. Size: ~45 MB per model per
day of window (full 15 days, both models ≈ 1.3 GB, ~10–15 min). Narrow the window with
`--from/--to` when the question is about specific days. `--models ifs` or `aifs-ens` for one.

**analyse.py** writes to `RUN`:
- `summary.md` — table of P(≥1 cm fresh snow in 24 h) per place per day as IFS/AIFS/combined
- `summary.json` — also ≥5 cm, median 2 m temperature, any-day probability, UK land share
- `city_probabilities.png` — three-panel grid (IFS, AIFS, combined) of daily probabilities
- `uk_map.png` — P(≥1 cm on at least one day in window), three panels
- `uk_daily.png` — ensemble-mean share of UK land with ≥1 cm per day, by model

Default places (30, roughly south to north): Plymouth, Exeter, Southampton, Brighton, Bristol,
Reading, London, Cardiff, Swansea, Cambridge, Norwich, Birmingham, Nottingham, Lincoln, Sheffield,
Manchester, Liverpool, Leeds, Hull, York, Newcastle, Carlisle, Belfast, Derry/Londonderry, Glasgow,
Edinburgh, Dundee, Aberdeen, Inverness, Aviemore (Highlands proxy). Each uses its nearest LAND
gridpoint (lsm ≥ 0.5): Plymouth, Brighton, Swansea, Edinburgh and Aberdeen would otherwise get a
mostly-sea point. Override with `--points`.

## Official ECMWF charts

From the `ecmwf-opencharts-wms` skill's `scripts/opencharts.py` (stdlib):

```
python3 <opencharts-skill>/scripts/opencharts.py get medium-ens-snow \
  --base-time 2026-12-14T12:00:00Z --step 264 --projection opencharts_north_west_europe -o ens_snow.png
```

- `medium-ens-snow` — ENS probability of ≥1 mm w.e. snowfall in the last 6 h (IFS only).
  Pick steps that end inside the day of interest, e.g. 12 or 18 UTC valid times.
- `efi2web_sf` — Extreme Forecast Index for snowfall (anomaly vs model climate).
- `aifs_ens_cf_medium-snowfall` — AIFS ENS control snowfall (one member, not a probability).
- ENS meteogram for a place: `get opencharts_meteogram --lat LAT --lon LON --kind 15-day`.
Keep the attribution line the script prints with each image.

## Definitions and gotchas (learned the hard way)

- **Units differ between models.** IFS `sf` is in m of water equivalent; AIFS `sf` is
  kg m⁻² (= mm). analyse.py converts from the GRIB `units` key; never hard-code ×1000. The
  first attempt without this made AIFS look ~10× snowier.
- `sf` is accumulated from step 0 in both models, so 24-h differences between daily steps give
  exact daily snowfall. Each "day" is a calendar day (00–24 UTC) for
  00z and 12z runs alike: fetch.py takes steps at 00 UTC (12, 36, … for a 12z run). Label a day by
  the day it covers, never by its end time (00 UTC 24 Dec → 00 UTC 25 Dec is Christmas Eve).
- 1 mm w.e. ≈ 1 cm of fresh snow (density varies 0.5–2 cm per mm).
- **No lying snow (removed Dec 2026).** The models have no comparable field: IFS Open Data has
  only `sd` (+ `rsn`), packed in ~3.9 mm w.e. steps; AIFS ENS v2 has `fscov`, a learned diagnostic
  whose training target is undocumented. Deriving IFS cover as ERA5 does (min(1, depth / 0.1 m))
  gave ~0.4% of UK land vs AIFS `fscov` ≥ 0.5 at 3.0%, while fresh snowfall agreed (13.8% vs 11.1%).
  Compare snowfall only unless a like-for-like lying-snow field appears.
- 2 m temperature is a snapshot at the window end (midday for a 12z run), not a daily max/min.
- Points use the nearest 0.25° gridpoint (~25 km): hills, coasts and showers are smoothed.
  Aviemore stands in for the Cairngorms/Highlands. "UK land" uses IFS lsm ≥ 0.5 in a box
  49.5–61°N, 11°W–2.5°E (includes Ireland — fine for a risk signal, mention if relevant).
- Downloads: data.ecmwf.int sometimes closes connections on big multi-step requests; fetch.py
  goes step by step and retries. In sandboxes the Google/AWS mirrors may be blocked by the
  proxy — then only data.ecmwf.int works. Never substitute non-ECMWF data.
- ENS horizon is 15 days. For beyond, say the extended range (46-day ENS) is not in Open Data.

## Answering

Lead with the headline (e.g. "low risk for lowland England; real signal only on Scottish high
ground"), then where IFS and AIFS agree or differ, then 2–4 caveats. Name the run ("12 UTC run
of 14 Dec"). Note the next 00/12z run appears ~7–8 h after base time. Attribution, always:
`Data: © <year> ECMWF, CC BY 4.0 — probabilities derived from IFS ENS / AIFS ENS open data,
not an official ECMWF product`. Charts follow the user's cold blue–purple palette for weather.
