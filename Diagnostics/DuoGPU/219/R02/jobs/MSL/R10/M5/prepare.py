#!/usr/bin/env python3
"""Build a frozen M5 plan. Uses local files only. Run I2's offline validator separately."""
import argparse
import csv
from pathlib import Path

from verify import (EAST, NORA, PLANES, SURVEY, check, digest, inventory, read_json, save)


def rows(path, count=690):
    with path.open() as f:
        reader = csv.DictReader(f, strict=True)
        check(reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames),
              f"bad header {path}")
        data = list(reader)
        check(len(data) == count and all(None not in r and None not in r.values() for r in data),
              f"expected {count} complete CSV rows {path}")
        return data


def carrier(d, files, meta, route, lab=None):
    receipt = read_json(d.parent/"complete.json")
    check(receipt["run"]==meta["run"] and str(meta["build"]) in ("219","220","221") and
          all(receipt["hashes"]["data/"+k]==v for k,v in files.items()) and
          all(receipt["hashes"][key]==digest(d.parent/key) for key in
              ("before.json","after.json","run.json","data/flight.csv","data/route218.csv")),
          f"stale export {d}")
    from audit import devices
    from launch import verify_launch,export_hashes
    export_hashes(d,receipt)
    content=verify_launch(d,meta,route,receipt,lab)
    devices(d.parent,meta,receipt)
    first, last = [read_json(d.parent/name) for name in ("before.json","after.json")]
    check(first["matched"] and last["matched"] and first["app"]["bundleVersion"]==str(meta["build"]) and
          all(first[k]==last[k] for k in ("app","product","os","osBuild","devicePin")),
          f"device/build drift {d}")
    check(isinstance(meta["lock"],str) and len(meta["lock"])==64, "missing batch lock")
    return dict(device=first["product"], os=first["os"], osBuild=first["osBuild"],
                devicePin=first["devicePin"], lock=meta["lock"],content=content)


def fixed_record(d, files):
    from gp import library_for, SIZES
    from selection import loaded,Missing
    meta = read_json(d.parent/"run.json")
    check(meta.get("recovery",False) is False,"recovery run")
    check(not (d/"photos219.json").is_symlink(),"linked photo receipt")
    if not (d/"photos219.json").is_file():
        raise Missing("missing sealed photos219.json, archive only")
    period, q, arm = meta["period"], meta["quality"], meta["arm"]
    shots = meta["ids"]
    check(meta["mode"]=="photos" and meta["model"]=="Arc07" and
          shots and len(set(shots))==len(shots) and set(k[:-4] for k in files if k.endswith(".png"))==set(shots),
          f"invalid fixed set {d}")
    check({p.name for p in d.iterdir() if p.name.lower().endswith(".png")}=={s+".png" for s in shots},
          "unexpected fixed PNG inventory")
    from launch import check_app
    # Retain the original sidecar bytes across the two launch checks.
    sidecar=digest(d/"photos219.json")
    app=read_json(d/"photos219.json")
    vis=check_app(d,meta,app)
    full = loaded(app.get("lab"))
    lib = library_for(period,q,meta["weather"],full,vis)
    origin = "A" if arm in ("A","VS","VO","V") else arm
    flight, route = (rows(d/name,len(shots)) for name in ("flight.csv","route218.csv"))
    from audit import ordered_tables
    ordered_tables((flight,route,[]),q,period,arm,origin,lib,route[0]["library_sha256"],
                   route[0]["resources"],shots,meta["weather"],visibility=vis,full=full)
    device=carrier(d,{**files,"photos219.json":sidecar},meta,route[0],app["lab"])
    check(digest(d/"photos219.json")==sidecar,"changed photo receipt")
    frames = {}
    for i,(shot,f,x) in enumerate(zip(shots,flight,route),1):
        check(f["id"]==shot and 1<=int(shot)<=56 and (int(shot)-1)//14==period and
              (f["status"],f["rt"],f["fx"],f["period"],f["quality"])==
              ("4","1",str(int(q==1)),str(period),str(q)) and
              all(f[k]=="0" for k in ("interrupted","mist_test","full_mirror")) and
              int(f["weather"])==meta["weather"] and tuple(int(f[k]) for k in
              ("w","h","out_w","out_h"))==SIZES[q]+SIZES[2], f"wrong settings for {shot}")
        check(x["serial"]==str(i) and x["requested"]==x["actual"]==x["arm"]==arm and
              int(x["library"])==lib and x["library_origin"]==origin and
              x["library_sha256"]==route[0]["library_sha256"] and x["resources"]==route[0]["resources"],
              f"wrong route for {shot}")
        cam = {k:f[k] for k in ("t","scene","city","x","y","z","yaw","pitch","bank","speed","mach")}
        frames[shot] = dict(frame=i, serial=i, library=lib, library_sha256=x["library_sha256"],
                            resources=x["resources"],camera=dict(cam,planar=x["planar"]))
    common = dict(build=str(meta["build"]),quality=q,scene="fixed",visibility=vis,weather=meta["weather"],rt=1,
                  fx=int(q==1),aircraft=meta["model"],replay="219-photos",
                  resources=route[0]["resources"],input=list(SIZES[q]),output=list(SIZES[2]),
                  period=period,**device)
    if period==3 and q==1:
        common["nocturnal_loaded"]=full
    return dict(run=meta["run"],common=common,requested=arm,arm=arm,
                library_sha256=route[0]["library_sha256"],frames=frames,files=files)


def nora_record(d, files, east=False, history_only=False):
    meta, app = read_json(d.parent/"run.json"), read_json(d/"nora219.json")
    receipt = read_json(d.parent/"complete.json")
    check(receipt["run"] == app["run"] and
          all(receipt["hashes"]["data/"+key] == sha for key,sha in files.items())
          and all(receipt["hashes"][name] == digest(d.parent/name) for name in
                  ("run.json","data/nora219.json","data/flight.csv","data/nora.csv","data/route218.csv")),
          f"stale I2 export {d}")
    from audit import nora_status, nora_crc, ordered_tables, fingerprint
    nora_status(meta,app,history_only)
    if not history_only:
        from launch import check_app
        check_app(d,meta,app)
    nora_crc(d,app)
    check(meta["ids"]==[s[-2:] for s in NORA],"wrong Nora list")
    lab = app["lab"]
    arm = lab["actual"]
    p, q = app["period"], app["quality"]
    check(p in (0,1) and q in (1,2) and arm == lab["requested"] == meta["arm"]
          and app["mode"] == "nora-photos" and str(meta["build"]) == app["build"]
          and all(meta[k] == app[k] for k in ("mode","run","period","quality")),
          f"wrong Nora metadata {d}")
    from selection import library_for, loaded, climate
    vis=climate(meta,app)
    lib = library_for(p,q,meta["weather"],loaded(lab),vis)
    origin = "A" if arm in ("A","VS","VO","V") else arm
    entry = lab["libs"][("","hardware","daylight","clear_dusk")[lib]]
    check(entry["id"]==lib and entry["loaded"] and entry["origin"] == origin and not entry["note"],
          f"library fallback {d}")
    from gp import SIZES
    size = list(SIZES[q])
    out = list(SIZES[2])
    flight, trace, route = [rows(d/f) for f in ("flight.csv","nora.csv","route218.csv")]
    frames = {}
    whole=ordered_tables((flight,route,trace),q,p,arm,origin,lib,entry["sha256"],lab["resources"],NORA,meta["weather"],visibility=vis,full=loaded(lab))
    selected = 0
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
        if t["shot"]=="1" or (east and 550<=i+1<=579):
            if t["shot"]=="1":
                shot = "Nora-"+f["id"]
                check(shot == NORA[selected], f"wrong shot {shot}")
                selected += 1
            else:
                shot = f"GP-East/frame-{i+1:04d}"
                check(f["id"]=="04" and shot in EAST, "wrong eastern window")
            state = {**f, **t}
            frames[shot] = dict(frame=tick, serial=i+1, library=int(x["library"]),
                library_sha256=x["library_sha256"], resources=x["resources"], camera={k:state[k] for k in
                ("t","scene","x","y","z","yaw","pitch","bank","cx","cy","cz","gear","planar")})
    check(set(frames)==set(NORA+(EAST if east else [])), "missing Nora pose")
    # Build number and aggregate resource count don't identify a committed scene.
    # Require independent publication evidence before treating this as same-generation.
    common = dict(build=app["build"], device=app["model"], os=app["os"], quality=q,
                  scene="Nora", visibility=vis, weather=meta["weather"], rt=1, fx=int(q==1), aircraft="Arc07",
                  replay="Nora219-30Hz", resources=lab["resources"], input=size,
                  output=out, period=p, gpu=app["gpu"], post=lab["post"],
                  apple=lab["libs"]["apple"]["sha256"])
    common["content"]=lab.get("content")
    common["trajectory_sha256"]=fingerprint([x["pose_sha256"] for x in whole])
    check("lock" in meta,"missing frozen build")
    if "lock" in meta:
        device=carrier(d,files,meta,route[0],lab)
        check(device["device"]==common["device"] and device["os"]==common["os"] and
              meta.get("library_sha256") in (None,entry["sha256"]) and
              meta.get("resources") in (None,lab["resources"]),f"metadata drift {d}")
        common.update({k:v for k,v in device.items() if k not in ("device","os")})
    from strata import dispatch
    return dict(run=app["run"], common=common, requested=arm, arm=arm,dispatch=dispatch(whole),
                library_sha256=entry["sha256"], frames=frames, files=files)


def observed_record(d, files, series, given=None):
    observed = None
    if series.startswith("nora") and (d/"nora219.json").exists():
        observed = nora_record(d, files, series=="nora-east")
    elif d.name=="data" and (d.parent/"run.json").exists():
        observed = fixed_record(d, files)
    if observed is not None:
        check(not (d/"m5.json").exists() and not (d/"m5.json").is_symlink(),"manual overlay on original export")
        from gi_protocol import fingerprint
        check(given is None or fingerprint(given)==fingerprint(observed),
              f"manual record contradicts or extends original export {d}")
    return observed


def entry(path, series, shots, plane):
    d = path.resolve(strict=True)
    if (d/"data").is_dir() and not any(d.glob("*.png")):
        d = d/"data"
    names = [s+e for s in shots for e in [".png"]+PLANES[plane]]
    if series=="nora-east":
        names.extend(s+".gp219" for s in EAST)
    files = {name:digest(d/name) for name in names}
    item = {"dir":str(d), "pinned":files}
    side = d/"m5.json"
    if side.is_file():
        given = read_json(side)
        if series=="nora":
            check(set(given["frames"])<=set(NORA+EAST),"unexpected metadata shot")
            given["frames"]={s:given["frames"][s] for s in NORA}
        for k in given["files"]:
            check(k in names or (series=="nora" and k in {s+".gp219" for s in EAST}) or
                  any(k==s+e for s in shots for e in (".gp219",".hit.npy")), "unexpected metadata file")
        given["files"]={k:given["files"][k] for k in names}
        item["record"]=given
    observed = observed_record(d,files,series,item.get("record"))
    if observed is not None:
        item["record"]=observed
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
    parser.add_argument("--gp-registry",type=Path)
    choice=parser.add_mutually_exclusive_group()
    choice.add_argument("--gc3-221",action="store_true",help="221 production A vs GC3 colors only")
    choice.add_argument("--gi220",action="store_true",help="220 production A vs GI colors only")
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
    if args.gc3_221:
        plan["production"]="GC3"
    if args.gi220:
        plan["production"]="GI"
    if args.gp_registry:
        plan["gp_registry"] = read_json(args.gp_registry)
    from verify import manifest
    manifest(dict(plan, A=[{}]*5, B=[] if args.floor else [{}]))
    for key, group in [("A",args.a), ("B",args.b or [])]:
        plan[key] = [entry(path, kind, shots, args.plane) for path in group]
    inventory(plan, args.out.parent)
    save(args.out, plan)


if __name__ == "__main__":
    main()
