#!/usr/bin/env python3
"""Fetch ECMWF ensemble snow fields (IFS ENS + AIFS ENS) for a UK snow-risk analysis.

Standard library only. Drives the ecmwf-open-data skill's odcatalog.py, one step at a time
with retries (large multi-step requests to data.ecmwf.int can be cut off part-way).

  python3 fetch.py --outdir snow_run                     # latest 00/12z run, days 1-15
  python3 fetch.py --outdir snow_run --from 2026-12-20 --to 2026-12-29
  python3 fetch.py --outdir snow_run --run 2026121412 --models ifs

Writes <outdir>/<model>.grib2 (ifs = IFS ENS, aifs-ens = AIFS ENS), <outdir>/lsm.grib2 and
<outdir>/fetch.json (run, steps, models). Data: (c) ECMWF, CC BY 4.0.
"""
import argparse, datetime as dt, glob, json, os, subprocess, sys, time

PARAMS = {"ifs": "sf,sd,rsn,2t", "aifs-ens": "sf,fscov,2t"}


def find_odcatalog(explicit):
    cands = [explicit] if explicit else []
    env = os.environ.get("ECMWF_OPEN_DATA_SKILL")
    if env:
        cands.append(env)
    # sibling skill in the same skills folder (e.g. a repo's .claude/skills/)
    cands.append(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "ecmwf-open-data"))
    home = os.path.expanduser("~")
    cands += glob.glob(f"{home}/.claude/skills/**/ecmwf-open-data", recursive=True)
    cands += glob.glob("/mnt/skills/**/ecmwf-open-data", recursive=True)
    for c in cands:
        p = os.path.join(c, "scripts", "odcatalog.py")
        if c and os.path.exists(p):
            return p
    sys.exit("Cannot find the ecmwf-open-data skill (odcatalog.py). Pass --odskill DIR.")


def latest_long_run(now):
    """Latest 00/12z run that should be fully published (~8 h after base time)."""
    t = now - dt.timedelta(hours=8)
    base = t.replace(hour=12 if t.hour >= 12 else 0, minute=0, second=0, microsecond=0)
    return base


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--run", help="YYYYMMDDHH base time (00 or 12); default latest complete 00/12z")
    ap.add_argument("--models", default="ifs,aifs-ens")
    ap.add_argument("--from", dest="vfrom", help="first local day of interest YYYY-MM-DD (default: run day + 1)")
    ap.add_argument("--to", dest="vto", help="last day of interest YYYY-MM-DD (default: run + 15 days)")
    ap.add_argument("--odskill", help="path to the ecmwf-open-data skill directory")
    ap.add_argument("--retries", type=int, default=3)
    a = ap.parse_args()

    od = find_odcatalog(a.odskill)
    os.makedirs(a.outdir, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    base = dt.datetime.strptime(a.run, "%Y%m%d%H") if a.run else latest_long_run(now)
    if base.hour not in (0, 12):
        sys.exit("Use a 00 or 12 UTC run: IFS ENS 06/18z runs stop at 144 h.")

    # Daily steps (24 h apart) at 00 UTC, so every period is a whole calendar day (00-24 UTC) for both
    # 00z and 12z runs (12z: steps 12, 36, ...). sf is accumulated from step 0, so 24-h differences
    # between these steps give exact daily snowfall.
    off = (24 - base.hour) % 24                        # first step that falls at 00 UTC
    midnight = lambda d: dt.datetime(d.year, d.month, d.day)
    hrs = lambda t: int((t - base).total_seconds() // 3600)
    d0 = dt.datetime.strptime(a.vfrom, "%Y-%m-%d") if a.vfrom else midnight(base) + dt.timedelta(days=1)
    d1 = (dt.datetime.strptime(a.vto, "%Y-%m-%d") + dt.timedelta(days=1) if a.vto
          else midnight(base + dt.timedelta(hours=360)))
    s0 = max(hrs(d0), off)
    s1 = min(hrs(d1), 360)
    s1 -= (s1 - off) % 24                              # last 00 UTC step within 360 h
    steps = list(range(s0, s1 + 1, 24))
    if len(steps) < 2:
        sys.exit(f"Window gives fewer than two daily steps within 0-360 h of run {base:%Y-%m-%d %HZ}.")
    date, hh = base.strftime("%Y%m%d"), str(base.hour)
    print(f"Run {base:%Y-%m-%d %HZ}; steps {steps[0]}-{steps[-1]} every 24 h (00 UTC); models {a.models}")

    for model in a.models.split(","):
        parts = []
        for s in steps:
            part = os.path.join(a.outdir, f".{model}_{s}.grib2")
            ok = os.path.exists(part) and os.path.getsize(part) > 0
            for attempt in range(a.retries):
                if ok:
                    break
                src = "auto" if attempt < a.retries - 1 else "ecmwf"
                rc, out = run([sys.executable, od, "download", "--model", model, "--stream", "enfo", "--source", src,
                               "--date", date, "--time", hh, "--step", str(s),
                               "--param", PARAMS[model], "-o", part])
                ok = rc == 0 and "Downloaded" in out
                if not ok:
                    print(f"  {model} step {s}: attempt {attempt+1} failed; retrying", file=sys.stderr)
                    time.sleep(5 * (attempt + 1))
            if not ok:
                sys.exit(f"BLOCKED: could not download {model} step {s} after {a.retries} attempts. "
                         "Check https://status.ecmwf.int; never substitute another provider's data.")
            parts.append(part)
            print(f"  {model} step {s} ok")
        with open(os.path.join(a.outdir, f"{model}.grib2"), "wb") as fo:
            for p in parts:
                with open(p, "rb") as fi:
                    fo.write(fi.read())
        for p in parts:
            os.remove(p)

    lsm = os.path.join(a.outdir, "lsm.grib2")
    if not os.path.exists(lsm):
        run([sys.executable, od, "download", "--stream", "oper", "--date", date, "--time", hh,
             "--step", "0", "--param", "lsm", "-o", lsm])
    json.dump({"run": base.strftime("%Y-%m-%dT%H:00Z"), "steps": steps, "models": a.models.split(",")},
              open(os.path.join(a.outdir, "fetch.json"), "w"), indent=1)
    print("Done. Data: (c) ECMWF, CC BY 4.0")


if __name__ == "__main__":
    main()
