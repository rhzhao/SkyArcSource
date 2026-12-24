#!/usr/bin/env python3
"""Offline archive inventory and same-state Nora colors. Never process stage timings."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

import audit
from gi_protocol import fingerprint
from gp import SIZES, library_for
from selection import loaded
from launch import arguments, check_app, check_logged_rt, export_hashes
from prepare import carrier, fixed_record, nora_record, rows
from strata import compare, differences, key
from verify import NORA, check, digest, png, read_json, save


def stage(d,meta):
    app=read_json(d/"nora219.json")
    check(meta.get("mode")=="nora-stages" and type(meta.get("weather")) is int,"stage mode or weather")
    check(fingerprint(meta)==fingerprint(read_json(d.parent/"run.json")),"stage metadata differs from export")
    audit.nora_status(meta,app)
    check_app(d,meta,app)
    check(meta["ids"]==[s[-2:] for s in NORA] and not any(d.rglob("*.png")),
          "ambiguous stage inventory")
    tables=[rows(d/k) for k in ("flight.csv","route218.csv","nora.csv")]
    first=tables[1][0]
    files={k:digest(d/k) for k in ("stages.csv","nora219.json","nora.csv")}
    carrier(d,files,meta,first,app["lab"])
    arm=meta["arm"]
    origin="A" if arm in ("A","VS","VO","V") else arm
    q,p=meta["quality"],meta["period"]
    lib=library_for(p,q,meta["weather"],loaded(app["lab"]))
    audit.ordered_tables(tables,q,p,arm,origin,lib,first["library_sha256"],
                         first["resources"],NORA,meta["weather"],stage=True)
    return dict(grade="STAGE_TELEMETRY_ONLY",weather=meta["weather"],library=lib,frames="NOT_APPLICABLE",rows=690,
                proved=["sealed_files","app_crc","observed_route","cross_table_identity","no_shots"],
                missing=["independent_selection_rule","color","hits","publication"])


def historical_fixed(d,meta):
    # No app sidecar in 220/221 fixed archives. Read what exists without inventing defaults.
    root=d.parent
    receipt=read_json(root/"complete.json")
    check(receipt["run"]==meta["run"] and meta["mode"]=="photos","fixed run mismatch")
    arguments(meta)
    export_hashes(d,receipt)
    audit.devices(root,meta,receipt)
    shots=meta["ids"]
    check(shots and len(shots)==len(set(shots)) and set(p.stem for p in d.glob("*.png"))==set(shots),
          "fixed image inventory mismatch")
    flight,route=[rows(d/k,len(shots)) for k in ("flight.csv","route218.csv")]
    q,p,arm=meta["quality"],meta["period"],meta["arm"]
    h=route[0]["library_sha256"]
    origin="A" if arm in ("A","VS","VO","V") else arm
    app=read_json(d/"photos219.json") if (d/"photos219.json").is_file() else {}
    if (p,q)==(3,1) and loaded(app.get("lab")) is None:
        return dict(grade="INCOMPLETE",missing=["lab.libs.nocturnal.loaded"],shots=shots)
    audit.ordered_tables((flight,route,[]),q,p,arm,origin,library_for(p,q,meta["weather"],loaded(app.get("lab"))),
                         h,route[0]["resources"],shots,meta["weather"])
    log=root/"launch.log"
    check_logged_rt(log)
    # Route, launch, post, apple and all loaded libraries are independently matched.
    # Do not construct a fictional app receipt or copy a neighboring Nora receipt.
    from launch import library_set
    from gi_protocol import LIBS,summary
    _,expected=library_set(meta)
    libs={name:dict(sha256=expected[str(i)],origin=origin,note="") for i,name in enumerate(LIBS,1)}
    libs["night"]=dict(origin="-",sha256="",note="")
    check(h==expected[route[0]["library"]] and audit.launch_summary(log)==summary(dict(
          requested=arm,actual=arm,libs=libs,resources=route[0]["resources"])),"wrong fixed launch")
    if (d/"photos219.json").exists():
        fixed_record(d,{s+".png":digest(d/(s+".png")) for s in shots})
    return dict(grade="FIXED_RECORD_ONLY",shots=shots,
                proved=["device","route","pose_rows","sealed_png_inventory","launch_rt"],
                missing=["app_crc_or_independent_attestation","publication","hits","same_state_color"]
                  +([] if (d/"photos219.json").exists() else ["photos219.json","app_end_state","app_gpu"]))


def inspect(root,build,records,ledger,seen):
    path=root/"run.json"
    m=read_json(path)
    d=root/"data"
    label=str(root.relative_to(root.parents[1]))
    item=dict(arm=m["arm"],label=label,mode=m["mode"],period=m["period"],quality=m["quality"],
              run=m["run"],run_sha256=digest(path))
    ledger.append(item)
    check(str(m["build"])==str(build) and not root.is_symlink() and not path.is_symlink(),"wrong build or alias")
    check(not (d/"m5.json").exists() and not (root/"m5.json").exists(),"manual overlay")
    if not (root/"complete.json").is_file():
        item.update(grade="INCOMPLETE",missing=["complete.json"])
        return
    item["complete_sha256"]=digest(root/"complete.json")
    if m["arm"]=="GP":
        item.update(grade="GP_SEPARATE",scope="GI" if build==220 else "GC3")
    elif m["mode"]=="nora-stages":
        item.update(stage(d,m))
    elif m["mode"]=="photos":
        item.update(historical_fixed(d,m))
    elif m["mode"]=="nora-photos":
        files={s+".png":digest(d/(s+".png")) for s in NORA}
        rec=nora_record(d,files)
        check(rec["run"] not in seen,"duplicate run ID")
        for filename in files:
            f=(d/filename).stat()
            check((f.st_dev,f.st_ino) not in seen,"reused PNG inode")
            seen.add((f.st_dev,f.st_ino))
        seen.add(rec["run"])
        common=rec["common"]
        # All setting, resource, device and trajectory fields must be identical.
        k=fingerprint(common)
        item.update(grade="NORA_INPUT_ONLY",group=k,files=files,library_sha256=rec["library_sha256"],
                    motion=m.get("motion219"),series="Nora-01..05")
        records[k].append(dict(label=label,dir=str(d),files=files,record=rec))
    else:
        raise ValueError("unregistered series")
    check(digest(path)==item["run_sha256"] and digest(root/"complete.json")==item["complete_sha256"],
          "run changed while reading")


def group(items):
    labels=[r["label"] for r in items]
    recs=[r["record"] for r in items]
    out=dict(common=recs[0]["common"],labels=labels,arms=[r["arm"] for r in recs],
             dispatch_columns=["streaming","uploads","charged","skips","cumulative_uploads","cumulative_charged"],
             dispatch_differences=differences(recs),shots={})
    for shot in NORA:
        refs=[]
        candidates=[]
        sources={}
        for run in items:
            r=run["record"]
            h=r["files"][shot+".png"]
            sources.setdefault(h,run)
            (refs if r["arm"]=="A" else candidates).append((run["label"],key(r,shot),h))
        # File SHA verified separately for every occurrence. Decode one copy per
        # unique byte sequence within this shot, never an unobserved substitute.
        images={h:png(src,shot,SIZES[2]) for h,src in sources.items()}
        result=compare(refs,candidates,images.__getitem__)
        result.update(serial=recs[0]["frames"][shot]["serial"],
                      observations=[dict(label=k,key=v,sha256=h) for k,v,h in refs+candidates])
        out["shots"][shot]=result
    return out


def collect(root,build):
    groups=defaultdict(list)
    ledger=[]
    seen=set()
    for path in sorted(root.glob("*/*/run.json")):
        count=len(ledger)
        try:
            inspect(path.parent,build,groups,ledger,seen)
        except (ValueError,TypeError,IndexError,KeyError,OSError) as exc:
            if len(ledger)==count:
                ledger.append(dict(label=str(path.relative_to(root))))
            ledger[-1].update(grade="INVALID",reason=str(exc))
    check(ledger and groups,"no usable Nora groups")
    computed={k:group(v) for k,v in groups.items()}
    outcomes=defaultdict(Counter)
    for info in computed.values():
        arms=dict(zip(info["labels"],info["arms"]))
        for shot in info["shots"].values():
            for x in shot["comparisons"]:
                outcomes[arms[x["run"]]][x["status"]]+=1
    status="ROLLBACK_A" if any(v["ROLLBACK_A"] for v in outcomes.values()) else (
        "INVALID" if any(r["grade"]=="INVALID" for r in ledger) else "REVIEW_REQUIRED")
    return dict(build=build,root=str(root),status=status,package_approved=False,release_approved=False,
                missing=["physical_page_ids","published_snapshot","hits","independent_package"],
                totals=dict(Counter(r["grade"] for r in ledger)),outcomes=dict(outcomes),
                inventory=ledger,groups=computed)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--frames",type=Path)
    mode.add_argument("--plan",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir()
    if a.plan:
        from verify import verify
        plan=read_json(a.plan)
        check(plan.get("production") and plan["series"]=="nora" and plan["plane"]=="color",
              "a frozen production Nora plan is required")
        report,code=verify(plan,a.plan.parent,a.out,summary=True)
        save(a.out/"stratified.json",report)
        return code
    rc=2
    for build in [220,221]:
        r=collect(a.frames/f"b{build}"/"images",build)
        save(a.out/f"{build}.json",r)
        if r["status"]=="ROLLBACK_A":
            rc=1
        print(build,r["status"],r["totals"],r["outcomes"],flush=True)
    return rc


if __name__=="__main__":
    sys.exit(main())
