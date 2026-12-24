#!/usr/bin/env python3
"""Inspect one or more completed lab01 exports without promoting them to repeated runs."""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image
from gp import load_gp, unpack
from hostcheck import check as hostcheck
from patch import LIBS, frozen
from prepare import entry, nora_record
from verify import check, digest, read_json, save, NORA, EAST, validate_record


def inspect(path, proof, xy=None, hit_xy=None):
    d=path.resolve(strict=True)
    meta=read_json(d/"run.json")
    nora=meta["mode"]=="nora-photos"
    shots=NORA if nora else meta["ids"]
    gp=meta["arm"]=="GP"
    east=gp and nora and "--gp219-east-window" in meta["args"]
    plane="gp" if gp else "color"
    series=("nora-east" if east else "nora") if nora else "selected"
    check(str(meta["build"])=="219","location reader requires lab01")
    if nora:
        names=[s+".png" for s in shots]+([s+".gp219" for s in shots+(EAST if east else [])] if gp else [])
        files={k:digest(d/"data"/k) for k in names}
        item=dict(pinned=files,record=nora_record(d/"data",files,east=True,history_only=True))
    else:
        item=entry(d,series,shots,plane)
    rec=item["record"]
    expected=set(item["pinned"])
    data=d/"data"
    actual={p.relative_to(data).as_posix() for p in [*data.iterdir(),*(data/"GP-East").glob("*")]
            if p.name.lower().endswith((".png",".gp219"))}
    check(actual==expected and all(not (data/k).is_symlink() for k in expected),f"image inventory {d}")
    validate_record(rec,shots+(EAST if nora else []),plane,"B")
    out=dict(path=str(d),receipt=digest(d/"complete.json"),record=rec,images={},hits={},
             status="LOCATION_ONLY",release_approved=False,
             missing=["C03.seal","end_low_power","app.interrupted","lab.partial","published_snapshot"])
    a=frozen("fingerprints.json")
    for shot,frame in rec["frames"].items():
        lib=frame["library"]
        arm=rec["arm"]
        h=a[str(lib)]["A"] if arm in ("A","V","VO","VS") else proof["variants"][arm+"/"+LIBS[lib-1]]
        check(frame["library_sha256"]==h, f"not lab01 shader at {shot}")
        if shot in shots:
            png=data/(shot+".png")
            with Image.open(png) as im:
                check(im.format=="PNG" and im.mode=="RGBA" and not im.is_animated and
                      list(im.size)==rec["common"]["output"],f"invalid PNG {png}")
                im.verify()
            out["images"][shot]=dict(file=png.name,sha256=rec["files"][png.name])
            if xy is not None:
                with Image.open(png) as im:
                    x,y=xy
                    check(0<=x<im.width and 0<=y<im.height,"outside PNG")
                    out["images"][shot].update(xy=xy,rgba=im.getpixel((x,y)))
        if gp and (east or shot in shots):
            words,_,hdr=load_gp(data/(shot+".gp219"),shot,rec)
            if hit_xy is not None:
                x,y=hit_xy
                check(0<=x<words.shape[1] and 0<=y<words.shape[0],"outside input raster")
                hdr.update(xy=hit_xy,hit=unpack(words[y,x].tolist(),hdr["payload"]))
            if hdr["payload"]=="G1":
                hdr["winner_counts"]=np.bincount(((words[...,0]>>19)&3).ravel(),minlength=4).tolist()
            out["hits"][shot]=hdr
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--proof",required=True,type=Path,help="lab01/proof/src")
    p.add_argument("--xy",type=int,nargs=2,help="output PNG coordinate")
    p.add_argument("--hit-xy",type=int,nargs=2,help="internal GP coordinate")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("runs",nargs="+",type=Path)
    args=p.parse_args()
    proof=hostcheck(args.proof)
    runs=[inspect(d,proof,args.xy,args.hit_xy) for d in args.runs]
    check(len({r["record"]["run"] for r in runs})==len(runs),"reused export")
    save(args.out,dict(proof=proof,runs=runs))
    print("LOCATION_ONLY",len(runs),"runs",sum(len(r["images"]) for r in runs),"PNGs",
          sum(len(r["hits"]) for r in runs),"GP frames")
