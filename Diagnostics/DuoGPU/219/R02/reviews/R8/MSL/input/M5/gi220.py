#!/usr/bin/env python3
"""Build 220 GI / 221 GC3. Four G1 replay directories in A-E G-E A-C G-C order. G is the candidate arm."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

import numpy as np

import gi_protocol as wire
import audit
from gi_protocol import PLANES, HERE
from gp import KINDS, SIZES
from pixels import bounds, location, pair
from prepare import rows
from verify import NORA, EAST, EFFECTS, check, digest, png, read_json, save

COLUMNS="id period scene t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather".split()
NORA_COLUMNS="cx cy cz gear shot aircraft throttle planar".split()
FIELDS=("winner","primitive","distance_f32","material_f32")
A1=Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1")


def run(path,plane,shots,east,seen,variant):
    build=wire.BUILDS[variant]
    d=path.resolve(strict=True)
    if (d/"data").is_dir():
        d=d/"data"
    check(not d.is_symlink() and d.is_dir(),f"bad data directory {d}")
    nora=shots==NORA
    check(not (d/"m5.json").exists(),"manual overlay on original GP export")
    count=690 if nora else len(shots)
    kinds=(".png",".gp219",".gp219.json")
    expected={s+ext for s in shots for ext in kinds}
    actual={p.name for p in d.iterdir() if p.name.lower().endswith(kinds)}
    if east:
        folder=d/"GP-East"
        check(folder.is_dir() and not folder.is_symlink(),f"missing GP-East {d}")
        expected.update(s+ext for s in EAST for ext in kinds[1:])
        actual.update("GP-East/"+p.name for p in folder.iterdir() if p.name.lower().endswith(kinds))
    check(actual==expected,f"{plane} missing={sorted(expected-actual)} extra={sorted(actual-expected)}")
    hashes={}
    for key in sorted(expected):
        p=d/key
        check(p.is_file() and not p.is_symlink(),f"missing original {p}")
        inode=(p.stat().st_dev,p.stat().st_ino)
        check(inode not in seen,f"reused plane file {p}")
        seen.add(inode)
        hashes[key]=digest(p)
    extra=["flight.csv","route218.csv"]+(["nora219.json","nora.csv"] if nora else [])
    tag=d/("nora219.json" if nora else "photos219.json")
    check(not tag.is_symlink() and (not tag.exists() or tag.is_file()),"invalid app receipt")
    if not nora and tag.exists():
        extra.append(tag.name)
    for key in extra:
        check(not (d/key).is_symlink(),f"aliased metadata {key}")
        hashes[key]=digest(d/key)
    tables=[rows(d/name,count) for name in ("flight.csv","route218.csv")]
    tables.append(rows(d/"nora.csv") if nora else [])
    app=read_json(tag) if tag.is_file() else None
    check(not tag.exists() or type(app) is dict,"invalid app receipt")
    launch=d.parent/"run.json"
    meta=read_json(launch)
    mode="nora-photos" if nora else "photos"
    check(str(meta["build"])==str(build) and meta["mode"]==mode and meta["arm"]=="GP"
          and meta["model"]=="Arc07" and meta["weather"]==0 and not meta.get("recovery",False)
          and re.fullmatch("[0-9a-f]{64}",meta["lock"]),f"expected build {build} GP {d}")
    if nora:
        audit.nora_status(meta,app)
        audit.nora_crc(d,app)
    check(meta["ids"]==([s[-2:] for s in shots] if nora else shots),"shot list mismatch")
    from launch import arguments,export_hashes,check_logged_rt,check_app
    arguments(meta)
    args=meta["args"]
    check(args.count("--experiment219")==1 and args[args.index("--experiment219")+1]=="GP"
          and "--meter-recover" not in args and args.count("--gp219-east-window")==int(east),
          "wrong experiment, recovery or east-window launch")
    check(meta["plane"]==plane and args.count("--gp219-plane")==1 and
          args[args.index("--gp219-plane")+1]==plane and re.fullmatch("[a-f0-9]{64}",meta["plane_sha"]),
          "wrong launch plane")
    check(("--gp219-east-window" in args)==east==((d/"GP-East").is_dir()),"east-window mismatch")
    log=d.parent/"launch.log"
    logtext=log.read_text(errors="replace")
    check("Duo219 stale" not in logtext and "Duo219 requested=GP actual=GP " in logtext
          and "GP:"+meta["plane_sha"] in logtext,"wrong launch log")
    summaries=[audit.launch_summary(log)]
    identity=dict(build=str(build),mode=mode,period=meta.get("period"),quality=meta["quality"],
                  lock=meta.get("lock"),weather=meta["weather"])
    if nora:
        identity.update({k:app[k] for k in ("gpu","model","os")})
        identity.update(post=app["lab"].get("post"), apple=app["lab"]["libs"].get("apple",{}).get("sha256"))
    receipt=d.parent/"complete.json"
    rec=read_json(receipt)
    check(rec["run"]==meta["run"] and rec["hashes"]["run.json"]==digest(launch)
          and rec["hashes"]["launch.log"]==digest(log)
          and all(rec["hashes"]["data/"+k]==h for k,h in hashes.items()),"stale complete.json")
    export_hashes(d,rec,known={"data/"+k:h for k,h in hashes.items()})
    from selection import climate,loaded
    vis=check_app(d,meta,app) if app is not None else climate(meta,None)
    identity["visibility"]=vis
    identity["rt_log"]=check_logged_rt(log,app["lab"] if app else None)
    dev=audit.devices(d.parent,meta,rec)
    identity["device"]=dev
    if app is not None:
        check(dev["product"]==app["model"] and dev["os"]==app["os"],"app device mismatch")
    x=tables[1][0]
    # A fixed capture may lack the app sidecar. Its per-command lab is checked
    # by validate(). Never turn it into an app receipt or a Nora flag.
    lab=app["lab"] if app is not None else read_json(d/(shots[0]+".gp219.json"))["lab"]
    if not nora and app is not None:
        check(wire.summary(lab)==summaries[0] and lab["resources"]==x["resources"] and
              lab["post"]==wire.POST and lab["table"]=="on","photo lab/log conflict")
    trajectory=audit.ordered_tables(tables,meta["quality"],meta["period"],"GP","GP",int(x["library"]),
                                    meta["plane_sha"],x["resources"],shots,meta["weather"],
                                    visibility=vis,full=loaded(lab))
    export={k:digest(d.parent/k) for k in ("run.json","before.json","after.json","launch.log","complete.json")}
    return dict(summary=summaries[0],path_sha256=audit.g1_path(tables),dir=str(d),plane=plane,run=meta["run"],files=hashes,identity=identity,
                trajectory=trajectory,export=export,sealed_export=True,tables=tables,app=app,nora=nora,
                app_receipt=tag.name if app is not None else None,
                plane_sha=meta.get("plane_sha"),requested_sha=meta.get("library_sha256"),
                requested_resources=meta.get("resources"))


def read_frame(r,shot,table):
    path=Path(r["dir"])/(shot+".gp219")
    a,h,crc=wire.words(path,r["plane"],table)
    check(h["run"]==r["run"] and bool(h["nora"])==r["nora"],"wrong capture group")
    meta=wire.validate(path,h,table,r["tables"],r["app"],r["summary"])
    from launch import check_logged_rt
    check_logged_rt(Path(r["dir"]).parent/"launch.log",read_json(path.with_suffix(".gp219.json"))["lab"])
    check(meta["payload_crc32"]==crc,"receipt CRC mismatch")
    i=meta["serial"]-1
    flight,route,trace=r["tables"]
    pose={k:flight[i][k] for k in COLUMNS}
    if trace:
        pose.update({k:trace[i][k] for k in NORA_COLUMNS})
    check(all(math.isfinite(float(v)) for k,v in pose.items() if k not in ("scene","aircraft")),
          "nonfinite pose")
    ident=r["identity"]
    check(r["plane_sha"] in (None,meta["library_sha256"]) and
          r["requested_sha"] in (None,meta["library_sha256"]) and
          r["requested_resources"] in (None,meta["resources"]),"wrong requested library or resources")
    check(ident["visibility"]==meta["visibility"],"Globals visibility conflict")
    check(ident["quality"]==meta["quality"] and ident["period"] in (None,meta["period"]) and
          ident["weather"]==int(pose["weather"]),"launch vs capture mismatch")
    check(r["trajectory"][i]["resources"]==meta["resources"],"wrong trajectory resources")
    bind_frame(r,meta)
    meta["camera"]=pose
    bound=bool(meta["scene_snapshot_id"])
    check(r.setdefault("snapshot_bound",bound)==bound,"changed snapshot protocol within one export")
    if meta["variant"]=="GC3" and not bound:
        check(r.setdefault("installed",(meta["installed_serial"],meta["trace_generation"]))==
              (meta["installed_serial"],meta["trace_generation"]),"stale or replaced scene generation")
    if meta.get("scene_snapshot_id"):
        key=(meta["installed_serial"],meta["trace_generation"])
        previous=r.setdefault("snapshot_bindings",{}).setdefault(meta["scene_snapshot_id"],key)
        check(previous==key,"scene snapshot reused for different installed Trace")
    return a,meta


def bind_frame(run,meta):
    key=tuple(meta[k] for k in ("run","recorded_epoch","content","seal","resources","library","library_sha256","town","town_sha256"))
    check(run.setdefault("binding",key)==key,"changed run or active library")


def validate_pair(energy,material,side,limits=None):
    e,c=energy[...,0],material[...,0]
    check((e>>28==14).all() and (c>>28==12).all(),side+" wrong E/C payload")
    mismatch=(e^c)!=0x20000000
    if mismatch.any():
        raise ValueError(f"{side} E/C winner mismatch at {location(mismatch)}")
    k=(e>>24)&15
    check((k<7).all(),side+" overflow or water bit in glass payload")
    check(not ((k<2)&(((e&0xffffff)!=0)|(energy[...,1]!=0)|(material[...,1]!=0))).any(),
          side+" dirty no-ray or miss")
    dist=energy[...,1].view("<f4")
    tag=material[...,1].view("<f4")
    check(np.isfinite(dist).all() and np.isfinite(tag).all() and
          not ((k>=2)&((dist<=0)|(tag<0)|(tag>=16777216))).any() and
          not ((k==5)&(tag<.5)).any() and not ((k==6)&~((tag==1)|(tag==2)|(tag==3))).any(),
          side+" invalid distance or material/terrain tag")
    if limits is not None:
        ids=e&0xffffff
        surfaces=(k>=2)&(k<=5)
        check(not ((k>=2)&(dist>12600)).any() and
              not ((k==6)&((ids>=limits[1])|(dist<6))).any() and
              not ((k==5)&((ids>=limits[0])|(dist>=1100))).any() and
              not (surfaces&((tag<65536)|(tag!=np.floor(tag)))).any() and
              not ((k>=2)&(k<5)&((tag<131072)|(tag>=196608)|(ids>=limits[2]))).any(),"GC3 tag or ray range")
    return k


def decode(arrays,xy,variant="GI"):
    x,y=xy
    check(0<=x<arrays[0].shape[1] and 0<=y<arrays[0].shape[0],"outside native raster")
    out=dict(x=x,y=y)
    for side,e,c in (("A",arrays[0],arrays[2]),(variant,arrays[1],arrays[3])):
        code=int(e[y,x,0])
        k=(code>>24)&15
        out[side]=dict(kind=KINDS[k],primitive=code&0xffffff if k>=2 else None,
                       distance=float(e[y,x,1].view("<f4")),material=float(c[y,x,1].view("<f4")),
                       E=e[y,x].tolist(),C=c[y,x].tolist())
    return out


def compare(arrays,out,shot,xy=None,primitive=None,winner=None,variant="GI",limits=None):
    ae,ge,ac,gc=arrays
    ka=validate_pair(ae,ac,"A",limits)
    kb=validate_pair(ge,gc,variant,limits)
    row=dict(histogram={arm:np.bincount(k.ravel(),minlength=7).tolist()
                        for arm,k in (("A",ka),(variant,kb))})
    flags=np.zeros(ka.shape,np.uint8)
    row["fields"]={}
    for i,mask in enumerate((ka!=kb, ((ae[...,0]^ge[...,0])&0xffffff)!=0,
                             ae[...,1]!=ge[...,1], ac[...,1]!=gc[...,1])):
        flags[mask]|=1<<i
        row["fields"][FIELDS[i]]=int(mask.sum())
    row.update(pixels=int(np.count_nonzero(flags)),bbox_xyxy=bounds(flags))
    if row["pixels"]:
        y,x=np.unravel_index((flags!=0).argmax(),flags.shape)
        row["first"]=decode(arrays,[int(x),int(y)],variant)
        row["mask"]=shot.replace("/","-")+".gi.npz"
        np.savez_compressed(out/row["mask"],fields=flags)
    if xy is not None:
        row["at"]=decode(arrays,xy,variant)
    if primitive is not None:
        check(winner in range(2,7) and 0<=primitive<=0xffffff,"invalid winner/24-bit ID")
        row["lookup"]={}
        for side,k,values in (("A",ka,ae),(variant,kb,ge)):
            m=(k==winner)&((values[...,0]&0xffffff)==primitive)
            row["lookup"][side]=dict(pixels=int(m.sum()),bbox=bounds(m),first=location(m))
    return row


def publication(data,runs,frames):
    check(data["variant"]==next(iter(frames.values()))["headers"]["A-E"]["variant"] and str(data["build"])==runs[0]["identity"]["build"] and
          re.fullmatch("[0-9a-f]{64}",data["package_sha256"]) and
          set(data["runs"])==set(PLANES),"invalid publication manifest")
    for r in runs:
        record=data["runs"][r["plane"]]
        check(record["package_sha256"]==data["package_sha256"] and record["run"]==r["run"] and
              record["files"]==r["files"] and set(record["frames"])==set(frames),
              "unbound package, files or incomplete published frames")
    epoch_by_serial=[]
    for shot,frame in sorted(frames.items(),key=lambda item:item[1]["serial"]):
        tokens=set()
        epochs=set()
        for plane in PLANES:
            f=data["runs"][plane]["frames"][shot]
            token=f["snapshot"]
            check(isinstance(token,str) and token.strip() and
                  f["inputs_sha256"]==frame["headers"][plane]["inputs_sha256"] and
                  set(f["published"])>=set(EFFECTS) and all(v==token for v in f["published"].values()),
                  f"{shot} unpublished or stale {plane}")
            tokens.add(token)
            declared=wire.epoch(f)
            observed=frame["headers"][plane]["recorded_epoch"]
            check(observed is not None and declared is not None and tuple(observed)==declared,
                  "missing or conflicting command/callback epoch")
            check(frame["headers"][plane].get("scene_snapshot_id")==token,
                  "published snapshot not bound to recorded scene/Trace")
            epochs.add(declared)
        check(len(tokens)==len(epochs)==1,shot+" cross-generation replay")
        epoch_by_serial.append(epochs.pop())
    check(len(set(epoch_by_serial))==1,"changed epoch within capture")


def verify_gi(paths,out,shots,table,east=False,xy=None,primitive=None,winner=None,published=None,pair_dir=None,allow_empty_night=False,m1_dir=None):
    check(len(paths)==4 and len(set(shots))==len(shots) and shots and
          (shots==NORA or (not east and all(re.fullmatch("[0-9]{2}",v) for v in shots))),
          "four GI groups and explicit shot coverage required")
    seen=set()
    variant=wire.variant_of(table)
    runs=[run(path,name,shots,east,seen,variant) for path,name in zip(paths,PLANES)]
    check(len({r["dir"] for r in runs})==len({r["run"] for r in runs})==4,"reused capture")
    check(all(r["identity"]==runs[0]["identity"] for r in runs),"different build/device/period/quality")
    check(len({r["sealed_export"] for r in runs})==1,"mixed export receipts")
    result=dict(variant=variant,build=wire.BUILDS[variant],source=wire.SOURCES[variant],timeline=audit.timeline(runs),registry=table,runs=runs,frames={},
                fields=FIELDS,kinds=KINDS[:7],review=[],reject=[],invalid=[],release_approved=False,package_approved=False)
    if not runs[0]["nora"]:
        for r in runs:
            if r["app_receipt"] is None:
                result["review"].append(r["plane"]+" missing photos219.json, app CRC and end state")
    if m1_dir is not None:
        from proof import planes
        try:
            result["static_receipts"]=planes(m1_dir,variant,table)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            result["invalid"].append("M1: "+str(exc))
    result["allow_empty_night"]=allow_empty_night
    result["review"].append("no independently authenticated package and effect publication")
    result["dispatch_variation_rows"]=sum(bool(r["dispatch_differences"]) for r in result["timeline"])
    if not result.get("static_receipts"):
        result["review"].append("no complete frozen R5 M1 receipt set")
    if not runs[0]["sealed_export"] or "device" not in runs[0]["identity"]:
        result["review"].append("missing complete export or device evidence")
    def compare_one(shot):
        data=[read_frame(r,shot,table) for r in runs]
        arrays=[x[0] for x in data]
        headers.update({m["plane"]:m for _,m in data})
        common=("w","h","serial","shot","period","t","library","resources","quality","streaming",
                "planar","town","inputs_sha256","trace_generation","camera","nora","content","recorded_epoch")
        drift=[k for k in common if any(m[k]!=headers["A-E"][k] for m in headers.values())]
        if drift:
            raise ValueError("mismatch "+",".join(drift))
        for key in ("run","library_sha256","town_sha256"):
            check(len({m[key] for m in headers.values()})==4,shot+" reused "+key)
        try:
            row=compare(arrays,out,shot,xy,primitive,winner,variant,
                        headers["A-E"]["limits"] if variant=="GC3" else None)
        except ValueError as exc:
            raise ValueError(f"{shot} {exc}") from exc
        row["headers"]=headers
        result["frames"][shot]=row
        if row["pixels"]:
            result["reject"].append(shot+" A/"+variant+" hit or material difference")
        if shot in shots:
            colors=[png(r,shot,SIZES[2]) for r in runs]
            row["rgba"]=[pair(colors[i],colors[j],PLANES[i],PLANES[j])
                         for i,j in ((0,1),(2,3),(0,2),(1,3))]
            if any(p["pixels"] for p in row["rgba"]):
                result["reject"].append(shot+" RGBA differs; inspect five-repeat color floor")
            del colors
        audit.mark(result,row,shot)
    for shot in shots+(EAST if east else []):
        headers={}
        try:
            compare_one(shot)
        except (ValueError,KeyError,IndexError,TypeError,OSError,OverflowError) as exc:
            reason=shot+" "+str(exc)
            result["invalid"].append(reason)
            serial=(wire.SHOTS[NORA.index(shot)]+61 if shot in NORA else
                    int(shot[-4:]) if shot in EAST else shots.index(shot)+1)
            frame=result["timeline"][serial-1]
            status="ROLLBACK_A" if any(v.startswith(shot+" ") for v in result["reject"]) else "INVALID"
            frame.update(shot=shot,status=status,conflicts=[reason],evidence_grade="INCOMPLETE")
            row=result["frames"].setdefault(shot,dict(headers=headers))
            row.update(frame)
            row["observed_input_digests"]={p:h["inputs_sha256"] for p,h in headers.items()}
    try:
        for r in runs:
            del r["app"],r["tables"],r["trajectory"]
            check(all(digest(Path(r["dir"]).parent/k)==h for k,h in r["export"].items()),"export changed")
            check(all(digest(Path(r["dir"])/k)==h for k,h in r["files"].items()),"source changed during check")
        if pair_dir:
            audit.check_pair(pair_dir,result)
        if published is not None:
            publication(published,runs,result["frames"])
            result["publication_sha256"]=wire.fingerprint(published)
    except (ValueError,KeyError,IndexError,TypeError,OSError) as exc:
        result["invalid"].append("export, archive or publication: "+str(exc))
    code=1 if result["reject"] else 2
    result["status"]="ROLLBACK_A" if result["reject"] else ("INVALID" if result["invalid"] else "REVIEW_REQUIRED")
    result["evidence_grade"]="INCOMPLETE" if result["invalid"] else "DIAGNOSTIC_ONLY"
    for f in result["timeline"]:
        if not all(r["app_receipt"] for r in runs):
            f["evidence_grade"]="INCOMPLETE"
            if f.get("shot"):
                result["frames"][f["shot"]]["evidence_grade"]="INCOMPLETE"
        for r in runs:
            (f["proved"] if r["app_receipt"] else f["missing"]).append(
                r["plane"]+".app_identity_crc_end_state")
        (f["proved"] if result.get("static_receipts") else f["missing"]).append("M1.five_slot_receipts")
        if f.get("shot"):
            result["frames"][f["shot"]]["proved"]=f["proved"]
            result["frames"][f["shot"]]["missing"]=f["missing"]
    result["coverage"]=dict(planned=len(shots)+(len(EAST) if east else 0),
                            retained=len(result["frames"]),
                            statuses=dict(Counter(r["status"] for r in result["frames"].values())),
                            app_receipts=sum(bool(r["app_receipt"]) for r in runs),expected_app_receipts=4)
    if result["coverage"]["app_receipts"]!=4:
        result["evidence_grade"]="INCOMPLETE"
    audit.ledger(out/"frames.csv",result)
    return result,code


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--variant",choices=list(wire.BUILDS),default="GI")
    p.add_argument("--gi-json",type=Path,default=None)
    p.add_argument("--gi-deltas",type=Path,default=None)
    p.add_argument("--build",type=int)
    p.add_argument("--allow-empty-night",action="store_true")
    p.add_argument("--pair-dir",type=Path)
    p.add_argument("--m1-dir",type=Path)
    p.add_argument("--g3-dir",type=Path,help="also pin inplace.py, sibling and GI registries")
    p.add_argument("--a1",type=Path,default=A1)
    p.add_argument("--prove-only",action="store_true")
    shots=p.add_mutually_exclusive_group()
    shots.add_argument("--east",action="store_true",help="all 5 Nora images and 29 extra eastern poses")
    shots.add_argument("--shots",nargs="+",help="explicit complete fixed shot IDs, e.g. 21")
    p.add_argument("--xy",type=int,nargs=2)
    p.add_argument("--primitive",type=int)
    p.add_argument("--winner",type=int)
    p.add_argument("--published",type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("runs",nargs="*",type=Path,help="A-E G-E A-C G-C directories, in order")
    a=p.parse_args(argv)
    if len(a.runs)!=(0 if a.prove_only else 4):
        p.error("use four GI captures or --prove-only with no captures")
    a.out.mkdir()
    try:
        check(a.build in (None,wire.BUILDS[a.variant]),"wrong build for variant")
        family=wire.family(a.gi_json,a.gi_deltas,a.g3_dir,a.variant)
        table=wire.prove(a.a1,family)
        if a.prove_only:
            report=dict(status="SOURCE_ONLY",variant=a.variant,pins=wire.SOURCES[a.variant],registry=table,
                        a1=str(a.a1),g3_dir=str(a.g3_dir) if a.g3_dir else None,release_approved=False)
            code=0
        else:
            report,code=verify_gi(a.runs,a.out,a.shots or NORA,table,a.east,a.xy,a.primitive,a.winner,
                                  read_json(a.published) if a.published else None,a.pair_dir,a.allow_empty_night,a.m1_dir)
    except Exception as e:
        from selection import Missing
        report=dict(status="INCOMPLETE" if isinstance(e,Missing) else "INVALID",variant=a.variant,
                    attempted_planes=[dict(plane=k,root=str(v)) for k,v in zip(PLANES,a.runs)],
                    expected_shots=[] if a.prove_only else (a.shots or NORA)+(EAST if a.east else []),
                    error=f"{type(e).__name__}: {e}",
                    evidence_grade="INCOMPLETE",missing=["complete_inventory_or_validated_inputs"],
                    package_approved=False,release_approved=False)
        code=2
    save(a.out/"report.json",report)
    print(report["status"],report.get("error",""),a.out/"report.json")
    return code


if __name__=="__main__":
    sys.exit(main())
