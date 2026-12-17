#!/usr/bin/env python3
"""Build the UK snow outlook website.

  python3 site/build.py                      # latest 00/12z run, full 15 days -> public/
  python3 site/build.py --from 2026-12-20 --to 2026-12-29
  python3 site/build.py --skip-fetch --run-dir runs/latest   # rebuild page from existing data

Steps: (1) uk-snow-risk fetch.py  (2) uk-snow-risk analyse.py (via uv)
       (3) official ECMWF ENS snow charts, 6-hourly, shrunk to WebP (ecmwf-opencharts-wms)  (4) render public/.
Needs Python 3.10+ and uv. Data: (c) ECMWF, CC BY 4.0.
"""
import argparse, datetime as dt, html, json, os, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, ".claude", "skills")
SNOW = os.path.join(SKILLS, "uk-snow-risk", "scripts")
OPENCHARTS = os.path.join(SKILLS, "ecmwf-opencharts-wms", "scripts", "opencharts.py")


def sh(cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", default=os.path.join(ROOT, "runs", "latest"))
    ap.add_argument("--out", default=os.path.join(ROOT, "public"))
    ap.add_argument("--run", help="YYYYMMDDHH (00 or 12); default latest complete")
    ap.add_argument("--from", dest="vfrom"); ap.add_argument("--to", dest="vto")
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--no-official", action="store_true", help="skip official ECMWF charts")
    a = ap.parse_args()

    if not a.skip_fetch:
        cmd = [sys.executable, os.path.join(SNOW, "fetch.py"), "--outdir", a.run_dir,
               "--odskill", os.path.join(SKILLS, "ecmwf-open-data")]
        for flag, v in (("--run", a.run), ("--from", a.vfrom), ("--to", a.vto)):
            if v:
                cmd += [flag, v]
        sh(cmd)
    sh(["uv", "run", os.path.join(SNOW, "analyse.py"), "--outdir", a.run_dir])

    summary = json.load(open(os.path.join(a.run_dir, "summary.json")))
    meta = json.load(open(os.path.join(a.run_dir, "fetch.json")))
    base = dt.datetime.strptime(summary["run"], "%Y-%m-%dT%H:00Z")

    os.makedirs(os.path.join(a.out, "img"), exist_ok=True)
    for f in ("uk_map.png", "uk_daily.png"):
        shutil.copy(os.path.join(a.run_dir, f), os.path.join(a.out, "img", f))
    shutil.copy(os.path.join(a.run_dir, "summary.json"), os.path.join(a.out, "summary.json"))

    # Official ECMWF ENS 6-h snowfall probability charts for the whole run: every 6 h, 6-360 h
    # (independent of --from/--to). Downloaded in parallel; a failed chart is skipped, not fatal.
    official = []
    if not a.no_official:
        from concurrent.futures import ThreadPoolExecutor

        def get_chart(step):
            fn = f"official_snow_{step:03d}.png"
            err = ""
            for attempt in range(6):  # OpenCharts answers bursts with HTTP 429: back off and retry
                try:
                    p = subprocess.run([sys.executable, OPENCHARTS, "get", "medium-ens-snow",
                                        "--base-time", base.strftime("%Y-%m-%dT%H:00:00Z"), "--step", str(step),
                                        "--projection", "opencharts_north_west_europe",
                                        "-o", os.path.join(a.out, "img", fn)],
                                       timeout=180, capture_output=True, text=True)
                    if p.returncode == 0:
                        break
                    err = (p.stderr or p.stdout).strip().splitlines()[-1:] or ["exit %d" % p.returncode]
                    err = err[0]
                except subprocess.TimeoutExpired:
                    err = "timed out"
                time.sleep((30 if "429" in err else 5) * (attempt + 1))  # 429: wait 30, 60, 90 s ...
            else:  # charts are a bonus; never fail the build for them
                print(f"official chart step {step} failed: {err}", file=sys.stderr)
                return None
            end = base + dt.timedelta(hours=step); start = end - dt.timedelta(hours=6)
            # Chart shows the 6 h ending at `end`; label the hours it covers, on the day they fall in
            span = f"{start:%H}:00–{'24' if end.hour == 0 else f'{end:%H}'}:00 UTC {start:%a %d %b}"
            return {"step": step, "valid": span, "src": f"img/{fn}"}

        print("+ official ECMWF charts, steps 6-360 every 6 h", flush=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            official = [c for c in pool.map(get_chart, range(6, 361, 6)) if c]
        print(f"  {len(official)} of 60 official charts saved", flush=True)
        if official:  # ~880 KB PNG -> ~65 KB WebP each, so the page can preload the whole run
            sh(["uv", "run", "-q", os.path.join(ROOT, "site", "shrink_charts.py")]
               + [os.path.join(a.out, c["src"]) for c in official])
            for c in official:
                c["src"] = c["src"][:-4] + ".webp"

    tpl = open(os.path.join(ROOT, "site", "template.html"), encoding="utf-8").read()
    page = (tpl.replace("{{RUN}}", html.escape(base.strftime("%H UTC %a %d %b %Y")))
               .replace("{{BUILT}}", dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
               .replace("{{YEAR}}", str(base.year))
               .replace("/*{{DATA}}*/null", json.dumps(summary))
               .replace("/*{{OFFICIAL}}*/[]", json.dumps(official)))
    open(os.path.join(a.out, "index.html"), "w", encoding="utf-8").write(page)
    open(os.path.join(a.out, ".nojekyll"), "w").close()
    print(f"Site written to {a.out}")


if __name__ == "__main__":
    main()
