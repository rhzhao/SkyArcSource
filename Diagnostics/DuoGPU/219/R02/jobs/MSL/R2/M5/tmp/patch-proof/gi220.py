#!/usr/bin/env python3
"""Build 220 only. Four G1 replay directories in A-E G-E A-C G-C order. G means GI."""
import argparse
import json
import math
from pathlib import Path
import re
import sys

import numpy as np

import gi_protocol as wire
from gi_protocol import PLANES, HERE
from gp import KINDS, SIZES
from pixels import bounds, location, pair
from prepare import rows
from verify import NORA, EAST, EFFECTS, check, digest, png, read_json, save

COLUMNS="id period scene t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather streaming".split()
NORA_COLUMNS="cx cy cz gear shot aircraft throttle planar".split()
FIELDS=("winner","primitive","distance_f32","material_f32")
A1=Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1")


def run(path,plane,shots,east,seen):
    d=path.resolve(strict=True)
    if (d/"data").is_dir():
        d=d/"data"
    check(not d.is_symlink() and d.is_dir(),f"bad data directory {d}")
    nora=shots==NORA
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
    for key in extra:
        check(not (d/key).is_symlink(),f"aliased metadata {key}")
        hashes[key]=digest(d/key)
    tables=[rows(d/name,count) for name in ("flight.csv","route218.csv")]
    tables.append(rows(d/"nora.csv") if nora else [])
    app=read_json(d/"nora219.json") if nora else None
    launch=d.parent/"run.json"
    meta=read_json(launch) if launch.exists() else app
    mode="nora-photos" if nora else "photos"
    check(meta and str(meta["build"])=="220" and meta["mode"]==mode and
          meta.get("arm","GP")=="GP" and (not launch.exists() or meta.get("model","Arc07")=="Arc07"),
          f"expected build 220 GP {d}")
    if nora:
        check(app["lab"]["requested"]=="GP" and app["run"]==meta["run"],"wrong Nora launch")
        check(meta.get("recovery",False) is False and app.get("interrupted",False) is False and
              app.get("end_low_power",0)==0 and app.get("recovery",False) is False,"invalid Nora capture")
    if "ids" in meta:
        check(meta["ids"]==([s[-2:] for s in shots] if nora else shots),"shot list mismatch")
    args=meta.get("args",[])
    if "plane" in meta or "plane_sha" in meta:
        check(meta.get("plane")==plane and "--gp219-plane" in args and
              re.fullmatch("[a-f0-9]{64}",meta.get("plane_sha") or ""),"wrong launch plane")
    if "--gp219-plane" in args:
        check(args.count("--gp219-plane")==1 and args[args.index("--gp219-plane")+1]==plane,
              "requested plane mismatch")
    if "--gp219-east-window" in args or (d/"GP-East").exists():
        check(east,"use --east for an east-window run")
    log=d.parent/"launch.log"
    if log.is_file():
        check("Duo219 stale" not in log.read_text(errors="replace"),"stale result logged")
    identity=dict(build="220",mode=mode,period=meta.get("period"),quality=meta["quality"],
                  lock=meta.get("lock"),weather=meta.get("weather",0))
    if nora:
        identity.update({k:app[k] for k in ("gpu","model","os")})
        identity.update(post=app["lab"].get("post"), apple=app["lab"]["libs"].get("apple",{}).get("sha256"))
    receipt=d.parent/"complete.json"
    if receipt.is_file():
        rec=read_json(receipt)
        check(rec["run"]==meta["run"] and rec["hashes"]["run.json"]==digest(launch) and
              all(rec["hashes"]["data/"+k]==h for k,h in hashes.items()),"stale complete.json")
    before,after=[d.parent/k for k in ("before.json","after.json")]
    if before.exists() or after.exists():
        for dev in (before,after):
            v=read_json(dev)
            check(v["matched"] is True and str(v["app"]["bundleVersion"])=="220","device mismatch")
            if receipt.is_file():
                check(rec["hashes"][dev.name]==digest(dev),"stale device receipt")
            keys={k:v[k] for k in ("devicePin","product","osBuild","os")}
            check(identity.setdefault("device",keys)==keys,"different devices")
            if nora:
                check(v["product"]==app["model"] and v["os"]==app["os"],"Nora device mismatch")
    return dict(dir=str(d),plane=plane,run=meta["run"],files=hashes,identity=identity,
                sealed_export=receipt.is_file(),tables=tables,app=app,
                plane_sha=meta.get("plane_sha"),requested_sha=meta.get("library_sha256"),
                requested_resources=meta.get("resources"))


def read_frame(r,shot,table):
    path=Path(r["dir"])/(shot+".gp219")
    a,h,crc=wire.words(path,r["plane"],table)
    check(h["run"]==r["run"] and bool(h["nora"])==(r["app"] is not None),"wrong capture group")
    meta=wire.validate(path,h,table,r["tables"],r["app"])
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
    check(ident["quality"]==meta["quality"] and ident["period"] in (None,meta["period"]) and
          ident["weather"]==int(pose["weather"]),"launch vs capture mismatch")
    if r["app"]:
        for lib in r["app"]["lab"]["libs"].values():
            if lib["loaded"] and lib["id"] in range(1,6):
                check(lib["origin"]=="GP" and lib["sha256"]==table[r["plane"]][str(lib["id"])]
                      and not lib["note"],"other family loaded")
    key=(meta["run"],meta["seal"],meta["resources"])
    if trace:
        key+=(meta["library_sha256"],meta["town_sha256"])
    check(r.setdefault("binding",key)==key,"changed run or active library")
    meta["camera"]=pose
    return a,meta


def validate_pair(energy,material,side):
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
    return k


def decode(arrays,xy):
    x,y=xy
    check(0<=x<arrays[0].shape[1] and 0<=y<arrays[0].shape[0],"outside native raster")
    out=dict(x=x,y=y)
    for side,e,c in (("A",arrays[0],arrays[2]),("GI",arrays[1],arrays[3])):
        code=int(e[y,x,0])
        k=(code>>24)&15
        out[side]=dict(kind=KINDS[k],primitive=code&0xffffff if k>=2 else None,
                       distance=float(e[y,x,1].view("<f4")),material=float(c[y,x,1].view("<f4")),
                       E=e[y,x].tolist(),C=c[y,x].tolist())
    return out


def compare(arrays,out,shot,xy=None,primitive=None,winner=None):
    ae,ge,ac,gc=arrays
    ka=validate_pair(ae,ac,"A")
    kb=validate_pair(ge,gc,"GI")
    row=dict(histogram={arm:np.bincount(k.ravel(),minlength=7).tolist()
                        for arm,k in (("A",ka),("GI",kb))})
    flags=np.zeros(ka.shape,np.uint8)
    row["fields"]={}
    for i,mask in enumerate((ka!=kb, ((ae[...,0]^ge[...,0])&0xffffff)!=0,
                             ae[...,1]!=ge[...,1], ac[...,1]!=gc[...,1])):
        flags[mask]|=1<<i
        row["fields"][FIELDS[i]]=int(mask.sum())
    row.update(pixels=int(np.count_nonzero(flags)),bbox_xyxy=bounds(flags))
    if row["pixels"]:
        y,x=np.unravel_index((flags!=0).argmax(),flags.shape)
        row["first"]=decode(arrays,[int(x),int(y)])
        row["mask"]=shot.replace("/","-")+".gi.npz"
        np.savez_compressed(out/row["mask"],fields=flags)
    if xy is not None:
        row["at"]=decode(arrays,xy)
    if primitive is not None:
        check(winner in range(2,7) and 0<=primitive<=0xffffff,"invalid winner/24-bit ID")
        row["lookup"]={}
        for side,k,values in (("A",ka,ae),("GI",kb,ge)):
            m=(k==winner)&((values[...,0]&0xffffff)==primitive)
            row["lookup"][side]=dict(pixels=int(m.sum()),bbox=bounds(m),first=location(m))
    return row


def publication(data,runs,frames):
    check(data["variant"]=="GI" and str(data["build"])=="220" and
          re.fullmatch("[0-9a-f]{64}",data["package_sha256"]) and
          set(data["runs"])==set(PLANES),"invalid publication manifest")
    for r in runs:
        record=data["runs"][r["plane"]]
        check(record["package_sha256"]==data["package_sha256"] and record["run"]==r["run"] and
              record["files"]==r["files"] and set(record["frames"])==set(frames),
              "unbound package, files or incomplete published frames")
    for shot,frame in frames.items():
        tokens=set()
        for plane in PLANES:
            f=data["runs"][plane]["frames"][shot]
            token=f["snapshot"]
            check(isinstance(token,str) and token.strip() and
                  f["inputs_sha256"]==frame["headers"][plane]["inputs_sha256"] and
                  set(f["published"])>=set(EFFECTS) and all(v==token for v in f["published"].values()),
                  f"{shot} unpublished or stale {plane}")
            tokens.add(token)
        check(len(tokens)==1,shot+" cross-generation GI replay")


def verify_gi(paths,out,shots,table,east=False,xy=None,primitive=None,winner=None,published=None):
    check(len(paths)==4 and len(set(shots))==len(shots) and shots and
          (shots==NORA or (not east and all(re.fullmatch("[0-9]{2}",v) for v in shots))),
          "four GI groups and explicit shot coverage required")
    seen=set()
    runs=[run(path,name,shots,east,seen) for path,name in zip(paths,PLANES)]
    check(len({r["dir"] for r in runs})==len({r["run"] for r in runs})==4,"reused capture")
    check(all(r["identity"]==runs[0]["identity"] for r in runs),"different build/device/period/quality")
    check(len({r["sealed_export"] for r in runs})==1,"mixed export receipts")
    result=dict(variant="GI",build=220,source=wire.PINS,registry=table,runs=runs,frames={},
                fields=FIELDS,kinds=KINDS[:7],review=[],reject=[],release_approved=False)
    if published is None:
        result["review"].append("no independent package and effect publication evidence")
    if not runs[0]["sealed_export"] or "device" not in runs[0]["identity"]:
        result["review"].append("missing complete export or device evidence")
    for shot in shots+(EAST if east else []):
        data=[read_frame(r,shot,table) for r in runs]
        arrays=[x[0] for x in data]
        headers={m["plane"]:m for _,m in data}
        common=("w","h","serial","shot","period","t","library","resources","quality","streaming",
                "planar","town","inputs_sha256","trace_generation","camera","nora")
        for key in common:
            check(all(m[key]==headers["A-E"][key] for m in headers.values()),shot+" mismatch "+key)
        for key in ("run","library_sha256","town_sha256"):
            check(len({m[key] for m in headers.values()})==4,shot+" reused "+key)
        try:
            row=compare(arrays,out,shot,xy,primitive,winner)
        except ValueError as exc:
            raise ValueError(f"{shot} {exc}") from exc
        row["headers"]=headers
        result["frames"][shot]=row
        if row["pixels"]:
            result["reject"].append(shot+" A/GI hit or material difference")
        if shot in shots:
            colors=[png(r,shot,SIZES[2]) for r in runs]
            row["rgba"]=[pair(colors[i],colors[j],PLANES[i],PLANES[j])
                         for i,j in ((0,1),(2,3),(0,2),(1,3))]
            if any(p["pixels"] for p in row["rgba"]):
                result["reject"].append(shot+" RGBA differs; inspect five-repeat color floor")
            del colors
    for r in runs:
        del r["app"], r["tables"]
        check(all(digest(Path(r["dir"])/k)==h for k,h in r["files"].items()),"source changed during check")
    for side in ("A","GI"):
        rays=sum(sum(row["histogram"][side][1:]) for row in result["frames"].values())
        if rays==0 and not result["reject"]:
            raise ValueError(side+" observed no glass rays")
    if published is not None:
        publication(published,runs,result["frames"])
        result["publication_sha256"]=wire.fingerprint(published)
    code=1 if result["reject"] else (2 if result["review"] else 0)
    result["status"]={0:"EXACT_LISTED_PLANES",1:"ROLLBACK_A",2:"REVIEW_REQUIRED"}[code]
    return result,code


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--variant",choices=["GI"],default="GI")
    p.add_argument("--gi-json",type=Path,default=HERE/"gi.json")
    p.add_argument("--gi-deltas",type=Path,default=HERE/"gi_deltas.json")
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
        family=wire.family(a.gi_json,a.gi_deltas,a.g3_dir)
        table=wire.prove(a.a1,family)
        if a.prove_only:
            report=dict(status="SOURCE_ONLY",variant="GI",pins=wire.PINS,registry=table,
                        a1=str(a.a1),g3_dir=str(a.g3_dir) if a.g3_dir else None,release_approved=False)
            code=0
        else:
            report,code=verify_gi(a.runs,a.out,a.shots or NORA,table,a.east,a.xy,a.primitive,a.winner,
                                  read_json(a.published) if a.published else None)
    except Exception as e:
        report=dict(status="INVALID",variant="GI",error=f"{type(e).__name__}: {e}",release_approved=False)
        code=2
    save(a.out/"report.json",report)
    print(report["status"],report.get("error",""),a.out/"report.json")
    return code


if __name__=="__main__":
    sys.exit(main())
