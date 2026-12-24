"""M5 offline receipt controls. Each mutation gets a new outer hash inventory."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import struct
from tempfile import mkdtemp
from unittest.mock import patch
import zlib

import batch
import commute
import field_review
import gi220
import gi_negative as fixture
import gi_protocol as wire
import grade_pin
import prepare
import selection
import stratify
from r4_controls import toy_receipt
from r6_controls import blocked
from verify import check,read_json,digest

HERE=Path(__file__).resolve().parent


def matrix():
    path=HERE/"evidence/peer/libtable2.json"
    rows=read_json(path)
    check(digest(path)=="e11f64657c9b848f27673174ab9ebc95427c94d424290c164ba8bdb3baa4554d"
          and rows==selection.table.rows() and len(rows)==576,"M1 table mismatch")
    for row in rows:
        keys=("period","quality","weather","nocturnal_loaded","visibility")
        allowed,why=selection.expected(*(row[k] for k in keys))
        check(sorted(allowed)==row["libraries"] and why==row["why"],"table disagreement")
    for v,m in enumerate(selection.METRES):
        check(selection.visibility(dict(visibility=v,visibility_m=m))==v,"visibility units")
        for w in range(3):
            slot=3 if not (v or w) else 2
            check(selection.observe(str(slot),1,1,w,None,v,"test")==slot,"wrong dusk")
        check(selection.observe("2",0,1,0,None,v,"day")==2,"day inferred climate")
    for value in (True,0.0,"0",4,-1):
        blocked("invalid visibility "+repr(value),"invalid visibility",lambda:selection.visibility({"visibility":value}))
    for observed in ("0","1"):
        blocked("fallback "+observed,"真实回退",lambda:selection.observe(observed,1,1,0,None,1,"dusk"))
    for observed in ("2","3"):
        blocked("missing visibility "+observed,"missing visibility",lambda:selection.observe(observed,1,1,0,None,None,"dusk"))
    for w,v in ((1,0),(0,1),(0,2),(0,3)):
        blocked("wrong clear dusk "+str((w,v)),"自报矛盾",lambda:selection.observe("3",1,1,w,None,v,"dusk"))
    blocked("unknown weather","missing selection evidence",lambda:selection.observe("2",1,1,3,None,1,"dusk"))
    print("OK M1 expected 576 rows. judge(3,1,1,0,True,None)",selection.table.judge(3,1,1,0,True,None),
          "M5 missing visibility, no promotion")


def app_for(d):
    crc={k:f"{zlib.crc32((d/k).read_bytes()):08x}" for k in ("flight.csv","route218.csv","21.png")}
    lab=read_json(d/"21.gp219.json")["lab"]
    return dict(read_json(d.parent/"run.json"),lab=lab,schema=1,interrupted=False,selectors=1,
                end_low_power=0,model="CPU",os="fixture",gpu="CPU",files_crc32=crc,rows=1)


def put(d,app):
    (d/"photos219.json").write_text(json.dumps(app))
    fixture.seal(d.parent)


def fixed(root,variant):
    table=wire.family(variant=variant)[0]
    for plane in wire.PLANES:
        fixture.make(root,plane,table)
    paths=[root/p for p in wire.PLANES]
    d=paths[0]/"data"
    files={"21.png":digest(d/"21.png")}
    def regular():
        return prepare.fixed_record(d,files)
    def direct():
        return gi220.run(d,"A-E",["21"],False,set(),variant)
    def compare(name):
        out=root/name
        out.mkdir()
        return gi220.verify_gi(paths,out,["21"],table)[0]
    blocked("absent fixed","missing sealed photos219.json",regular)
    history=stratify.historical_fixed(d,read_json(d.parent/"run.json"))
    check(history["grade"]=="INCOMPLETE" and "photos219.json" in history["missing"],"app fabricated")
    for base in paths[1:]:
        put(base/"data",app_for(base/"data"))
    old=compare("legacy")
    check(old["coverage"]["app_receipts"]==3 and old["evidence_grade"]=="INCOMPLETE" and
          "A-E.app_identity_crc_end_state" in old["frames"]["21"]["missing"],"missing app lost")
    good=app_for(d)
    put(d,good)
    check(regular()["common"]["visibility"]==0 and direct()["nora"] is False,"fixed mistaken for Nora")
    result=compare("current")
    frame=result["frames"]["21"]
    check(result["status"]=="REVIEW_REQUIRED" and result["coverage"]["app_receipts"]==4 and
          not any(k.startswith("nora.") for k in frame["proved"]) and
          all(p+".app_identity_crc_end_state" in frame["proved"] for p in wire.PLANES),
          "fixed app crossover")
    check(not frame["headers"]["A-E"]["nora"],"photo mislabeled as Nora")
    print("OK",variant,"fixed four planes, absent app stays missing, complete receipt stays diagnostic")
    for label,mut,reason in (
            ("weather",dict(weather=1),"app weather conflict"),
            ("weather bool",dict(weather=False),"app weather conflict"),
            ("visibility",dict(visibility=1),"visibility conflict"),
            ("visibility meters",dict(visibility_m=3500),"visibility conflict"),
            ("interrupted",dict(interrupted=True),"device identity"),
            ("device",dict(model="other"),"device identity"),
            ("wrong plane",dict(plane="G-E"),"app mismatch"),
            ("wrong rows",dict(rows=2),"row count"),
            ("CRC",dict(files_crc32=dict(good["files_crc32"],**{"21.png":"00000000"})),"wrong app CRC"),
            ("CRC subset",dict(files_crc32={"21.png":"00000000"}),"CRC inventory")):
        put(d,dict(good,**mut))
        for fn in (regular,direct):
            blocked(fn.__name__+" "+label,reason,fn)
    for key in ("weather","visibility"):
        put(d,{k:v for k,v in good.items() if k!=key})
        for fn in (regular,direct):
            blocked(fn.__name__+" absent "+key,"missing app "+key,fn)
    other=deepcopy(good)
    other["lab"]["resources"]="2"*16
    other["lab"]["seal"]=wire.seal(other["lab"])
    put(d,other)
    blocked("photo launch conflict","photo lab/log",direct)
    put(d,dict(good,lab=dict(good["lab"],extra="not on command")))
    changed=compare("different-lab")
    check(changed["status"]=="INVALID" and "app and command lab mismatch" in changed["invalid"][0],
          "app receipt differed from command")
    put(d,good)
    route=d/"route218.csv"
    original_route=route.read_bytes()
    for lib in ("0","1"):
        row=next(csv.DictReader(original_route.decode().splitlines()))
        row["library"]=lib
        with route.open("w") as out:
            writer=csv.DictWriter(out,fieldnames=row)
            writer.writeheader()
            writer.writerow(row)
        put(d,app_for(d))
        for fn in (regular,direct):
            blocked(fn.__name__+" observed "+lib,"真实回退",fn)
    route.write_bytes(original_route)
    put(d,good)
    p=d/"flight.csv"
    original=p.read_bytes()
    for field,value,reason in (("visibility",1,"visibility conflict"),("weather",2,"settings drift")):
        row=next(csv.DictReader(original.decode().splitlines()))
        row[field]=value
        with p.open("w") as out:
            writer=csv.DictWriter(out,fieldnames=row)
            writer.writeheader()
            writer.writerow(row)
        put(d,app_for(d))
        for fn in (regular,direct):
            blocked(fn.__name__+" row "+field,reason,fn)
        p.write_bytes(original)
    put(d,good)
    # Retain the failed run when no Nora group survived.
    put(d,dict(good,interrupted=True))
    data=stratify.collect(root.parent,wire.BUILDS[variant])
    check(len(data["inventory"])==4 and data["status"]=="INVALID" and not data["groups"]
          and data["totals"]=={"INVALID":1,"GP_SEPARATE":3},
          "empty denominator disappeared")
    orphan=root/"lost"/"data"
    orphan.mkdir(parents=True)
    ledger=stratify.collect(root.parent,wire.BUILDS[variant])
    check(ledger["planned"]==5 and ledger["totals"]["INVALID"]==2,"missing run not counted")
    print("BLOCK orphan retained, original invalid retained",ledger["totals"])
    state=read_json(d/"21.gp219.json")["inputs"]
    for v in (1,2,3):
        fog=deepcopy(state)
        fog["globals"][176]=struct.unpack("<I",struct.pack("<f",selection.METRES[v]))[0]
        fog.update(selection=[True,False,False,False],library=2,town=2)
        check(wire.select(fog,good["lab"],dict(weather="0"))==(2,2),"wrong GP fog selection")
    print("OK retained GP-only inventory and GP atmosphere mapping",variant)


def static():
    slots=dict(zip(grade_pin.LIBS,["a"*64]*5))
    slots.update(night=grade_pin.A1_NIGHT,hardware=grade_pin.A1_HARDWARE)
    r=dict(toy_receipt(slots),night_policy="a1",
           frozen_from=dict(kind="apply",tool="apply219 R5",sha256="c"*64))
    check(grade_pin.load(grade_pin.LOCAL).receipt_grade(r)[0]=="准入" and
          grade_pin.receipt_grade(r)[0]==field_review.assess(json.dumps(r))=="受限准入",
          "night override elevated")
    print("BLOCK A1 hardware plus A1 night override, frozen grade unchanged")
    hw=b"base\nx\ny\nz\nx\ny\nz\n"
    day=hw.replace(b"base",b"special")
    cand=hw.replace(b"y",b"patch",1)
    correct=day.replace(b"y",b"patch",1)
    wrong=day[:-4]+b"patch\nz\n"
    check(commute.compare(hw,day,cand,correct)["status"]=="TEXT_ONLY","offset mismatch")
    mismatch=commute.compare(hw,day,cand,wrong)
    check(mismatch["context_free_equal"] and not mismatch["exact_reconstruction"] and
          mismatch["status"]=="REVIEW_DIFFERENCE","same hunk in wrong function")
    check(commute.compare(hw,day,b"new"+hw,day)["status"]=="SPECIALIZATION_OVERLAP","overlap")
    print("BLOCK equal delta at wrong location, overlap cannot promote")


def attempts():
    data=batch.snapshot()
    records=batch.checks(data)["checked"]["records"]
    first=json.loads(data[batch.NEW+"intake-220/intake.json"])
    f=next(r for r in first["runs"] if r["arm"]=="F")
    link=dict(build=220,rows=[dict(run=f["run"],arm="F",plane=None)])
    batch.link(link,records,first)
    f["fields"]["M1 静审"]["text"]=f["fields"]["M1 静审"]["text"].replace("adm220","adm221")
    blocked("cross-run check name","wrong static receipt",lambda:batch.link(link,records,first))
    steps=data[batch.NEW+"status.txt"].splitlines()
    receipts={x.decode().split()[1][3:] for x in steps if b"-" in x and x.decode().split()[1].startswith("回读-")}
    check(batch.task_steps(b"\n".join(steps),receipts)==44,"bad step fixture")
    blocked("missing child","step inventory",lambda:batch.task_steps(b"\n".join(steps[:-1]),receipts))
    blocked("child failed","task status",lambda:batch.task_steps(
        b"\n".join(steps).replace(b"rc=0",b"rc=1",1),receipts))
    blocked("duplicate child","duplicate",lambda:batch.task_steps(b"\n".join(steps+[steps[0]]),receipts))
    key=batch.NEW+"adm221-FS.json"
    blocked("same FS from another build","context",lambda:batch.checks(
        dict(data,**{key:data[batch.NEW+"adm220-FS.json"]})))
    blocked("first pass as receipt","context",lambda:batch.checks(
        dict(data,**{key:data[batch.NEW+"read-adm221-FS.json"]})))
    changed=json.loads(data[key])
    changed["cand_sha256"]["night"]="e"*64
    blocked("inactive slot drift","M1 grade",lambda:batch.checks(dict(data,**{key:json.dumps(changed).encode()})))


def main():
    tmp=HERE/"tmp"
    tmp.mkdir(exist_ok=True)
    root=Path(mkdtemp(dir=tmp,prefix="r8-"))
    matrix()
    static()
    attempts()
    with patch.dict(wire.SIZES,{1:(3,2),2:(6,4)}):
        for variant in ("GI","GC3"):
            fixed(root/variant/"test",variant)
    print("OK R8 controls")


if __name__=="__main__":
    main()
