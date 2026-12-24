#!/usr/bin/env python3
"""Build a frozen M5 plan. Uses local files only. Run I2's offline validator separately."""
import argparse
import csv
from pathlib import Path

from verify import (EAST, NORA, PLANES, SURVEY, check, digest, inventory, read_json, save)


def rows(path):
    with path.open() as f:
        reader = csv.DictReader(f, strict=True)
        check(reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames),
              f"bad header {path}")
        data = list(reader)
        check(len(data) == 690 and all(None not in r and None not in r.values() for r in data),
              f"not a complete fixed Nora flight {path}")
        return data


def nora_record(d, files):
    meta, app = read_json(d.parent/"run.json"), read_json(d/"nora219.json")
    receipt = read_json(d.parent/"complete.json")
    check(receipt["run"] == app["run"] and
          all(receipt["hashes"]["data/"+key] == sha for key,sha in files.items())
          and all(receipt["hashes"][name] == digest(d.parent/name) for name in
                  ("run.json","data/nora219.json","data/flight.csv","data/nora.csv","data/route218.csv")),
          f"stale I2 export {d}")
    lab = app["lab"]
    arm = lab["actual"]
    p, q = app["period"], app["quality"]
    check(p in (0,1) and q in (1,2) and arm == lab["requested"] == meta["arm"]
          and app["mode"] == "nora-photos" and str(meta["build"]) == app["build"]
          and all(meta[k] == app[k] for k in ("mode","run","period","quality")),
          f"wrong Nora metadata {d}")
    lib = 1 if q == 2 else 2+p
    origin = "A" if arm in ("A","VS","VO","V") else arm
    entry = lab["libs"][("","hardware","daylight","clear_dusk")[lib]]
    check(entry["loaded"] and entry["origin"] == origin and not entry["note"],
          f"library fallback {d}")
    size = [1536,1081] if q == 1 else [2853,2007]
    out = [2853,2007]
    flight, trace, route = [rows(d/f) for f in ("flight.csv","nora.csv","route218.csv")]
    frames = {}
    for i, (f,t,x) in enumerate(zip(flight,trace,route)):
        tick = i-60
        check(t["shot"] == str(int(tick in (150,264,429,504,549))) and
              t["serial"] == x["serial"] == str(i+1) and f["id"] == t["id"] and
              f["t"] == t["t"] and abs(float(t["t"])-tick/30) < .00001,
              f"capture index mismatch at {d} {i}")
        check(x["requested"] == x["actual"] == x["arm"] == arm and
              x["library_sha256"] == entry["sha256"] and x["resources"] == lab["resources"] and
              x["library_origin"] == origin and int(x["library"]) == lib,
              f"library or resource mismatch at {d} {i}")
        check((f["status"], f["rt"], f["fx"], f["period"], f["quality"], t["aircraft"]) ==
              ("4","1",str(int(q==1)),str(p),str(q),"Arc07") and
              all(f[k] == "0" for k in ("interrupted","weather","mist_test","full_mirror")) and
              [int(f[k]) for k in ("w","h","out_w","out_h")] == size+out and
              t["planar"] == x["planar"], f"settings mismatch at {d} {i}")
        if t["shot"] == "1":
            shot = "Nora-"+f["id"]
            check(shot == NORA[len(frames)], f"wrong shot {shot}")
            state = {**f, **t}
            frames[shot] = dict(frame=tick, camera={k:state[k] for k in
                ("t","scene","x","y","z","yaw","pitch","bank","cx","cy","cz","gear","planar")})
    # Build number and aggregate resource count don't identify a committed scene.
    # Require independent publication evidence before treating this as same-generation.
    common = dict(build=app["build"], device=app["model"], os=app["os"], quality=q,
                  scene="Nora", weather=0, rt=1, fx=int(q==1), aircraft="Arc07",
                  replay="Nora219-30Hz", resources=lab["resources"], input=size,
                  output=out, period=p, gpu=app["gpu"], post=lab["post"],
                  apple=lab["libs"]["apple"]["sha256"])
    return dict(run=app["run"], common=common, requested=arm, arm=arm,
                library_sha256=entry["sha256"], frames=frames, files=files)


def entry(path, series, shots, plane):
    d = path.resolve(strict=True)
    if (d/"data").is_dir() and not any(d.glob("*.png")):
        d = d/"data"
    names = [s+e for s in shots for e in [".png"]+PLANES[plane]]
    if series=="nora-east" or (d/"GP-East").exists():
        names.extend(s+".gp219" for s in EAST)
    files = {name:digest(d/name) for name in names}
    item = {"dir":str(d), "pinned":files}
    side = d/"m5.json"
    if side.is_file():
        item["record"] = read_json(side)
    if series.startswith("nora") and (d/"nora219.json").exists():
        observed = nora_record(d, files)
        if "record" in item:
            given = item["record"]
            check(all(given[k] == observed[k] for k in ("run","arm","requested","library_sha256","files"))
                  and all(given["common"][k] == v for k,v in observed["common"].items())
                  and all(given["frames"][s][k] == v for s, frame in observed["frames"].items()
                          for k,v in frame.items()), f"manual record contradicts I2 {d}")
        else:
            item["record"] = observed
    return item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    series = parser.add_mutually_exclusive_group(required=True)
    series.add_argument("--nora", action="store_true")
    series.add_argument("--survey", action="store_true")
    series.add_argument("--east", action="store_true")
    series.add_argument("--shots", nargs="+")
    parser.add_argument("--plane", choices=list(PLANES), required=True)
    parser.add_argument("--a", nargs=5, type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--floor", action="store_true")
    action.add_argument("--b", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    kind = "nora" if args.nora else ("survey" if args.survey else "selected")
    if args.east:
        kind = "nora-east"
        if "gp" not in args.plane:
            parser.error("--east requires a GP plane")
    shots = NORA if kind.startswith("nora") else (SURVEY if args.survey else args.shots)
    plan = dict(series=kind, shots=shots, plane=args.plane,
                action="floor" if args.floor else "cross", A=[], B=[])
    from verify import manifest
    manifest(dict(plan, A=[{}]*5, B=[] if args.floor else [{}]))
    for key, group in [("A",args.a), ("B",args.b or [])]:
        plan[key] = [entry(path, kind, shots, args.plane) for path in group]
    inventory(plan, args.out.parent)
    save(args.out, plan)


if __name__ == "__main__":
    main()
