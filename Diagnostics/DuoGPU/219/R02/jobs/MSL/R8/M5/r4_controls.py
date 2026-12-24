#!/usr/bin/env python3
"""Tiny local fixtures only. No signing or runtime sources."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch
import struct
import zlib

import audit
import gc3_sources
import gi_protocol as wire
import gi220 as gi
import gi_negative as fixture
from grade_pin import LIBS
import period_lock
import prepare
import proof
from verify import check,read_json,save,digest,NORA


def toy_receipt(hashes):
    rows=[]
    for k in LIBS:
        rows.append(dict(cat="形状",level="INFO",lib=k,where=k,
                         msg=json.dumps(dict(added=[],changed=["toy"],removed=[]))))
        if k!="hardware":
            rows.append(dict(cat="链",level="INFO",lib=k,where=k,msg="synthetic"))
    return dict(tool="msl219 R5",cand_dir="toy",schema=5,blind=["synthetic"],mode="on",
                frozen_from=dict(kind="readback",sha256=proof.slot_digest(hashes),tool=None),package=True,night_policy="chain",cand_sha256=hashes,
                frozen=hashes,waive=[],allow_missing=[],allow_bind=[],allow_ray_kernel=[],findings=rows)


def block(name,fn):
    try:
        fn()
    except (ValueError,KeyError,FileNotFoundError) as exc:
        print("BLOCK",name,str(exc)[:90])
        return
    raise AssertionError("accepted "+name)


def controls(root):
    table=wire.family(variant="GC3")[0]
    runs=[root/p for p in wire.PLANES]
    for plane in wire.PLANES:
        fixture.make(root,plane,table,"zero",True)
    for i in (1,3):
        d=runs[i]/"data"
        p=d/"Nora-04.gp219"
        line,data=p.read_bytes().split(b"\n",1)
        raw=data[:8]*6
        crc=zlib.crc32(raw)
        p.write_bytes(line+b"\n"+raw+struct.pack("<I",crc))
        side=p.with_suffix(".gp219.json")
        side.write_text(json.dumps(dict(read_json(side),payload_crc32=crc)))
        fixture.seal(runs[i])
    result,code=gi.verify_gi(runs,root,NORA,table,True)
    row=result["frames"]["Nora-04"]
    check(code==1 and row["winners"]==dict(A=1,GC3=0) and
          row["status"]==result["status"]=="ROLLBACK_A" and
          result["frames"]["GP-East/frame-0570"]["status"]=="INVALID" and result["invalid"],
          "empty eastern winner or cross-frame regression hidden")
    print("ROLLBACK lost winner at 565 plus invalid both-empty 570")
    for left,right,enable,status in [(1,0,False,"ROLLBACK_A"),(0,1,True,"ROLLBACK_A"),
                                     (0,0,False,"INVALID"),(0,0,True,"REVIEW_REQUIRED")]:
        fake=dict(variant="GC3",review=[],invalid=[],timeline=[dict(proved=[],dispatch_differences={})],
                  allow_empty_night=enable)
        head=dict(serial=1,period=3,town=4,library="4",fallback_note="",recorded_epoch=None,
                  planar="0",inputs_sha256="x",trace_generation=1,sources_sha256=None)
        obs=dict(headers={"A-E":head},pixels=int(left!=right),
                 histogram={"A":[6-left,0,left],"GC3":[6-right,0,right]})
        audit.mark(fake,obs,"46")
        check(obs["status"]==status,"night regression hidden")
        print("OK night",left,right,status)
    d=runs[0]/"data"
    rec=read_json(d/"Nora-04.gp219.json")
    s=deepcopy(rec["inputs"])
    b=s["sources"]["bindings"]
    inst=s["sources"]["installed"]
    inst["serial"]=1
    for obj in (s,inst,s["trace"],inst["objects"]["trace"],s["shadow"],s["mirror"],s["foliage"],b["main"]["ray"],b["mirror"]["ray"],
                b["probe"]["ray"],b["shadow_ray"]):
        obj["scene_snapshot_id"]="same-frame"
    inst["trace_generation"]=s["trace"]["generation"]
    gc3_sources.validate_sources(s)
    print("OK explicit local Trace rebuild with generation above install counter")
    shock=deepcopy(s)
    bindings=shock["sources"]["bindings"]
    for key in ("main","mirror","probe"):
        bindings[key]["attachments"][-1][-1]=True
    bindings["producers"].insert(0,dict(bindings["producers"][0],slot=10))
    gc3_sources.validate_sources(shock)
    print("OK shock writer in slot 10 with producer")
    for key in ("main","mirror","probe"):
        bindings[key]["attachments"][2][-1]=True
    block("extra district writer",lambda:gc3_sources.validate_sources(shock))
    inst["serial"]=10
    inst["scene_snapshot_id"]="old"
    block("stale read after install",lambda:gc3_sources.validate_sources(s))
    inst["scene_snapshot_id"]="same-frame"
    inst["trace_generation"]+=1
    block("stale installed Trace",lambda:gc3_sources.validate_sources(s))
    block("unsigned period policy",lambda:wire.seal(dict(rec["lab"],period_mask=4)))
    block("missing cb_epoch",lambda:wire.epoch(dict(epoch_id=4,fallback_reason="Normal")))
    block("no publication stamps",lambda:gi.publication(fixture.evidence(result),result["runs"],result["frames"]))
    files={k+".png":digest(d/(k+".png")) for k in NORA}
    observed=prepare.nora_record(d,files)
    injected=deepcopy(observed)
    injected["common"]["package"]="f"*64
    injected["frames"]["Nora-04"].update(snapshot="fake",published={"shadow":"fake"})
    block("injected plan",lambda:prepare.observed_record(d,files,"nora",injected))
    save(d/"m5.json",injected)
    block("manual export overlay",lambda:prepare.entry(d,"nora",NORA,"color"))
    log=d.parent/"launch.log"
    good=log.read_text()
    for label,entry in (("duplicate",good+"\n"+good),("stale",good+"\nDuo219 stale"),
                        ("wrong other slot",good.replace("night=-:-","night=A:"+"f"*64)),
                        ("empty","")):
        log.write_text(entry)
        fixture.seal(d.parent)
        block("Nora launch "+label,lambda:prepare.nora_record(d,files))
    log.write_text(good)
    block("nonsealed launch",lambda:prepare.nora_record(d,files))
    fix=root/"fixed"
    fixture.make(fix,"A-E",table)
    data=fix/"A-E/data"
    png={"21.png":digest(data/"21.png")}
    block("fixed 221 lacks receipt",lambda:prepare.fixed_record(data,png))
    meta=read_json(data.parent/"run.json")
    lab=read_json(data/"21.gp219.json")["lab"]
    crc={n:f"{zlib.crc32((data/n).read_bytes()):08x}" for n in ("flight.csv","route218.csv","21.png")}
    save(data/"photos219.json",dict(meta,lab=lab,schema=1,interrupted=False,selectors=1,
         end_low_power=0,model="CPU",os="fixture",gpu="CPU",files_crc32=crc))
    fixture.seal(data.parent)
    prepare.fixed_record(data,png)
    meta["args"]+=["--quality","2"]
    (data.parent/"run.json").write_text(json.dumps(meta))
    fixture.seal(data.parent)
    block("fixed ambiguous args",lambda:prepare.fixed_record(data,png))
    print("OK formal metadata controls")


def grades(root):
    hashes=proof.named(wire.family(variant="GC3")[2]["GC3"])
    r=toy_receipt(hashes)
    proof.classify(r,hashes,True)
    diag=dict(r,package=False,allow_ray_kernel=["reflectedHit"])
    check(proof.classify(diag,hashes)["static_grade"]=="诊断","missing diagnostic grade")
    block("diagnostic masquerading as formal",lambda:proof.classify(diag,hashes,True))
    for label,v in [("shell",dict(r,findings=[dict(level="INFO")])),
                    ("missing freeze",dict(diag,frozen=None)),
                    ("omitted night chain",dict(r,findings=r["findings"][:-1])),
                    ("off",dict(r,mode="off")),("waived",dict(r,waive=["导数"])),
                    ("wrong slot",dict(r,cand_sha256=dict(hashes,night=hashes["hardware"]))),
                    ("unexpected kernel",dict(diag,allow_ray_kernel=["airHit"])),
                    ("night A1 lie",dict(r,night_policy="a1"))]:
        block("M1 "+label,lambda:proof.classify(v,hashes))
    path=root/"toy-check.json"
    save(path,r)
    cfg=period_lock.policy("GC3",4,path)
    block("mixed night owners",lambda:period_lock.policy("GC3",5,path))
    for p,key,owner in ((0,"daylight","A"),(1,"clear_dusk","GC3")):
        row=cfg["slots"][key]
        h=row["sha256"]
        bind=dict(scene_snapshot_id="snap",epoch_id=3,owner=owner,library_sha256=h,town_sha256=h)
        effects=dict.fromkeys(__import__("verify").EFFECTS,bind)
        stamp=dict(policy=cfg,period=p,quality=1,weather=0,visibility=0,mixed=False,library=2+p,town=2+p,
                   actual=owner,requested="GC3",reason=row["reason"],revoked_mask=0,cb_epoch=3,effects=effects,**bind)
        print("OK policy",p,period_lock.observe(cfg,stamp))
        for k,v in (("actual","A" if p else "GC3"),("reason","FaultA"),("cb_epoch",2),("revoked_mask",1),
                    ("effects",dict(effects,mirror=dict(bind,epoch_id=2)))):
            block("period "+k,lambda:period_lock.observe(cfg,dict(stamp,**{k:v})))
        fake=deepcopy(stamp)
        fake["policy"]["slots"]["night"]["sha256"]=h
        block("unselected library drift",lambda:period_lock.observe(cfg,fake))


if __name__=="__main__":
    tmp=Path(__file__).resolve().parent/"tmp"
    tmp.mkdir(exist_ok=True)
    root=Path(mkdtemp(dir=tmp,prefix="r4-"))
    with patch.dict(wire.SIZES,{1:(3,2),2:(6,4)}):
        controls(root)
        grades(root)
    print("OK R4 controls")
