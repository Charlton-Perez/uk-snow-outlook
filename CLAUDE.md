# UK snow outlook — notes for Claude Code

A small static website showing UK snow risk from ECMWF's two ensembles, IFS ENS (physics)
and AIFS ENS (machine learning), rebuilt twice a day by GitHub Actions and served on GitHub Pages.

## Layout

- `.claude/skills/uk-snow-risk/` — project skill: `scripts/fetch.py` (download, stdlib) and
  `scripts/analyse.py` (probabilities and PNG charts, run with `uv run`). Read its SKILL.md first.
- `.claude/skills/ecmwf-open-data/`, `.claude/skills/ecmwf-opencharts-wms/` — ECMWF's skills
  (Apache-2.0, see their LICENSE files). `odcatalog.py` downloads Open Data; `opencharts.py`
  fetches official ECMWF charts. Treat them as vendored: don't edit, update by re-copying.
- `site/build.py` — runs fetch → analyse → official charts → renders `site/template.html`
  into `public/` (summary.json is inlined into the page).
- `site/template.html` — the page: plain HTML/CSS/JS, no build step, no external requests.
- `.github/workflows/build-and-deploy.yml` — scheduled build (10:17 and 22:17 UTC) and Pages deploy.
- `runs/` and `public/` are build output (git-ignored).

## Commands

```bash
python3 site/build.py                                  # full build, latest run (~1.3 GB, 10-15 min)
python3 site/build.py --from 2026-12-20 --to 2026-12-29   # narrower window, faster
python3 site/build.py --skip-fetch                     # re-render from runs/latest
python3 site/build.py --skip-fetch --no-official       # offline page tweaks
python3 -m http.server -d public 8000                  # preview
```

Needs Python ≥3.10 and uv (`brew install uv` or `curl -LsSf https://astral.sh/uv/install.sh | sh`).

## Rules that matter

- ECMWF data only. Never substitute another weather provider; if ECMWF is unreachable, fail
  and say so (`https://status.ecmwf.int`).
- Attribution on every page and figure: `Data: © <year> ECMWF, CC BY 4.0` + say the
  probabilities are derived, not an official ECMWF product (except the official chart).
- Units: IFS `sf`/`sd` are metres of water equivalent; AIFS `sf` is kg m⁻² (= mm). analyse.py
  converts from the GRIB `units` key — keep it that way. A hard-coded ×1000 made AIFS 10× too snowy.
- Lying snow is snow cover ≥50% of the grid box in both models. IFS Open Data has no cover field, so
  it is derived from `sd` and `rsn` as ERA5 does (cover = min(1, depth / 0.1 m)). The AIFS-ENS v2 model
  card does not say what `fscov` was trained against (checked 17 Dec 2026).
- IFS downloads must use `--stream enfo` (the default stream is HRES `oper`, a single forecast).
- Use 00/12 UTC runs only: IFS ENS 06/18z stop at 144 h.
- Days are whole calendar days (00–24 UTC) for 00z and 12z runs (12z uses steps 12, 36, …), labelled
  by the day they cover, never by their end time (that put Christmas Eve under "Fri 25 Dec").
- Big multi-step downloads from data.ecmwf.int can be cut off; fetch.py goes step by step with retries.
- Style: cold blues and purples (#45206f → #e3eaf6), white background, plain and uncluttered.

## Ideas / next steps

- Keep an archive of past runs (e.g. commit `summary.json` per run to a `data` branch) and show
  how the signal for a given day evolved run to run.
- Add more places or a postcode/place search (nearest gridpoint from `summary.json` needs a
  gridded export — extend analyse.py to write a compact UK grid JSON).
- Add an interactive map layer with the `ecmwf-opencharts-wms` skill's `webmap.py`.
- Add white-Christmas framing in December (P(snow on 25 Dec) by place, any lying snow).

## Link to the white-Christmas research project

This site is public outreach for the research project at
`~/Library/CloudStorage/OneDrive-UniversityofReading/science/white_christmas` (its `CLAUDE.md` is
the science brief). Keep the two separate: no research code, station data or paper figures here.
When the site uses Christmas framing, follow that project's outreach conventions:

- Christmas window on the site = the **press window, 18 Dec – 1 Jan ("Christmas fortnight")**.
  The paper's 29-day window is not used here; never mix the two in one output.
- Normals and reference lines: WMO 1991–2020.
- Never use "Little Ice Age" framing. Describe measured cold directly.
- Press graphics in University of Reading style use the `reading-infographics` skill (user-level).

## Skills

The three skills in `.claude/skills/` load automatically when Claude Code starts in this folder.
`uk-snow-risk` here is the master copy (it finds `ecmwf-open-data` as a sibling folder). The ECMWF
skills are also installed as user plugins; if ECMWF updates them, re-copy the plugin's `skills/<name>`
folder over `.claude/skills/<name>` and commit. `ecmwf-cds-ads` (ERA5) is available as a user
plugin if past-weather context is needed; it needs a CDS key, which must never be committed.
