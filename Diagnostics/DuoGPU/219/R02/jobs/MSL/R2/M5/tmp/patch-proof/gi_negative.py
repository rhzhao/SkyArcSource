#!/usr/bin/env python3
"""Tiny GI-only fixtures using four independent GP219-R2 roots. Never modify capture roots."""
import csv
from copy import deepcopy
import json
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch
import struct
import zlib
import numpy as np
from PIL import Image

import gi220 as gi
import gi_protocol as wire
from verify import check, save, read_json, digest, NORA, EAST, EFFECTS, validate_record


def lane(plane,change=""):
    w,h=wire.SIZES[1]
    words=np.zeros((h,w,2),"<u4")
    e=plane[-1]=="E"
    words[...,0]=(14 if e else 12)<<28
    words[1,2,0]|=0x05000023
    words[1,2,1]=0x40c00000 if e else 0x42140000
    if plane[0]=="G":
        if change=="id" or (change=="alias" and not e):
            words[1,2,0]+=1
        if change==("distance" if e else "material"):
            words[1,2,1]+=1
    return words


def make(root,plane,table,change="",east=False):
    run="cpu-"+plane
    d=root/plane/"data"
    d.mkdir(parents=True)
    lib=table[plane]["3"]
    res="1"*16
    shot_ids=NORA if east else ["21"]
    meta=dict(build=220,mode="nora-photos" if east else "photos",run=run,quality=1,period=1,
              arm="GP",model="Arc07",plane=plane,
              plane_sha="0"*64 if change=="launch" and plane=="G-C" else lib,args=["--gp219-plane",plane],lock="a"*64)
    save(d.parent/"run.json",meta)
    for name in ("before","after"):
        save(d.parent/(name+".json"),dict(matched=True,app=dict(bundleVersion="220"),
             product="CPU",devicePin="1"*64,osBuild="toy",os="fixture"))
    w,h=wire.SIZES[1]
    ow,oh=wire.SIZES[2]
    g=[0.]*192
    g[112],g[113],g[172]=w,h,1
    bits=list(struct.unpack("<192I",struct.pack("<192f",*g)))
    mirror=bits.copy()
    mirror[87]=0x3f800000
    state=dict(globals=bits,selection=[True,True,False,False],quality=1,period=1,library=3,town=3,
               world=[1]*5,land=[2]*3,city=[[3]*3],active=[[7,[1,2,3]]],aircraft=[[5]*3]*5,
               traffic=[4,4],camera=0,planar=True,uploads=[0,0],
               trace=dict(generation=4,city=[[1]*3]*5,vehicle=[3,3],terrain=[1,2,3]),
               shadow=dict(generation=4,globals=bits),mirror=dict(generation=4,globals=mirror),
               foliage=dict(center=[0]*4,trees=1,specialized=True,clear=True,casters=[[7,[1,2,3]]]))
    lab=dict(requested="GP",actual="GP",partial="",resources=res,post=wire.POST,libs={
        k:dict(id=i,loaded=True,origin="GP" if i else "A",sha256=table[plane][str(i)] if i else wire.RASTER,
               note="") for i,k in enumerate(wire.ALL_LIBS)})
    if plane=="G-C" and change=="mixedlibs":
        lab["libs"]["night"]["sha256"]="0"*64
    lab["seal"]=wire.seal(lab)
    if east:
        (d/"GP-East").mkdir()
        save(d/"nora219.json",dict(meta,build="220",model="CPU",gpu="CPU",os="fixture",lab=lab))
    flight,route,poses=[],[],[]
    for i in range(1,691 if east else 2):
        tick=i-61
        sid=min(range(5),key=lambda k:abs(wire.SHOTS[k]-tick))+1 if east else 21
        t=f"{tick/30:.5f}" if east else "3.60000"
        shot=tick in wire.SHOTS if east else True
        flight.append(dict(id=f"{sid:02}",period=1,t=t,x=0,y=0,z=0,yaw=0,pitch=0,bank=0,speed=0,mach=0,
                   quality=1,rt=1,fx=1,status=4,scene="fixture",weather=0,w=w,h=h,out_w=ow,out_h=oh,
                   interrupted=0,full_mirror=0,mist_test=0,streaming=0,low_power=0))
        route.append(dict(serial=i,requested="GP",actual="GP",arm="GP",library_origin="GP",resources=res,
                          library=3,library_sha256=lib,planar=1,uploads=0,charged=0))
        poses.append(dict(serial=i,id=f"{sid:02}",t=t,aircraft="Arc07",gear=0,throttle=0,shot=int(shot),
                          cx=0,cy=0,cz=0,planar=1,uploads=0,charged_bytes=0))
        if not shot and not (550<=i<=579):
            continue
        key=shot_ids[sid-1 if east else 0] if shot else f"GP-East/frame-{i:04}"
        if shot and change!="missing":
            Image.new("RGBA",(ow,oh),(1,2,3,255)).save(d/(key+".png"))
        data=lane(plane,change).tobytes()
        crc=zlib.crc32(data)
        header=f"GP219v1 {w} {h} {i} {sid} 1 {t} 3 {lib} {res} {int(east)} 0 {run}\n"
        stamp=deepcopy(state)
        variant="GI"
        if plane=="G-C":
            if change=="old": variant="G"
            if change=="wrongsha": header=header.replace(lib,"c"*64)
            if change=="stale": stamp["shadow"]["generation"]-=1
            if change=="camera": stamp["camera"]=2
            if change=="foliage": stamp["foliage"]["trees"]=3
            if change=="crc": crc+=1
        (d/(key+".gp219")).write_bytes(header.encode()+data+struct.pack("<I",crc))
        save(d/(key+".gp219.json"),dict(schema="GP219-R2",variant=variant,plane=plane,inputs=stamp,
            library_sha256=lib,town_sha256=lib,resources=res,serial=i,shot=sid,seal=lab["seal"],lab=lab,run=run,
            payload_crc32=crc,same_command=True,cold=False))
    for name,items in (("flight",flight),("route218",route),("nora",poses)):
        if name=="nora" and not east:
            continue
        with (d/(name+".csv")).open("x") as f:
            w=csv.DictWriter(f,fieldnames=items[0])
            w.writeheader()
            w.writerows(items)
    seal(d.parent)


def seal(root):
    files={str(p.relative_to(root)):digest(p) for p in root.rglob("*") if p.is_file() and p.name!="complete.json"}
    (root/"complete.json").write_text(json.dumps(dict(run=read_json(root/"run.json")["run"],hashes=files)))


def evidence(result):
    pub=dict(variant="GI",build=220,package_sha256="f"*64,runs={})
    for r in result["runs"]:
        frames={}
        for key,x in result["frames"].items():
            frames[key]=dict(snapshot="s3",published=dict.fromkeys(EFFECTS,"s3"),
                             inputs_sha256=x["headers"][r["plane"]]["inputs_sha256"])
        pub["runs"][r["plane"]]=dict(run=r["run"],files=r["files"],frames=frames,package_sha256="f"*64)
    return pub


def main():
    tmp=wire.HERE/"tmp"
    tmp.mkdir(exist_ok=True)
    scratch=Path(mkdtemp(dir=tmp,prefix="gi-test-"))
    family=wire.family()
    table=family[0]
    print("synthetic GI grids only",scratch)
    with patch.dict(wire.SIZES,{1:(3,2),2:(6,4)}):
        for case in ("clean","id","material","distance","alias","mixedlibs","launch","old","wrongsha","crc","stale","foliage","camera","missing","east"):
            root=scratch/case
            east=case=="east"
            runs=[root/k for k in wire.PLANES]
            for plane in wire.PLANES:
                make(root,plane,table,case,east)
            def run(name,pub=None):
                out=root/name
                out.mkdir()
                x,c=gi.verify_gi(runs,out,NORA if east else ["21"],table,east,[2,1],36,5,pub)
                save(out/"report.json",x)
                return x,c
            try:
                result,code=run("result")
            except ValueError as err:
                check(case in ("alias","mixedlibs","launch","old","wrongsha","crc","stale","foliage","camera","missing"),str(err))
                print("BLOCK",case,str(err)[:100])
                continue
            check(case in ("id","material","distance","clean","east"),"accepted "+case)
            if case in ("clean","east"):
                check(code==2 and len(result["frames"])==(34 if east else 1),"incomplete or false verdict")
                pub=evidence(result)
                save(root/"pub.json",pub)
                check(run("published",pub)[1]==0,"full evidence not accepted")
                key="GP-East/frame-0570" if east else "21"
                pub["runs"]["G-C"]["frames"][key]["published"]["indirect"]="old"
                try: run("stale-extra",pub)
                except ValueError as err: check("unpublished" in str(err),str(err))
                else: raise ValueError("accepted stale publication")
                if east:
                    receipt=runs[1]/"data/GP-East/frame-0570.gp219.json"
                    v=read_json(receipt)
                    v["inputs"]["camera"]+=1
                    receipt.write_text(json.dumps(v))
                    seal(runs[1])
                    try: run("drift")
                    except ValueError as err: check("0570 mismatch" in str(err),str(err))
                    else: raise ValueError("accepted east camera drift")
                print("OK",case,len(result["frames"]),"frames, publication and drift guards")
            else:
                row=result["frames"]["21"]
                field={"id":"primitive","material":"material_f32","distance":"distance_f32"}[case]
                check(code==1 and row["pixels"]==row["fields"][field]==1 and
                      row["bbox_xyxy"]==[2,1,2,1] and not any(p["pixels"] for p in row["rgba"]),
                      "missed identical color hit "+case)
                print("ROLLBACK",case,row["fields"],row["bbox_xyxy"])
    source=family[2]
    rec=dict(run="test",arm="G",requested="G",library_sha256=source["GI"]["3"],
             common=dict(build=220,quality=1,device="fixture",os="test",scene="test",rt=1,fx=1,weather=0,
                         input=list(wire.SIZES[1]),output=list(wire.SIZES[2]),period=1,
                         aircraft="Arc07",replay="fixed",resources="0"*16),
             frames={"21":dict(frame=1,serial=1,resources="0"*16,library=3,library_sha256=source["GI"]["3"],
                     camera=dict(x=0,y=0,z=0,t=0,yaw=0,pitch=0,bank=0))})
    validate_record(rec,["21"],"color","B",production="GI")
    for invalid in (source["GIS"]["3"],source["A"]["3"],"a"*64):
        rec["library_sha256"]=rec["frames"]["21"]["library_sha256"]=invalid
        try: validate_record(rec,["21"],"color","B",production="GI")
        except ValueError as e: check("production shader" in str(e),"wrong guard")
        else: raise ValueError("accepted unregistered GI")
    print("OK GI production arm, rejected GIS, A and wrong shader")
    print("OK GI all controls")


if __name__=="__main__":
    main()
