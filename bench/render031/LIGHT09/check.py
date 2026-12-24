"""LIGHT09: reconcile one dyn_light_rebuild output folder (CSV only, light CPU).

python3 -I check.py <SKYARC_LIGHT_OUT>

Prints per case: picks, light counts, raster/RT deltas, changed shots, night
beacon shots, off-screen changed shots, mirror shots; the equal-pair verdicts
(same-scene redraw, light/flip round trips, fresh shadows, rebuild twice, A2);
the lights-only towers rows. Writes readiness.json next to the CSVs. It never
turns an unverified item into a pass: missing rows are reported as missing.
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path


def rows(d, name):
    p = d / name
    return list(csv.DictReader(p.open())) if p.exists() else None


def main(src):
    d = Path(src)
    summary, pairs, regions, scenes = (rows(d, n) for n in ("summary.csv", "pairs.csv", "regions.csv", "scenes.csv"))
    failures = [x for x in (d / "failures.txt").read_text().splitlines() if x.strip()] if (d / "failures.txt").exists() else None
    info = {"folder": str(d), "finished": failures is not None, "failures": failures}
    want = {
        "lit-towers": ("beacons_added", "lamps_added"),
        "lit-towers-moved": ("beacons_added", "lamps_added"),
        "lit-remove": ("beacons_removed",),
        "lit-move": ("beacons_moved",),
        "lit-swap": ("beacons_moved",),
        "beacons-only": ("beacons_removed",),
        "lamps-only": ("lamps_removed",),
    }
    cases = {}
    for r in summary or []:
        nonzero = all(int(r[k]) > 0 for k in want.get(r["case"], ()))
        cases[r["case"]] = dict(r, nonzero_lights=nonzero)
        print(f"{r['scene']:3} {r['case']:17} picks={r['picks'] or '-'} b-{r['beacons_removed']} bm{r['beacons_moved']} "
              f"b+{r['beacons_added']} l-{r['lamps_removed']} lm{r['lamps_moved']} l+{r['lamps_added']} rx{r['lamp_receivers']} "
              f"raster{r['raster_delta']} rt{r['rt_delta']} changed={r['shots_changed']} night_beacon={r['night_sprite_shots']} "
              f"offscreen={r['offscreen_changed_shots']} mirror={r['mirror_changed_shots']} nonzero={nonzero}")
    info["cases"] = cases
    info["missing_cases"] = sorted(set(want) - set(cases))
    eq = [p for p in pairs or [] if p["expect"] == "equal"]
    bad = [p for p in eq if p["pass"] != "true"]
    kinds = Counter(p["check"].split(":")[0].split("=")[0] for p in eq)
    info["equal_pairs"] = {"total": len(eq), "failed": len(bad), "by_scene": dict(kinds)}
    info["equal_failed"] = [f"{p['check']} {p['shot']} {p['diff_px']} px mirror {p['mirror_px']}" for p in bad]
    info["identity"] = [p["check"] + " " + p["shot"] + " " + p["pass"] for p in pairs or [] if p["check"].startswith("identity:")]
    lights_only = [r for r in regions or [] if r["scene"] == "T0vsL"]
    info["towers_lights_only"] = [
        {k: r[k] for k in ("shot", "period", "diff_px", "sprite_px", "lamp_px", "other_px", "mirror_px")} for r in lights_only
    ]
    info["offscreen_rows"] = [
        f"{r['scene']} {r['case']} {r['shot']}: {r['diff_px']} px" for r in regions or [] if r["object_view"] == "off" and r["diff_px"] != "0"
    ]
    info["picks_line"] = [r["summary"] for r in scenes or [] if r["scene"] == "picks"]
    print(f"equal pairs {len(eq)}, failed {len(bad)}; identity {info['identity']}")
    print(f"lights-only towers rows {len(lights_only)}; off-screen changed rows {len(info['offscreen_rows'])}")
    print(f"failures: {failures if failures is not None else 'test did not finish (no failures.txt)'}")
    (d / "readiness.json").write_text(json.dumps(info, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
