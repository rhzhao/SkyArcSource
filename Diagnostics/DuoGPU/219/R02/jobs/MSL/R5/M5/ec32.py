#!/usr/bin/env python3
"""Isolated GP220v2 prototype. Never loaded by the production or four-plane verifier."""
import argparse
import json
from pathlib import Path
import struct
import sys
import zlib
import numpy as np

import gi_protocol as wire
from gi220 import A1, validate_pair
from verify import check, read_json, save, digest
from pixels import bounds, location

HERE=Path(__file__).resolve().parent
HOST="69c51be7cddfe3d68550a1299f03e108b8552661bf7d2c438fcec8d44f019a8c"
PLANES=("A-EC","G-EC")
ORIGINAL="""    uint word = 0xe0000000u | (obs.kind << 24u) | obs.prim;
    return metal::float4(as_type<float>(word), obs.distance, 0.0f, 1.0f);"""
REPLACEMENT="""    uint word = 0xb0000000u | (obs.kind << 24u) | obs.prim;
    metal::uint3 rgb = metal::uint3(metal::rint(metal::clamp(color.xyz, metal::float3(0.0f), metal::float3(1.0f)) * 255.0f));
    uint flags = (obs.kind != 0u ? 1u : 0u) | (obs.kind >= 2u ? 2u : 0u) |
                 (obs.kind == 7u ? 4u : 0u) | (metal::all(metal::isfinite(color.xyz)) ? 0u : 8u);
    uint rgb8 = 0x40000000u | (flags << 24u) | rgb.x | (rgb.y << 8u) | (rgb.z << 16u);
    return metal::float4(as_type<float>(word), obs.distance, obs.tag, as_type<float>(rgb8));"""


def once(s,a,b):
    check(s.count(a)==1,"prototype anchor drift "+a[:45])
    return s.replace(a,b)


def assemble(out=None,a1=A1):
    family=wire.family(variant="GC3")
    host=HERE/"ec_host.rs.in"
    check(digest(host)==HOST,"unregistered G1 template")
    rs=host.read_text()
    rs=once(rs,"MTLPixelFormat::RG32Float","MTLPixelFormat::RGBA32Float")
    rs=once(rs,"GP219v1 {w}","GP220v2 {w}")
    rs=once(rs,'"schema": "GP219-R2"','"schema": "GP220-EC1"')
    rs=once(rs,'const VARIANT: &str = "D";','const VARIANT: &str = "GC3-EC";')
    rs=once(rs,"return SELECTED.get().is_none();","return !gp && SELECTED.get().is_none();")
    rs=once(rs,"    if !gp || values.next().is_some() {",
            '    if !gp || !matches!(mode, "photos" | "nora-photos") || values.next().is_some() {')
    check(rs.count("w * 8")==3,"host stride changed")
    rs=rs.replace("w * 8","w * 16")
    hashes={p:{} for p in PLANES}
    chunks=[]
    for i,name in enumerate(wire.LIBS,1):
        source=(a1/(name+".metal")).read_bytes()
        for plane in PLANES:
            e=wire.assemble(source,i,plane[0]+"-E",family).decode()
            c=wire.assemble(source,i,plane[0]+"-C",family).decode()
            check(once(e,ORIGINAL,ORIGINAL.replace("0xe0000000u","0xc0000000u")
                       .replace("obs.distance","obs.tag"))==c,"E/C source mismatch")
            ec=once(e,ORIGINAL,REPLACEMENT)
            h=wire.sha(ec.encode())
            hashes[plane][str(i)]=h
            check('"###' not in ec and once(ec,REPLACEMENT,ORIGINAL)==e,"nonlocal edit")
            chunks.append(f'    ("{plane}",{i},"{h}",r###"{ec}"###),')
            if out:
                (out/plane).mkdir(exist_ok=True)
                (out/plane/(name+".metal")).write_text(ec)
    rs=once(rs,'const EXTRA: &[Plane] = &[];','const EXTRA: &[Plane] = &[\n'+'\n'.join(chunks)+'\n];')
    if out:
        (out/"gp219.rs").write_text(rs)
    return dict(schema="GP220-EC1",wire="GP220v2",variant="GC3-EC",libraries=hashes,
                host_sha256=wire.sha(rs.encode()),status="SOURCE_ONLY",release_approved=False)


def unpack(a,limits):
    check(a.dtype==np.dtype("<u4") and a.ndim==3 and a.shape[2]==4,"expected raw RGBA32")
    code,distance,material,rgba=np.moveaxis(a,2,0)
    check((code>>28==11).all() and (rgba>>28==4).all(),"wrong RGBA32 magic")
    kind=(code>>24)&15
    flags=(rgba>>24)&15
    check((flags==((kind!=0).astype("I")+2*(kind>=2).astype("I"))).all(),"invalid event or RGB flags")
    # Convert raw *views* to the pre-existing integer validators, never use FP arithmetic on ID bits.
    e=np.stack((code^0x50000000,distance),axis=-1)
    c=np.stack((code^0x70000000,material),axis=-1)
    validate_pair(e,c,"EC",limits)
    return code,distance,material,rgba


def raw(path,plane,table):
    with path.open("rb") as f:
        line=f.readline(512)
    tag,w,h,serial,shot,p,t,lib,sha,res,nora,cold,run=line.decode("ascii").split()
    w,h=int(w),int(h)
    check(tag=="GP220v2" and (w,h) in wire.SIZES.values() and sha==table[plane][lib] and
          cold=="0" and nora in ("0","1") and line.endswith(b"\n") and
          path.stat().st_size==len(line)+w*h*16+4,"wrong EC wire or size")
    a=np.memmap(path,mode="r",offset=len(line),dtype="<u4",shape=(h,w,4))
    with path.open("rb") as f:
        f.seek(-4,2)
        crc=zlib.crc32(a)
        check(f.read()==struct.pack("<I",crc),"bad EC CRC")
    receipt=read_json(path.with_suffix(".gp219.json"))
    state=receipt["inputs"]
    check(receipt["schema"]=="GP220-EC1" and receipt["variant"]=="GC3-EC" and
          receipt["plane"]==plane and receipt["run"]==run and receipt["same_command"] is True and
          receipt["cold"] is False and receipt["payload_crc32"]==crc and
          receipt["serial"]==int(serial) and receipt["shot"]==int(shot) and
          state["period"]==int(p) and receipt["resources"]==res and receipt["library_sha256"]==sha
          and state["library"]==int(lib) and receipt["town_sha256"]==table[plane][str(state["town"])]
          and wire.SIZES[state["quality"]]==(w,h),"EC receipt mismatch")
    wire.check_lab(receipt,receipt,int(lib),state["town"],table)
    wire.installed_content(state,receipt["lab"])
    wire.select(state,receipt["lab"],{"weather":"0"})
    g=wire.globals_check(state,w,h)
    wire.pass_evidence(state,g)
    from gc3_sources import validate_sources
    validate_sources(state)
    trace=state["trace"]
    limits=[sum(v[0] for v in trace["city"]),trace["terrain"][0],trace["vehicle_triangles"]]
    stamp=(w,h,serial,shot,p,t,lib,res,nora,wire.epoch(receipt,state),wire.fingerprint(state))
    return run,stamp,unpack(a,limits)


def compare(a,b):
    masks={k:u!=v for k,u,v in zip(("winner_id","distance_bits","material_bits","flags_rgb8"),a,b)}
    mask=np.logical_or.reduce(list(masks.values()))
    return dict(pixels=int(mask.sum()),first=location(mask),bbox=bounds(mask),
                fields={k:int(m.sum()) for k,m in masks.items()})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--a1",type=Path,default=A1)
    p.add_argument("files",type=Path,nargs="*")
    args=p.parse_args()
    if len(args.files) not in (0,2):
        p.error("pass zero files to assemble or two independent A-EC and G-EC GP220v2 files")
    args.out.mkdir()
    try:
        result=assemble(None if args.files else args.out,args.a1)
        if args.files:
            a,b=[raw(path,plane,result["libraries"]) for path,plane in zip(args.files,PLANES)]
            check(a[0]!=b[0] and a[1]==b[1],"cross-generation or reused EC pair")
            result.update(compare(a[2],b[2]),stamp=a[1],runs=[a[0],b[0]],
                          missing=["full_trajectory","independent_publication","independent_epoch_callback",
                                   "committed_snapshot","package","unquantized_color"])
            result["status"]="ROLLBACK_A" if result["pixels"] else "REVIEW_REQUIRED"
    except Exception as exc:
        result=dict(status="INVALID",error=str(exc),release_approved=False)
    save(args.out/"report.json",result)
    print(result["status"],result.get("error",""))
    return {"SOURCE_ONLY":0,"ROLLBACK_A":1}.get(result["status"],2)


if __name__=="__main__":
    sys.exit(main())
