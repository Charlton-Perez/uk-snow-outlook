# /// script
# requires-python = ">=3.10"
# dependencies = ["earthkit-data>=1.2", "numpy", "matplotlib"]
# ///
"""UK snow risk from IFS ENS and AIFS ENS: probabilities at places, UK maps and charts.

  uv run analyse.py --outdir snow_run                 # after fetch.py
  uv run analyse.py --outdir snow_run --points "Reading:51.45:-0.97;Aviemore:57.2:-3.8"

Daily windows are calendar days (00-24 UTC) for 00z and 12z runs; fetch.py puts steps at 00 UTC.
  fresh snow  : 24-h snowfall >= 1 mm water equivalent (~1 cm of snow); also >= 5 mm (~5 cm)
  lying snow  : snow cover >= 50% of the grid box. AIFS: fscov. IFS: no cover field, so derived
                as in ERA5: min(1, depth / 0.1 m), depth = sd / rsn (snow >= 5 cm deep)
  combined    : both ensembles pooled (100 members, equal weight)
Point values use the nearest 0.25 deg gridpoint. UK area = land points (IFS lsm >= 0.5).
Writes summary.json, summary.md, city_probabilities.png, uk_map.png, uk_map_lying.png, uk_daily.png.
Data: (c) ECMWF, CC BY 4.0. Probabilities are derived here, not an official ECMWF product.
"""
import argparse, datetime as dt, json, os
import numpy as np
import earthkit.data as ekd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap

BOX = (49.5, 61.0, -11.0, 2.5)  # lat0, lat1, lon0, lon1
POINTS = ("London:51.51:-0.13;Reading:51.45:-0.97;Exeter:50.72:-3.53;Cardiff:51.48:-3.18;"
          "Birmingham:52.48:-1.90;Manchester:53.48:-2.24;Leeds:53.80:-1.55;Newcastle:54.98:-1.61;"
          "Belfast:54.60:-5.93;Glasgow:55.86:-4.25;Edinburgh:55.95:-3.19;Aberdeen:57.15:-2.09;"
          "Aviemore:57.19:-3.83")
NAMES = {"ifs": "IFS ENS", "aifs-ens": "AIFS ENS", "combined": "Combined"}
# Cold blue-purple sequential scale for probabilities (%)
LEVELS = [0, 5, 10, 20, 30, 50, 70, 90, 100]
COLS = ["#ffffff", "#e3eaf6", "#c3d1ec", "#9fb1dd", "#8a8ccb", "#7a64b5", "#62409a", "#45206f"]
CMAP, NORM = ListedColormap(COLS), BoundaryNorm(LEVELS, len(COLS))


def fields(path):
    src = ekd.from_source("file", path)
    return src.to_fieldlist() if hasattr(src, "to_fieldlist") else src


def grid(path):
    f = next(iter(fields(path)))
    lat, lon = f.geography.latlons()
    lon = np.where(lon > 180, lon - 360, lon)
    m = (lat >= BOX[0]) & (lat <= BOX[1]) & (lon >= BOX[2]) & (lon <= BOX[3])
    rows, cols = np.where(m) if m.ndim == 2 else (None, None)
    r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
    return (slice(r0, r1), slice(c0, c1)), lat[r0:r1, c0:c1], lon[r0:r1, c0:c1]


def to_mm(units):
    """Factor to mm of water equivalent: IFS sf/sd are in m, AIFS sf in kg m-2 (= mm)."""
    u = (units or "").lower()
    if "kg" in u or u.strip() == "mm":
        return 1.0
    if u.startswith("m"):
        return 1000.0
    raise SystemExit(f"Unexpected snow units: {units!r}")


def load(path, sl):
    d, units = {}, {}
    for f in fields(path):
        sn = f.metadata("shortName")
        if f.metadata("dataType") != "pf":
            continue  # ensemble perturbed members only (skip HRES/control if present)
        k = (sn, int(f.metadata("step")), int(f.metadata("number")))
        d[k] = np.asarray(f.to_numpy()[sl], dtype=np.float32)
        units.setdefault(sn, f.metadata("units"))
    return d, units


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--points", default=POINTS, help='"Name:lat:lon;Name:lat:lon"')
    a = ap.parse_args()
    meta = json.load(open(os.path.join(a.outdir, "fetch.json")))
    base = dt.datetime.strptime(meta["run"], "%Y-%m-%dT%H:00Z")
    models = [m for m in meta["models"] if os.path.exists(os.path.join(a.outdir, f"{m}.grib2"))]
    sl, lat, lon = grid(os.path.join(a.outdir, f"{models[0]}.grib2"))
    lsm = next(iter(fields(os.path.join(a.outdir, "lsm.grib2")))).to_numpy()[sl] >= 0.5
    pts = {}
    for p in a.points.split(";"):
        n, la, lo = p.split(":")
        d = (lat - float(la)) ** 2 + ((lon - float(lo)) * np.cos(np.radians(float(la)))) ** 2
        pts[n] = np.unravel_index(np.argmin(d), d.shape)

    per = {}  # model -> dict of arrays [member, day, y, x]
    for m in models:
        d, units = load(os.path.join(a.outdir, f"{m}.grib2"), sl)
        fac = to_mm(units["sf"])
        steps = sorted({k[1] for k in d}); mem = sorted({k[2] for k in d})
        steps = [s for s in steps if all(("sf", s, n) in d for n in mem)]
        snow = np.stack([[(d[("sf", b, n)] - d[("sf", a_, n)]) * fac for a_, b in zip(steps[:-1], steps[1:])] for n in mem])
        lyp = "sd" if m == "ifs" else "fscov"
        lyv = np.stack([[d[(lyp, b, n)] for b in steps[1:]] for n in mem])
        if lyp == "fscov" and np.nanmax(lyv) > 1.5:
            lyv = lyv / 100.0  # percent -> fraction
        if lyp == "sd":
            # IFS publishes no snow cover: derive it as ERA5 does, cover = min(1, depth / 0.1 m),
            # with depth (m) = water equivalent (kg m-2) / the model's own snow density (kg m-3)
            if not any(k[0] == "rsn" for k in d):
                raise SystemExit("IFS snow density (rsn) missing: re-run fetch.py")
            rho = np.stack([[d[("rsn", b, n)] for b in steps[1:]] for n in mem])
            swe = lyv * to_mm(units["sd"])
            depth = np.where(rho > 0, swe / np.where(rho > 0, rho, 1.0), 0.0)
            lyv = np.minimum(1.0, depth / 0.1)
        lying = lyv >= 0.5
        t2 = np.stack([[d[("2t", b, n)] - (273.15 if "k" == units["2t"].lower()[:1] else 0) for b in steps[1:]] for n in mem])
        per[m] = {"snow": snow, "lying": lying, "t2": t2, "steps": steps}
        del d
    steps = per[models[0]]["steps"]
    for m in models:
        if per[m]["steps"] != steps:
            raise SystemExit(f"Step mismatch between models: {[per[x]['steps'] for x in models]}")
    if len(models) > 1:
        per["combined"] = {k: np.concatenate([per[m][k] for m in models]) for k in ("snow", "lying", "t2")}
    keys = list(per)
    starts = [base + dt.timedelta(hours=s) for s in steps[:-1]]
    ends = [base + dt.timedelta(hours=s) for s in steps[1:]]
    # fetch.py puts every step at 00 UTC, so each period is a calendar day (00-24 UTC) for 00z and
    # 12z runs alike. Label it by that day; never by its end time, which shifts every day by one.
    if any(st.hour for st in starts):
        raise SystemExit("Daily steps must fall at 00 UTC (calendar days); re-run fetch.py.")
    days = [st.strftime("%a %d %b") for st in starts]
    day_note = "Each day is a calendar day, 00-24 UTC."

    out = {"run": meta["run"], "window_start_times_utc": [st.strftime("%Y-%m-%dT%H:00Z") for st in starts],
           "window_end_times_utc": [e.strftime("%Y-%m-%dT%H:00Z") for e in ends],
           "day_labels": days, "day_note": day_note,
           "members": {k: int(per[k]["snow"].shape[0]) for k in keys}, "points": {}, "uk": {},
           "attribution": "Data: (c) ECMWF, CC BY 4.0 - probabilities derived from IFS ENS / AIFS ENS open data (nearest gridpoint)"}
    for n, (i, j) in pts.items():
        out["points"][n] = {}
        for k in keys:
            s, ly, t = per[k]["snow"][:, :, i, j], per[k]["lying"][:, :, i, j], per[k]["t2"][:, :, i, j]
            out["points"][n][k] = {
                "p_snow_1cm": [round(float(x) * 100) for x in (s >= 1).mean(0)],
                "p_snow_5cm": [round(float(x) * 100) for x in (s >= 5).mean(0)],
                "p_lying": [round(float(x) * 100) for x in ly.mean(0)],
                "p_snow_any_day": round(float((s >= 1).any(1).mean()) * 100),
                "p_lying_any_day": round(float(ly.any(1).mean()) * 100),
                "t2m_median_C": [round(float(x), 1) for x in np.median(t, 0)]}
    for k in keys:
        s = per[k]["snow"] >= 1
        frac = (s & lsm).sum((2, 3)) / lsm.sum()  # [member, day]
        out["uk"][k] = {"mean_land_frac_pct": [round(float(x) * 100, 1) for x in frac.mean(0)],
                        "p_10pct_land_snow": [round(float(x) * 100) for x in (frac >= 0.1).mean(0)]}
    json.dump(out, open(os.path.join(a.outdir, "summary.json"), "w"), indent=1)

    # ---- Markdown table
    L = [f"# UK snow risk - run {meta['run']}", "",
         "P(>=1 cm fresh snow in 24 h, %) - IFS / AIFS / combined. " + day_note + " Lying snow and temperature are at the end of each period.", "",
         "| Place | " + " | ".join(days) + " |", "|---" * (len(days) + 1) + "|"]
    for n in pts:
        cells = []
        for di in range(len(days)):
            cells.append("/".join(str(out["points"][n][k]["p_snow_1cm"][di]) for k in keys))
        L.append(f"| {n} | " + " | ".join(cells) + " |")
    L += ["", out["attribution"]]
    open(os.path.join(a.outdir, "summary.md"), "w").write("\n".join(L) + "\n")

    credit = f"Data: © {base.year} ECMWF, CC BY 4.0 · IFS ENS & AIFS ENS open data, run {base:%d %b %H}Z · nearest 0.25° gridpoint · derived, not an official ECMWF product"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})

    # ---- 1. City probability grids
    fig, axs = plt.subplots(1, len(keys), figsize=(4.2 * len(keys) + 1, 0.42 * len(pts) + 2.2), sharey=True)
    axs = np.atleast_1d(axs)
    for ax, k in zip(axs, keys):
        M = np.array([out["points"][n][k]["p_snow_1cm"] for n in pts])
        im = ax.imshow(M, cmap=CMAP, norm=NORM, aspect="auto")
        for (r, c), v in np.ndenumerate(M):
            ax.text(c, r, str(v) if v else "·", ha="center", va="center", fontsize=7.5,
                    color="white" if v >= 50 else "#333")
        ax.set_xticks(range(len(days)), [d.split(" ", 1)[1] for d in days], rotation=90)
        ax.set_yticks(range(len(pts)), list(pts))
        ax.set_title(f"{NAMES[k]} ({out['members'][k]} members)", fontweight="bold")
        ax.tick_params(length=0)
        for sp in ax.spines.values():
            sp.set_visible(False)
    cb = fig.colorbar(im, ax=axs, shrink=0.8, pad=0.02); cb.set_label("%")
    fig.suptitle("Chance of ≥1 cm fresh snow in 24 h", fontweight="bold", x=0.02, ha="left")
    fig.text(0.02, 0.005, credit, fontsize=6.5, color="#666")
    fig.savefig(os.path.join(a.outdir, "city_probabilities.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)

    # ---- 2. UK maps: chance of (a) >=1 cm fresh snow and (b) lying snow, on at least one day
    period = f"{days[0]} – {days[-1]}"

    def uk_map(var, title, note, fname):
        fig, axs = plt.subplots(1, len(keys), figsize=(3.6 * len(keys) + 1, 5.6))
        axs = np.atleast_1d(axs)
        for ax, k in zip(axs, keys):
            P = var(k).any(1).mean(0) * 100  # share of members with the event on >=1 day
            ax.pcolormesh(lon, lat, P, cmap=CMAP, norm=NORM, shading="nearest")
            ax.contour(lon, lat, lsm.astype(float), levels=[0.5], colors="#333", linewidths=0.6)
            for n, (i, j) in pts.items():
                ax.plot(lon[i, j], lat[i, j], "o", ms=2.5, color="#111")
            ax.set_aspect(1 / np.cos(np.radians(55)))
            ax.set_xticks([]); ax.set_yticks([])
            ax.set_title(NAMES[k], fontweight="bold")
        sm = plt.cm.ScalarMappable(cmap=CMAP, norm=NORM)
        cb = fig.colorbar(sm, ax=axs, shrink=0.75, pad=0.02); cb.set_label("%")
        fig.suptitle(f"{title}, {period}", fontweight="bold", x=0.02, ha="left")
        fig.text(0.02, 0.01, (note + "\n" if note else "") + credit, fontsize=6.5, color="#666")
        fig.savefig(os.path.join(a.outdir, fname), dpi=150, bbox_inches="tight")
        plt.close(fig)

    uk_map(lambda k: per[k]["snow"] >= 1, "Chance of ≥1 cm fresh snow on at least one day", "", "uk_map.png")
    uk_map(lambda k: per[k]["lying"], "Chance of lying snow on at least one day",
           "Lying snow = snow covering ≥50% of the grid box, checked at 00 UTC at the end of each day. AIFS ENS: model snow cover. "
           "IFS ENS: cover derived from snow depth and density as in ERA5 (≥50% cover means ≥5 cm depth).", "uk_map_lying.png")

    # ---- 3. UK land fraction with snow, by day
    fig, ax = plt.subplots(figsize=(8, 3.6))
    colors = {"ifs": "#2f5fa7", "aifs-ens": "#7a64b5", "combined": "#222"}
    for k in keys:
        ax.plot(range(len(days)), out["uk"][k]["mean_land_frac_pct"], marker="o", lw=2 if k != "combined" else 1.2,
                ls="-" if k != "combined" else "--", color=colors[k], label=NAMES[k])
    ax.set_xticks(range(len(days)), days, rotation=45, ha="right")
    ax.set_ylabel("% of UK land")
    ax.set_title("Ensemble-mean share of UK land with ≥1 cm fresh snow in 24 h", fontweight="bold", loc="left")
    ax.spines[["top", "right"]].set_visible(False); ax.grid(axis="y", color="#ddd", lw=0.6)
    ax.legend(frameon=False); ax.set_ylim(bottom=0)
    fig.tight_layout(); fig.subplots_adjust(bottom=0.32)
    fig.text(0.01, 0.01, credit, fontsize=6.5, color="#666")
    fig.savefig(os.path.join(a.outdir, "uk_daily.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(open(os.path.join(a.outdir, "summary.md")).read())


if __name__ == "__main__":
    main()
