"""Check one frame of G3/GP. Supplement G1 route checks with packed tag and AS bounds.
No claims about an unobserved main pass, other shaders or the publication barrier.
"""
import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import zlib

LABELS=("A-E","G-E","A-C","G-C")
REGISTRY={"GC3":("gc3.json","0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a")}
SIZES={1:(1536,1081),2:(2853,2007)}
KINDS=("no_ray","miss","air0","air1","air2","city","terrain")


def need(ok,why):
    if not ok: raise ValueError(why)


def registry(variant):
    need(variant in REGISTRY,"retired variant")
    file,sha=REGISTRY[variant]
    data=Path(__file__).with_name(file).read_bytes()
    need(hashlib.sha256(data).hexdigest()==sha,"registry drift")
    return json.loads(data)


def u32seq(xs,n):
    return type(xs) is list and len(xs)==n and all(type(v) is int and 0<=v<2**32 for v in xs)


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def check_sources(state,limits):
    """Supplement, never replace, G1's full capture and route validation."""
    src=state["sources"]
    trace=state["trace"]
    installed=src["installed"]
    objects=installed["objects"]
    need(installed["site"]=="Renderer.pending.try_recv" and type(installed["serial"]) is int
         and installed["serial"]>trace["generation"] and objects["trace"]==trace and objects["world"]==state["world"],
         "stale installed world or trace")
    for name in ("city","aircraft"):
        need(objects[name]==[list(v) for v in zip(state[name],src["packed"][name])]
             and len(objects[name])==len(state[name])==len(src["packed"][name]),"stale "+name)
    need(objects["land"]==[state["land"],src["packed"]["land"]]
         and trace["proxy"]==state["aircraft"][2] and
         trace["pages"]==[[False,e] for e in state["city"][1:]+state["city"][:1]]+[[True,state["land"]]],
         "bad page or proxy provenance")
    for name in ("water","cars","block_count","lights","trees","sun_channels"):
        need(objects["assets"][name]==src[name],"upstream asset mismatch "+name)
    seen=src["bindings"]
    main,probe=seen["main"],seen["probe"]
    scratch=state["globals"][:]
    scratch[119]=struct.unpack("<I",struct.pack("<f",219.))[0]
    need(main["globals"]==state["globals"] and probe["globals"]==scratch,"probe pose mismatch")
    need(seen["mirror_readers"]==2 and (seen["mirror"] is not None)==state["planar"],
         "mirror attachment mismatch")
    for event in ([probe,seen["mirror"]] if state["planar"] else [probe]):
        need(all(main[k]==event[k] and main[k] is not None for k in ("attachments","static","ray")),
             "main and replay bindings disagree")
    if seen["mirror"] is not None:
        need(seen["mirror"]["globals"]==state["mirror"]["globals"],"mirror pose mismatch")
    ray=main["ray"]
    need((state["period"]<2)==(state["shadow"] is not None),"missing or unexpected direct shadow")
    need((state["shadow"] is None and seen["shadow_ray"] is None) or
         (state["shadow"] is not None and ray==seen["shadow_ray"] and
          state["shadow"]["generation"]==trace["generation"] and state["shadow"]["globals"]==state["globals"]),
         "shadow binding mismatch")
    city,terrain,air=limits
    need(ray["generation"]==trace["generation"] and ray["scene2"]==city and ray["relief5"]==terrain
         and ray["vehicle6"]==air and ray["vehicle_input"]==trace["vehicle"]
         and ray["colors3"]==16*city and ray["paint7"]==16*(air+18)
         and ray["sizes20"]==[16*src["block_count"],16*city,16*(air+18)],
         "AS or material binding mismatch")


def classify(counts,shot,period,nora,allow_empty_night):
    if sum(counts[k] for k in KINDS[2:])>0:
        return "DIAGNOSTIC_ONLY"
    need(allow_empty_night and nora=="0" and period==3 and shot in (46,49)
         and counts["no_ray"]>0 and counts["miss"]==0,"no winning glass hits")
    return "EMPTY_NIGHT_CONTROL_ONLY"


def header(line,side,variant,key,table):
    need(line.endswith(b"\n"),"incomplete header")
    magic,w,h,serial,shot,period,t,lib,sha,res,nora,cold,run=line.decode("ascii").split()
    w,h,serial,shot,period=map(int,(w,h,serial,shot,period))
    need(magic=="GP219v1" and lib in ("1","2","3","4") and table[key][lib]==sha,"wrong payload or library")
    need(serial>0 and period in range(4) and math.isfinite(float(t)) and nora in ("0","1")
         and cold=="0" and re.fullmatch("[a-zA-Z0-9-]{1,48}",run),"invalid route or warmup")
    if nora=="1":
        need(period in (0,1) and 1<=shot<=5 and (serial==(211,325,490,565,610)[shot-1] or
             (shot==4 and 550<=serial<580)) and abs(float(t)-(serial-61)/30)<.00001,"wrong Nora pose")
    else:
        need(1<=shot<=56 and period==(shot-1)//14,"wrong fixed shot")
    need(side["schema"]=="GP219-R2" and side["variant"]==variant and side["plane"]==key
         and side["library_sha256"]==sha and side["run"]==run and side["resources"]==res
         and side["serial"]==serial and side["shot"]==shot and side["same_command"] is True
         and side["cold"] is False and re.fullmatch("[0-9a-f]{16}",res)
         and re.fullmatch("[0-9a-f]{16}",side["seal"]) and u32seq([side["payload_crc32"]],1),"receipt mismatch")
    state=side["inputs"]
    day,clear,night,mixed=state["selection"]
    need(all(type(x) is bool for x in state["selection"]) and (not day or period in (0,1))
         and (not clear or day and period==1) and (not (night or mixed) or period==3)
         and not (night and mixed) and state["period"]==period
         and state["library"]==int(lib)==(4 if night else 3 if clear else 2 if day else 1)
         and state["town"]==(5 if mixed else int(lib))
         and table[key][str(state["town"])]==side["town_sha256"],"selection mismatch")
    need(SIZES[state["quality"]]==(w,h) and u32seq(state["globals"],192)
         and u32seq([state["camera"]],1),"missing camera or wrong quality")
    g=struct.unpack("<192f",struct.pack("<192I",*state["globals"]))
    need(all(math.isfinite(x) for x in g) and g[112:114]==(w,h) and
         g[119]==0 and g[172]==1 and g[87]==0 and g[182]==0,"invalid active pose")
    trace=state["trace"]
    need(type(trace["generation"]) is int and trace["generation"]>0
         and len(trace["city"])==5 and all(u32seq(r,3) for r in trace["city"])
         and u32seq(trace["terrain"],3) and u32seq(trace["vehicle"],2)
         and u32seq(state["world"],5) and u32seq(state["land"],3)
         and type(state["planar"]) is bool and u32seq(state["traffic"],2)
         and len(state["aircraft"])==5 and state["city"]
         and all(u32seq(r,3) for r in state["aircraft"]+state["city"])
         and isinstance(state["active"],list) and len(state["uploads"])==2,"missing snapshot evidence")
    limits=sum(v[0] for v in trace["city"]),trace["terrain"][0],trace["vehicle_triangles"]
    need(all(type(n) is int and 0<n<=1<<24 for n in limits),"AS count outside exact 24-bit ID domain")
    check_sources(state,limits)
    return (w,h,serial,shot,period,t,nora,lib,res,digest(state),limits)


def pixel(words,limits):
    (a,d),(g,dg),(ca,m),(cg,mg)=words
    if a>>28!=14 or a!=g or a^ca!=0x20000000 or ca!=cg:
        raise ValueError("wrong E/C payload, receiver, kind or primitive")
    if d!=dg or m!=mg: raise ValueError("FP32 distance or packed tag differs")
    k=(a>>24)&15
    i=a&0xffffff
    if k>=7: raise ValueError("non-glass, overflow or repeated emit")
    if k<=1:
        if i or d or m: raise ValueError("stale empty record")
    else:
        dist,tag=struct.unpack("<ff",struct.pack("<II",d,m))
        if not (0<dist<=12600): raise ValueError("invalid winner distance")
        if k==6:
            if not (i<limits[1] and dist>=6 and tag in (1.,2.,3.)):
                raise ValueError("terrain ID, distance or branch invalid")
        else:
            if not (65536<=tag<16777216 and tag.is_integer()):
                raise ValueError("malformed packed surface")
            if k==5 and (i>=limits[0] or dist>=1100): raise ValueError("city ID or reach invalid")
            if k<5 and (i>=limits[2] or int(tag)>>16!=2): raise ValueError("invalid air finish")
    return k


def compare(streams,sidecars,variant,allow_empty_night=False):
    need(len(streams)==len(sidecars)==4,"need exactly A-E G-E A-C G-C")
    table=registry(variant)
    data=[header(f.readline(512),s,variant,key,table) for f,s,key in zip(streams,sidecars,LABELS)]
    need(len(set(data))==1,"camera, inputs, library, period, run shape or generation differs")
    for field in ("run","library_sha256","town_sha256"):
        need(len({r[field] for r in sidecars})==4,"reused run or shader")
    w,h,serial,shot,period,t,nora,lib,res,state,limits=data[0]
    crc=[0]*4
    counts=Counter()
    for y in range(h):
        rows=[f.read(8*w) for f in streams]
        need(all(len(r)==8*w for r in rows),"short row")
        crc=[zlib.crc32(r,c) for r,c in zip(rows,crc)]
        for x,words in enumerate(zip(*(struct.iter_unpack("<II",r) for r in rows))):
            try: counts[KINDS[pixel(words,limits)]]+=1
            except ValueError as exc: raise ValueError(f"at ({x},{y}) {exc}, {words}") from exc
    need(all(c==s["payload_crc32"] and f.read(5)==struct.pack("<I",c)
             for c,s,f in zip(crc,sidecars,streams)),"CRC or length mismatch")
    status=classify(counts,shot,period,nora,allow_empty_night)
    return dict(status=status,release=False,variant=variant,serial=serial,shot=shot,
                period=period,inputs_sha256=state,pixels=dict(counts))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--variant",default="GC3",choices=REGISTRY)
    p.add_argument("--allow-empty-night",action="store_true",help="fixed 46/49 no-ray controls only")
    p.add_argument("paths",nargs=4,type=Path,help="one frame, files in A-E G-E A-C G-C order")
    args=p.parse_args()
    with ExitStack() as stack:
        need(len({p.name for p in args.paths})==1,"different frame names")
        files=[stack.enter_context(p.open("rb")) for p in args.paths]
        receipts=[json.loads(p.with_suffix(".gp219.json").read_text()) for p in args.paths]
        print(json.dumps(compare(files,receipts,args.variant,args.allow_empty_night),indent=2))


if __name__=="__main__":
    try: main()
    except (OSError,ValueError,TypeError,KeyError,IndexError,struct.error) as exc:
        raise SystemExit("rejected "+str(exc))
