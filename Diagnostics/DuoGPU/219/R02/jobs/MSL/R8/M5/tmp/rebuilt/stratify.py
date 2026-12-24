#!/usr/bin/env python3
"""Offline archive inventory and same-state Nora colors. Never process stage timings."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

import audit
from gi_protocol import fingerprint
from gp import SIZES, library_for
from selection import loaded, Missing
from launch import arguments, check_app, check_logged_rt, export_hashes
from prepare import carrier, fixed_record, nora_record, rows
from strata import compare, differences, key
from verify import NORA, check, digest, png, read_json, save


def stage(d,meta):
    app=read_json(d/"nora219.json")
    check(meta.get("mode")=="nora-stages" and type(meta.get("weather")) is int,"stage mode or weather")
    check(fingerprint(meta)==fingerprint(read_json(d.parent/"run.json")),"stage metadata differs from export")
    audit.nora_status(meta,app)
    vis=check_app(d,meta,app)
    check(meta["ids"]==[s[-2:] for s in NORA] and not any(d.rglob("*.png")),
          "ambiguous stage inventory")
    tables=[rows(d/k) for k in ("flight.csv","route218.csv","nora.csv")]
    first=tables[1][0]
    files={k:digest(d/k) for k in ("stages.csv","nora219.json","nora.csv")}
    arm=meta["arm"]
    origin="A" if arm in ("A","VS","VO","V") else arm
    q,p=meta["quality"],meta["period"]
    full=loaded(app["lab"])
    lib=library_for(p,q,meta["weather"],full,vis)
    audit.ordered_tables(tables,q,p,arm,origin,lib,first["library_sha256"],
                         first["resources"],NORA,meta["weather"],stage=True,visibility=vis,full=full)
    carrier(d,files,meta,first,app["lab"])
    return dict(grade="STAGE_TELEMETRY_ONLY",visibility=vis,weather=meta["weather"],library=lib,frames="NOT_APPLICABLE",rows=690,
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
    from selection import visibility
    vis=visibility(meta)
    for f,r in zip(flight,route):
        check(type(meta.get("weather")) is int and meta["weather"] in range(3)
              and f["weather"]==str(meta["weather"]),"historical weather conflict")
        actual=visibility(f,r,csv=True)
        check(actual is None or vis is None or actual==vis,"historical visibility conflict")
    q,p=meta["quality"],meta["period"]
    if (d/"photos219.json").exists():
        rec=fixed_record(d,{s+".png":digest(d/(s+".png")) for s in shots})
        return dict(grade="FIXED_RECORD_ONLY",shots=shots,visibility=rec["common"]["visibility"],
                    proved=["device","route","pose_rows","sealed_png_inventory","launch_rt","app_crc"],
                    missing=["publication","hits","same_state_color","independent_attestation"])
    check_logged_rt(root/"launch.log")
    missing=["photos219.json","app_end_state","app_gpu","app_crc","app_weather","app_visibility",
             "publication","hits","same_state_color","selection"]
    if (p,q)==(3,1):
        missing.append("lab.libs.nocturnal.loaded")
    return dict(grade="INCOMPLETE",shots=shots,proved=["device","sealed_png_inventory","launch_rt"],
                missing=missing)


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
        variant="GI" if build==220 else "GC3"
        item.update(grade="GP_SEPARATE",scope=variant)
        if m["mode"]=="photos":
            import gi220
            from gi_protocol import family
            check(m["plane"] in gi220.PLANES,"unknown GP plane")
            if not (d/"photos219.json").is_file():
                item.update(grade="INCOMPLETE",missing=["photos219.json","app_crc","app_end_state"])
            run=gi220.run(d,m["plane"],m["ids"],False,set(),variant)
            table=family(variant=variant)[0]
            for shot in m["ids"]:
                gi220.read_frame(run,shot,table)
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
    roots={p.parent for p in root.glob("*/*/run.json")}
    roots.update(p.parent for p in root.glob("*/*/complete.json"))
    roots.update(p.parent for p in root.glob("*/*/data") if p.is_dir())
    for folder in sorted(roots):
        path=folder/"run.json"
        count=len(ledger)
        try:
            inspect(path.parent,build,groups,ledger,seen)
        except Missing as exc:
            ledger[-1].update(grade="INCOMPLETE",missing=ledger[-1].get("missing",[])+[str(exc)])
        except (ValueError,TypeError,IndexError,KeyError,OSError) as exc:
            if len(ledger)==count:
                ledger.append(dict(label=str(path.relative_to(root))))
            ledger[-1].update(grade="INVALID",reason=str(exc))
    check(ledger,"empty inventory")
    computed={}
    errors={}
    for k,items in groups.items():
        try:
            computed[k]=group(items)
        except (ValueError,TypeError,IndexError,KeyError,OSError) as exc:
            errors[k]=str(exc)
            for item in ledger:
                if item.get("group")==k:
                    item.update(grade="INVALID",reason=str(exc))
    outcomes=defaultdict(Counter)
    for info in computed.values():
        arms=dict(zip(info["labels"],info["arms"]))
        for shot in info["shots"].values():
            for x in shot["comparisons"]:
                outcomes[arms[x["run"]]][x["status"]]+=1
    status="ROLLBACK_A" if any(v["ROLLBACK_A"] for v in outcomes.values()) else (
        "INVALID" if any(r["grade"]=="INVALID" for r in ledger) else
        "INCOMPLETE" if not groups or any(r["grade"]=="INCOMPLETE" for r in ledger) else "REVIEW_REQUIRED")
    return dict(build=build,root=str(root),status=status,package_approved=False,release_approved=False,
                missing=["physical_page_ids","published_snapshot","hits","independent_package"],
                totals=dict(Counter(r["grade"] for r in ledger)),outcomes=dict(outcomes),
                inventory=ledger,groups=computed,group_errors=errors,planned=len(roots))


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
