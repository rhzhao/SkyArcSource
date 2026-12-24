"""Independent CPU fixtures. All inputs synthetic, writes confined to local tmp."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch
import zlib
import numpy as np

import gc3_sources
import gi_negative as fixture
import gi_protocol as wire
import grade_pin as grade
import period_lock
import pixels
import prepare
import proof
import registry
import strata
from patch import frozen
from r4_controls import block,toy_receipt
from verify import EFFECTS,check,digest,read_json,save


def receipts(root):
    h={k:hashlib.sha256(k.encode()).hexdigest() for k in grade.LIBS}
    r=toy_receipt(h)
    text=json.dumps(r)
    source,v=next((k,v) for k,v in frozen("sources.json")["variants"].items()
                  if v["arm"]=="G" and v["library"]==3)
    approval=dict(payload="G1",source_sha=source,library=3,target_arm="G",candidate_slots=h,
                  baseline_gp_sha=frozen("fingerprints.json")["3"]["G1"],candidate_gp_sha=h["clear_dusk"],
                  baseline_package="1"*64,candidate_package="2"*64,m1_sha=wire.sha(text.encode()))
    raw=json.dumps(approval)
    reg=dict(approval,approval_text=raw,m1_text=text,inactive_slots_measured=False)
    pin=wire.sha(raw.encode())
    registry.validate(reg,pin)
    block("G1 external pin",lambda:registry.validate(reg,"f"*64))
    for slot in grade.LIBS:
        changed=dict(h,**{slot:"a"*64})
        wrong=json.dumps(toy_receipt(changed))
        corrupt=dict(reg,m1_text=wrong,m1_sha=wire.sha(wrong.encode()))
        block("G1 swapped "+slot,lambda:registry.bound_receipt(corrupt))
        block("G1 coordinated edit "+slot,lambda:registry.validate(dict(corrupt,candidate_slots=changed),pin))
    block("inactive is unmeasured",lambda:registry.validate(dict(reg,inactive_slots_measured=True),pin))
    split=dict(r,mode="split")
    check(proof.classify(split,h,True,"FS")["static_grade"]=="受限准入","split elevated")
    block("split applied to F",lambda:proof.classify(split,h,True,"F"))
    block("missing frozen",lambda:proof.classify(dict(r,frozen=None),h))
    block("stale R4",lambda:proof.classify(dict(r,tool="msl219 R4"),h))
    old=grade.receipt_grade(dict(r,frozen=None))
    fresh=grade.receipt_grade(r)
    check(grade.lowest([old,fresh])==grade.lowest([fresh,old])==old,"order-dependent downgrade")
    h=dict(h,night=grade.A1_NIGHT)
    mixed=dict(toy_receipt(h),night_policy="a1")
    view=proof.classify(mixed,h,True)
    check(view["static_grade"]=="受限准入" and view["fallback_slots"]==["night"],"mixed family elevated")
    path=root/"night.json"
    save(path,mixed)
    block("mixed source proposed as whole",lambda:period_lock.policy("GC3",31,path))
    print("OK five-slot receipt, split and fallback")


def fixed(root):
    table=wire.family(variant="GC3")[0]
    fixture.make(root,"A-E",table)
    base=root/"A-E"
    d=base/"data"
    meta=read_json(base/"run.json")
    lab=read_json(d/"21.gp219.json")["lab"]
    crc={k:f"{zlib.crc32((d/k).read_bytes()):08x}" for k in ("flight.csv","route218.csv","21.png")}
    clean=dict(meta,lab=lab,schema=1,interrupted=False,selectors=1,end_low_power=0,
               model="CPU",os="fixture",gpu="CPU",files_crc32=crc)
    path=d/"photos219.json"
    files={"21.png":digest(d/"21.png")}
    def put(app):
        path.write_text(json.dumps(app))
        fixture.seal(base)
    def test():
        return prepare.fixed_record(d,files)
    put(clean)
    test()
    for name in ("interrupted","end_low_power","recovery","selectors","model","os","gpu","files_crc32"):
        broken=deepcopy(clean)
        del broken[name]
        put(broken)
        block("fixed missing "+name,test)
    for field,value in (("selectors",0),("model","Other"),("gpu","GPU2"),("os","x"),
            ("files_crc32",dict(crc,**{"21.png":"00000000"})),
            ("files_crc32",{"21.png":crc["21.png"]}),
            ("lab",dict(lab,rt=lab["rt"].replace("rt=true","rt=false"))),
            ("lab",dict(lab,rt=lab["rt"]+" active=false"))):
        put(dict(clean,**{field:value}))
        block("fixed wrong "+field,test)
    for name in ("before.json","after.json","run.json","launch.log"):
        put(clean)
        receipt=read_json(base/"complete.json")
        del receipt["hashes"][name]
        (base/"complete.json").write_text(json.dumps(receipt))
        block("unsealed "+name,test)
    put(clean)
    (d/"extra.csv").write_text("unsealed")
    block("outside inventory",test)
    print("OK fixed sealing, CRC, device, RT")


def local_rebuild(root):
    s=read_json(root/"A-E/data/21.gp219.json")["inputs"]
    frozen_initial=deepcopy(s["sources"]["installed"])
    b=s["sources"]["bindings"]
    trace=s["trace"]
    trace.update(generation=9,scene_snapshot_id="new")
    s["scene_snapshot_id"]="new"
    for obj in (s["mirror"],s["shadow"],b["shadow_ray"],b["main"]["ray"],b["mirror"]["ray"],b["probe"]["ray"]):
        obj.update(generation=9,scene_snapshot_id="new")
    s["foliage"]["scene_snapshot_id"]="new"
    s["sources"]["trace_commit"]=dict(install_serial=frozen_initial["serial"],trace_generation=9,
          content=frozen_initial["content"],resources=frozen_initial["resources"],world=s["world"],
          trace=deepcopy(trace),scene_snapshot_id="new")
    gc3_sources.validate_sources(s)
    check(s["sources"]["installed"]==frozen_initial and frozen_initial["objects"]["trace"]!=trace,
          "rewrote installed Trace")
    for field in ("mirror","shadow","foliage"):
        broken=deepcopy(s)
        broken[field]["scene_snapshot_id"]="old"
        block("stale "+field,lambda:gc3_sources.validate_sources(broken))
    for field,value in (("install_serial",90),("trace_generation",8),("scene_snapshot_id","old"),
                        ("trace",frozen_initial["objects"]["trace"])):
        broken=deepcopy(s)
        broken["sources"]["trace_commit"][field]=value
        block("local rebuild "+field,lambda:gc3_sources.validate_sources(broken))
    del s["sources"]["trace_commit"]
    block("no local commit",lambda:gc3_sources.validate_sources(s))
    print("OK immutable initial Trace and bound frame-local rebuild")


def masks(root):
    path=root/"slots.json"
    save(path,toy_receipt(proof.named(wire.family(variant="GC3")[2]["GC3"])))
    cfg=period_lock.policy("GC3",4,path)
    for mask in (0,1,15,16,32,True):
        block("period mask "+str(mask),lambda:period_lock.policy("GC3",mask,path))
    for weather,slot in ((0,3),(1,2),(2,2)):
        row=cfg["slots"][grade.LIBS[slot-1]]
        h=row["sha256"]
        binding=dict(scene_snapshot_id="frame",epoch_id=2,owner=row["owner"],library_sha256=h,town_sha256=h)
        stamp=dict(policy=cfg,period=1,quality=1,weather=weather,visibility=0,mixed=False,library=slot,town=slot,
                   actual=row["owner"],requested="GC3",reason=row["reason"],revoked_mask=0,cb_epoch=2,
                   effects=dict.fromkeys(EFFECTS,binding),**binding)
        check(period_lock.observe(cfg,stamp)==("CANDIDATE_ONLY" if weather==0 else "POLICY_A_ONLY"),
              "wrong weather mapping")
        block("wrong weather branch",lambda:period_lock.observe(cfg,dict(stamp,weather=int(not weather))))
        for effect in EFFECTS:
            changed=deepcopy(stamp)
            del changed["effects"][effect]
            block("missing effect "+effect,lambda:period_lock.observe(cfg,changed))
    stamp.update(run="CPU",serial=61)
    obs={k:v for k,v in stamp.items() if k not in ("policy","requested","owner")}
    witness=dict(schema="M5-independent-observation-1",policy_sha256=wire.fingerprint(cfg),observed=obs)
    s=root/"stamp.json"
    w=root/"witness.json"
    save(s,stamp)
    save(w,witness)
    pin=digest(w)
    check(period_lock.corroborate(cfg,s,w,pin)["status"]=="REVIEW_REQUIRED","self-approval")
    block("same file witness",lambda:period_lock.corroborate(cfg,s,s,digest(s)))
    block("no external witness",lambda:period_lock.corroborate(cfg,s,None,None))
    block("wrong witness pin",lambda:period_lock.corroborate(cfg,s,w,"0"*64))
    s.write_text(json.dumps(dict(stamp,serial=62)))
    block("stale witness",lambda:period_lock.corroborate(cfg,s,w,pin))
    print("OK clear, sea fog, gusts and required effects")


def states():
    a=np.zeros((2,3,4),np.uint8)
    b=a.copy()
    b[1,2,0]=3
    refs=[a,a,a,b,b]
    labels=list("abcde")
    low,high,_=pixels.floor(refs,labels)
    old,_=pixels.cross(refs,labels,low,high,b,"f")
    check(old["outside"]["pixels"]==old["novel"]==0,"wrong old-envelope fixture")
    samples=[(label,(int(i>2),),refs[i]) for i,label in enumerate(labels)]
    def check_state(k,x):
        return strata.compare(samples,[("f",(k,),x)],lambda value:value)["comparisons"][0]
    check(check_state(0,a)["status"]=="COLOR_STRATIFIED_ONLY","clean stratum")
    check(check_state(0,b)["status"]=="ROLLBACK_A","cross-state leak")
    check(check_state(2,b)["reason"]=="STRATUM_UNMATCHED","absent stratum")
    samples[1]=("b",(0,),b)
    check(check_state(0,b)["reason"]=="STRATUM_AMBIGUOUS","ambiguous stratum")
    print("OK same-state only, reject cross-state, missing and ambiguous baselines")


if __name__=="__main__":
    tmp=Path(__file__).parent/"tmp"
    tmp.mkdir(exist_ok=True)
    root=Path(mkdtemp(dir=tmp,prefix="r5-"))
    with patch.dict(wire.SIZES,{1:(3,2),2:(6,4)}):
        receipts(root)
        fixed(root)
        local_rebuild(root)
        masks(root)
        states()
    print("OK R5 controls")
