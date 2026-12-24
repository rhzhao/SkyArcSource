#!/usr/bin/env python3
"""CPU-only proof boundary negatives. Synthetic values cannot approve any capture."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch
import struct
import gi220 as gi
import gi_negative as mock
import gi_protocol as wire
import gc3_sources as src
import audit, gp, registry
from verify import check, read_json, validate_record, NORA, EAST
from prepare import rows


def source_fixture(s):
    trace=s["trace"]
    s["globals"][180]=s["mirror"]["globals"][180]=0x3f800000
    trace.update(vehicle_triangles=10,proxy=s["aircraft"][2],pages=[[False,s["city"][0]],[True,s["land"]]],
                 indexed=False,city=[[10,1,2]]*5)
    assets=dict(water=[1,6,1],cars=[[40,2,3,4]],block_count=1,lights=1,trees=1,
                sun_channels=[list(wire.SUN_BITS[i][:3]) for i in (2,0,1)])
    pack=[40,2,4,3,4,0]
    packed=dict(city=[pack],aircraft=[pack]*5,land=pack,active=[[7,pack]])
    images=[[i,[name,[w,h],fmt,stride,w*h*stride,1]] for i,name,w,h,fmt,stride in src.TEXTURES]
    static=dict(images=images,samplers=[[0,True],[1,False]],grid=[16,1])
    objects=dict(trace=trace,world=s["world"],assets=assets,land=[s["land"],pack],
                 city=[[v,pack] for v in s["city"]],aircraft=[[v,pack] for v in s["aircraft"]],
                 images=dict(textures=[d for _,d in images],blocks=static["grid"]))
    ray=dict(generation=trace["generation"],scene2=50,colors3=800,relief5=1,vehicle6=10,
             paint7=448,vehicle_input=trace["vehicle"],sizes20=[16,800,448])
    main=dict(globals=s["globals"],static=static,ray=ray,
              attachments=[[k,10,10,30,k in (5,6)] for k in (5,6,7,9,10)])
    bits=s["globals"].copy()
    bits[119]=0x435b0000
    bindings=dict(shadow_ray=ray,main=main,probe=dict(main,globals=bits),
                  mirror=dict(main,globals=s["mirror"]["globals"]),mirror_readers=2)
    draw=dict(fine=[[7,[1,2,3],pack,1]],water=[[0,6]],grid_bytes=24)
    bindings.update(producers=[dict(slot=6,globals=s["globals"],static=static)],draws=[draw,deepcopy(draw)])
    s["sources"]=dict(assets,packed=packed,installed=dict(site="Renderer.pending.try_recv",serial=5,objects=objects),
                      bindings=bindings)


def blocked(label,fn):
    try: fn()
    except (ValueError,KeyError) as e:
        print("BLOCK",label,str(e)[:112])
    else:
        raise AssertionError("incorrect acceptance "+label)


def controls(root):
    table=wire.family(variant="GC3")[0]
    runs=[root/plane for plane in wire.PLANES]
    for p in wire.PLANES:
        mock.make(root,p,table,"zero",True)
    def run(name,pub=None):
        d=root/name
        d.mkdir()
        return gi.verify_gi(runs,d,NORA,table,True,published=pub)
    report,code=run("gc3")
    check(code==2 and report["status"]=="INVALID" and report["variant"]=="GC3" and len(report["timeline"])==690
          and "glass_coverage" in report["frames"]["GP-East/frame-0570"]["missing"] and
          len([v for v in report["frames"].values() if "glass_coverage" in v["missing"]])==1,
          "single no-ray row not isolated")
    print("BLOCK 221 GC3 4 x 690 rows, 34 captures including 0570 with no glass")
    valid=root/"valid"
    valid.mkdir()
    for p in wire.PLANES:
        mock.make(valid,p,table,"",True)
    report,code=gi.verify_gi([valid/p for p in wire.PLANES],valid,NORA,table,True)
    check(code==2 and report["status"]=="REVIEW_REQUIRED" and len(report["frames"])==34,
          "full four-plane GC3 receipts")
    print("OK GC3 synthetic four planes limited to review")
    binding={}
    fixed=dict(report["frames"]["Nora-04"]["headers"]["A-E"],nora=0,shot=46,library="1",town=1)
    gi.bind_frame(binding,fixed)
    blocked("fixed 46/49 switched town",lambda:gi.bind_frame(binding,dict(fixed,shot=49,town=5,town_sha256="e"*64)))
    blocked("fixed 46/49 switched library",lambda:gi.bind_frame(binding,dict(fixed,shot=49,library="4")))
    normal=dict(epoch_id=7,cb_epoch=7,fallback_reason="Normal")
    check(wire.epoch({}) is None and wire.epoch(normal)==(7,"Normal",7),"epoch evidence")
    for reason in ("DynamicGateHardware","PolicyPeriodA","FaultFallbackA","BootA"):
        blocked("receipt "+reason,lambda:wire.epoch(dict(normal,fallback_reason=reason)))
    blocked("partial receipt epoch",lambda:wire.epoch(dict(epoch_id=7)))
    blocked("receipt callback late",lambda:wire.epoch(dict(normal,cb_epoch=5)))
    blocked("receipt/dispatched epoch",lambda:wire.epoch(normal,dict(normal,epoch_id=4,cb_epoch=4)))
    pub=mock.evidence(report)
    for r in pub["runs"].values():
        for f in r["frames"].values():
            f.update(epoch_id=3,cb_epoch=3,fallback_reason="Normal")
    blocked("external callback injection",lambda:gi.publication(pub,report["runs"],report["frames"]))
    for f in report["frames"].values():
        for h in f["headers"].values():
            h.update(recorded_epoch=(3,"Normal",3),scene_snapshot_id="s3")
    gi.publication(pub,report["runs"],report["frames"])
    for key,value in (("epoch_id",4),("cb_epoch",2),("fallback_reason","FaultFallbackA"),("snapshot","late")):
        changed=deepcopy(pub)
        changed["runs"]["G-E"]["frames"]["Nora-04"][key]=value
        blocked(key,lambda:gi.publication(changed,report["runs"],report["frames"]))
    d=runs[0]/"data"
    receipt=read_json(d/"Nora-04.gp219.json")
    s=receipt["inputs"]
    lab=receipt["lab"]
    blocked("missing C03 v2 content",lambda:wire.seal(dict(lab,content="")))
    blocked("wrong C03 version",lambda:wire.seal(dict(lab,seal_version=1)))
    blocked("changed content",lambda:wire.installed_content(s,dict(lab,content="a"*16)))
    for label,fields in (("q1 dusk daylight",dict(library=2,town=2,selection=[True,False,False,False])),
                         ("q1 dusk hardware",dict(library=1,town=1,selection=[False]*4)),
                         ("q2 dusk clear",dict(quality=2))):
        blocked(label,lambda:wire.select(dict(s,**fields),lab,dict(weather="0")))
    for i in (88,91,168,176,183):
        bad=deepcopy(s)
        bad["globals"][i]^=1
        blocked("Globals "+str(i),lambda:wire.select(bad,lab,dict(weather="0")))
    for period,lib in enumerate((2,3,1,4)):
        for q in (1,2):
            g=s["globals"].copy()
            g[88:92]=wire.SUN_BITS[period]
            if period==2: g[177],g[183]=0x3f800000,0x41b80000
            selected=lib if q==1 else 1
            state=dict(s,globals=g,period=period,quality=q,library=selected,town=selected,
                       selection=[selected in (2,3),selected==3,selected==4,False])
            check(wire.select(state,lab,dict(weather="0"))==(selected,selected),"bad normal selection")
            if selected!=1:
                blocked(f"p{period} q1 fallthrough",lambda:wire.select(
                    dict(state,library=1,town=1,selection=[False]*4),lab,dict(weather="0")))
    night=dict(state,quality=1,town=5,selection=[False,False,False,True])
    blocked("mixed while nocturnal loaded",lambda:wire.select(night,lab,dict(weather="0")))
    fallback=deepcopy(lab)
    fallback["libs"]["nocturnal"].update(loaded=False,sha256="",origin="-",note="compile err")
    fallback["libs"]["night"].update(loaded=True,sha256=table["A-E"]["5"],origin="GP")
    fallback["seal"]=wire.seal(fallback)
    wire.check_lab(dict(receipt,lab=fallback,seal=fallback["seal"]),receipt,1,5,table)
    check(wire.select(night,fallback,dict(weather="0"))==(1,5),"mixed fallback gate")
    for full,extra in ((True,True),(False,False),(False,None)):
        bad=deepcopy(fallback)
        bad["libs"]["nocturnal"]["loaded"]=full
        bad["libs"]["night"]["loaded"]=extra
        blocked("night load "+str((full,extra)),lambda:wire.select(night,bad,dict(weather="0")))
    print("OK all period/q combinations and recorded mixed town")
    g=struct.unpack("<192f",struct.pack("<192I",*s["globals"]))
    m=deepcopy(s)
    m["mirror"]["globals"][0]=0x42f60000
    blocked("mirror vp",lambda:wire.pass_evidence(m,g))
    for label,path in (("stale install",["installed","serial"]),("wrong producer",["bindings","producers",0,"slot"]),
                       ("replay draw",["bindings","draws",1,"grid_bytes"]),("stale texture",["bindings","main","static","images",1,1,5]),
                       ("stale shadow",["bindings","shadow_ray","generation"]),("missing page",["packed","active"]),
                       ("wrong ray",["bindings","main","ray","colors3"]),("epoch",["bindings","probe","globals",119])):
        mutated=deepcopy(s)
        v=mutated["sources"]
        for k in path[:-1]: v=v[k]
        v[path[-1]]=0 if label!="missing page" else []
        blocked(label,lambda:src.validate_sources(mutated))
    tables=[rows(d/n) for n in ("flight.csv","route218.csv","nora.csv")]
    for j,key,value in ((0,"low_power","1"),(1,"actual","A"),(2,"aircraft","Arc49"),(2,"planar","0"),
                        (0,"weather","2"),(2,"cx","NaN"),(1,"resources","wrong")):
        bad=deepcopy(tables)
        bad[j][548][key]=value
        blocked("549 "+key,lambda:audit.ordered_tables(bad,1,1,"GP","GP",3,table["A-E"]["3"],"1"*16,NORA,0,visibility=0,full=True))
    log=runs[0]/"launch.log"
    original=log.read_text()
    log.write_text(original.replace("night=-:-","night=GP:"+"a"*64))
    mock.seal(runs[0])
    badlog,_=run("wrong_log")
    check(badlog["status"]=="INVALID" and "log" in badlog["invalid"][0],"replaced log accepted")
    print("BLOCK C03 log substitution")
    log.write_text(original)
    a=read_json(runs[0]/"after.json")
    a["app"]["bundleIdentifier"]="wrong"
    (runs[0]/"after.json").write_text(json.dumps(a))
    mock.seal(runs[0])
    blocked("bundle",lambda:run("wrong_app"))
    blocked("eligible False",lambda:gp.library_for(1,1,0,visibility=0,route=dict(mixed_night=False,map=False,preview=False,
            eligible=False,library=1,reason="specialization_unavailable")))
    bad=dict(common=dict(build=219,device="test",os="cpu",quality=1,scene="x",weather=0,visibility=0,rt=1,fx=1,
             aircraft="Arc07",replay="fixed",resources="1"*16,input=[3,2],output=[6,4],period=0),
             arm="A",requested="A",run="x",library_sha256="0"*64,frames={"21":dict(frame=1,camera={"x":"NaN"})})
    blocked("absent library",lambda:validate_record(bad,["21"],"color","A"))
    hashes=dict(zip(wire.LIBS,table["G-E"].values()))
    r=dict(tool="msl219 R3",mode="on",package=True,frozen=hashes,cand_sha256=hashes,
           allow_bind=[],allow_ray_kernel=[],waive=[],allow_missing=[],findings=[dict(level="INFO")])
    def bind(record,sha):
        text=json.dumps(record)
        registry.bound_receipt(dict(library=3,candidate_gp_sha=sha,m1_text=text,
                                   payload="G1",candidate_slots=hashes,inactive_slots_measured=False,
                                   m1_sha=hashlib.sha256(text.encode()).hexdigest()))
    blocked("single INFO shell",lambda:bind(r,hashes["clear_dusk"]))
    from r4_controls import toy_receipt
    r=toy_receipt(hashes)
    bind(r,hashes["clear_dusk"])
    blocked("wrong M1 candidate",lambda:bind(r,"f"*64))
    blocked("M1 waiver",lambda:bind(dict(r,allow_ray_kernel=["airHit"]),hashes["clear_dusk"]))
    print("OK R3 negative controls")


if __name__=="__main__":
    tmp=Path(__file__).resolve().parent/"tmp"
    tmp.mkdir(exist_ok=True)
    with patch.dict(wire.SIZES,{1:(3,2),2:(6,4)}):
        controls(Path(mkdtemp(dir=tmp,prefix="r3-")))
