"""Offline R7 controls with sealed synthetic stage CSVs and read-only archived source inputs."""
import csv
import json
from pathlib import Path
from tempfile import mkdtemp
import zlib

import build_index as bi
import evidence_scope
import field_review
from frozen_inputs import Archive, parse, sha
import gi_protocol as wire
import grade_pin as grade
import period_lock
import proof
from r6_controls import blocked
import selection
from stratify import stage
import text_index as ti
from verify import NORA,check,digest,save

HERE=Path(__file__).resolve().parent


def table_cases():
    count=0
    for period in range(4):
        for quality in range(4):
            for weather in range(3):
                for loaded in (True,False,None):
                    target=1
                    if quality==1:
                        target=(2,3 if weather==0 else 2,1,
                                None if loaded is None else 4 if loaded else 1)[period]
                    choices,_=selection.expected(period,quality,weather,loaded,0)
                    check(choices==({target} if target else set()),"unexpected route")
                    if target:
                        check(selection.library_for(period,quality,weather,loaded,0)==target,"bad library")
                    else:
                        blocked("unknown nocturnal","missing selection evidence",
                                lambda:selection.library_for(period,quality,weather,loaded,0))
                    count+=1
    check(selection.loaded({"libs":{"nocturnal":"x"}}) is None,"malformed row was trusted")
    for args in ((1,True,0,None),(1,1,None,None),(1,1,3,None),(9,1,0,None),(3,1,0,1)):
        blocked(str(args),"missing selection evidence",lambda:selection.library_for(*args))
    for key in ("220-2","221-3","221-01","221-x","220-","222-1"):
        blocked(key,"unknown build/period",lambda:evidence_scope.report_path(key))
    print("OK",count,"selection rows including 48 gust cases")
    r5=Archive("R5")
    cfg=period_lock.policy("GI",31,r5.root/"M5/evidence/receipts/GI-formal.json")
    for full,main,town in ((True,4,4),(False,1,5)):
        bind=dict(scene_snapshot_id="night",epoch_id=2,owner="GI",
                  library_sha256=cfg["slots"][grade.LIBS[main-1]]["sha256"],
                  town_sha256=cfg["slots"][grade.LIBS[town-1]]["sha256"])
        stamp=dict(policy=cfg,period=3,quality=1,weather=0,visibility=0,mixed=not full,library=main,town=town,
                   nocturnal_loaded=full,night_loaded=not full,actual="GI",requested="GI",reason="Normal",revoked_mask=0,
                   cb_epoch=2,effects=dict.fromkeys(period_lock.EFFECTS,bind),**bind)
        check(period_lock.observe(cfg,stamp)=="CANDIDATE_ONLY","night policy mismatch")
        blocked("false night claim","night fallback disagrees",lambda:period_lock.observe(
            cfg,dict(stamp,nocturnal_loaded=not full)))
        blocked("absent night load","missing selection evidence",lambda:period_lock.observe(
            cfg,dict(stamp,nocturnal_loaded=None)))
        for wrong in (None,full):
            blocked("town load "+str(wrong),"contradictory town load",lambda:period_lock.observe(
                cfg,dict(stamp,night_loaded=wrong)))
        print("OK expected main/town",main,town)


def stage_case(root,w,lib,wrong_row=False,visibility=0):
    # All files are created here. No captured runs or performance measurements.
    d=root/"data"
    d.mkdir(parents=True)
    meta=dict(ids=[s[-2:] for s in NORA],run="fixture",mode="nora-stages",quality=1,period=1,
              arm="A",build=220,weather=w,visibility=visibility,model="Arc07",recovery=False,lock="1"*64,
              args=["--quality","1","--run","fixture","--duo","nora-stages","--only-period","1"])
    if w is None:
        del meta["weather"]
    save(root/"run.json",meta)
    for item in ("before","after"):
        save(root/(item+".json"),dict(matched=True,product="CPU",os="fixture",osBuild="toy",
             devicePin="3"*64,app=dict(bundleIdentifier="org.skyarc.flightlab",bundleVersion="220")))
    slots=wire.family()[2]["A"]
    libs={k:dict(id=i,loaded=i!=5,note="",origin="A" if i!=5 else "-",
                 sha256=wire.RASTER if i==0 else slots[str(i)] if i!=5 else "")
          for i,k in enumerate(wire.ALL_LIBS)}
    lab=dict(schema=1,rt='name="CPU" apple9=true rt=true rt_render=true requested=true active=true',
             actual="A",requested="A",libs=libs,partial="",post=wire.POST,table="on",resources="1"*16)
    lab["seal"]=wire.seal(lab)
    (root/"launch.log").write_text(wire.summary(lab)+" rt=["+lab["rt"]+"]")
    flight,route,trace=[],[],[]
    for serial in range(1,691):
        tick=serial-61
        t=f"{tick/30:.5f}"
        sid=f"{1+sum(2*tick>=a+b for a,b in zip(wire.SHOTS,wire.SHOTS[1:])):02d}"
        flight.append(dict(id=sid,period=1,quality=1,rt=1,fx=1,weather=0 if wrong_row and serial==217 else w,
                     t=t,scene="test",city=1,x=0,y=0,z=0,speed=0,mach=0,bank=0,yaw=0,pitch=0,
                     streaming=0,skips=0,status=4,w=1536,h=1081,out_w=2853,out_h=2007,
                     interrupted=0,mist_test=0,full_mirror=0,low_power=0))
        route.append(dict(serial=serial,arm="A",requested="A",actual="A",library=lib,library_origin="A",
                          library_sha256=slots[str(lib)],resources=lab["resources"],planar=1,hidden_sea=0,
                          uploads=0,charged=0))
        trace.append(dict(serial=serial,id=sid,t=t,shot=0,aircraft="Arc07",planar=1,
                          uploads=0,charged_bytes=0,cx=0,cy=0,cz=0,agl=0,gear=0,throttle=0))
    for name,records in (("flight",flight),("route218",route),("nora",trace)):
        with (d/(name+".csv")).open("x") as out:
            writer=csv.DictWriter(out,fieldnames=records[0])
            writer.writeheader()
            writer.writerows(records)
    (d/"stages.csv").write_text("fixture\n")
    crc={p.name:f"{zlib.crc32(p.read_bytes()):08x}" for p in d.glob("*.csv")}
    save(d/"nora219.json",dict(meta,model="CPU",os="fixture",gpu="CPU",schema=1,rows=690,
         selectors=0,interrupted=False,end_low_power=0,files_crc32=crc,lab=lab))
    save(root/"complete.json",dict(run=meta["run"],hashes={str(p.relative_to(root)):digest(p)
         for p in root.rglob("*") if p.is_file()}))
    return stage(d,meta)


def archive_cases(tmp):
    r4,r5=Archive("R4"),Archive("R5")
    idx={b:bi.package(b) for b in (220,221)}
    old=[]
    for b in idx:
        path=f"M1/evidence/adm{b}-FS.json"
        old.append(bi.association(idx,"R4",path,r4.files[path],r4.raw(path)))
    a,b=old
    check(a["five_slots"]==b["five_slots"] and a["receipt_sha256"]!=b["receipt_sha256"],"FS witness lost")
    query={k:a[k] for k in ("build","package","manifest","arm","purpose","plane","receipt_sha256","five_slots")}
    check(bi.lookup(old,query)=="ARCHIVE_TEXT_ONLY","missing known source")
    check(bi.lookup(old+[a],query)=="AMBIGUOUS","ambiguous source accepted")
    for key in ("build","package","manifest","receipt_sha256"):
        check(bi.lookup(old,dict(query,**{key:b[key]}))=="MISSING","cross-package reuse")
    print("BLOCK FS cross-build identity, same slots and multiple sources")
    blocked("inactive night drift","source conflict",lambda:bi.lookup(old,
            dict(query,five_slots=dict(a["five_slots"],night="0"*64))))
    root=tmp/"dir"
    root.mkdir()
    for k in grade.LIBS:
        (root/(k+".metal")).write_text(k)
    bi.directory_slots(root)
    (root/"extra.metal").write_text("extra")
    blocked("extra library","inventory",lambda:bi.directory_slots(root))
    entry=parse((ti.PEER/"main-on.json").read_bytes())
    def key(r):
        return ti.text_key(r,entry["patch_sha256"],"on",entry["out_sha256"])
    key(entry)
    for name in ti.TOOLS:
        blocked("tool "+name,"checker drift",lambda:key(dict(entry,tools=dict(entry["tools"],**{name:"e"*64}))))
    blocked("no check_set","missing disk",lambda:key(dict(entry,lines=[])))
    blocked("mode swap","wrong text context",lambda:key(dict(entry,mode="split")))
    check(all(all(entry["out_sha256"][k]!=x["arms"]["F"][k] for k in grade.LIBS)
              for x in idx.values()),"F name borrowed")
    split=parse((ti.PEER/"main-split.json").read_bytes())
    check(split["out_sha256"]==a["five_slots"],"FS text drift")
    print("OK main F 0/5 and FS 5/5 for each build, no inherited membership")
    path="M5/evidence/receipts/GI-formal.json"
    blocked("zero mask","unknown period mask",lambda:period_lock.policy("GI",0,r5.root/path))


def anti_promotion():
    a=Archive("R5")
    r=a.read("M5/evidence/receipts/GI-formal.json")
    slots=r["cand_sha256"]
    def view(obj,source=None):
        return proof.classify(obj,slots,True,"G",source)
    def same(obj):
        actual=view(obj)
        check(actual["evidence_class"]=="同版资料" and not actual["external_seal_verified"]
              and not actual["package_approved"],"readback promoted")
    same(r)
    same(dict(r,at="1900-01-01T00:00:00Z",package_at="2100",seal_shas=list(slots.values())))
    producer=dict(r,tool="apply219 R5",patch="test",patch_sha256="a"*64,written=True,
                  out_sha256=slots,frozen_from=dict(kind="apply",tool="apply219 R5",sha256="a"*64))
    del producer["cand_dir"]
    raw=json.dumps(producer).encode()
    blocked("self apply with time","cannot stand in",lambda:view(dict(producer,at="2000"),raw))
    # No external receipt roots exist for these builds. Even a syntactically good pair is insufficient.
    for label,source in (("same patch different report",raw+b" "),("self-read",raw),
                         ("split",json.dumps(dict(producer,mode="split")).encode()),
                         ("not written",json.dumps(dict(producer,written=False)).encode())):
        candidate=dict(r,at="1900",frozen_from=dict(producer["frozen_from"],sha256=sha(raw)))
        check(grade.receipt_grade(candidate)[0]==field_review.assess(json.dumps(candidate))=="受限准入",
              "fixture did not reach provenance gate")
        blocked(label,"no pre-package record",lambda:view(candidate,source))
    for bad in (dict(r,schema=5.0),dict(r,blind=None),dict(r,night_policy="a1"),dict(r,waive=["x"])):
        check(field_review.assess(json.dumps(bad))=="无效","failed field audit control")
    check(field_review.assess('{"schema":5,"schema":5}')=="无效","duplicate key")
    print("OK receipt time and self-supplied hashes confer no external status")


def main():
    here=HERE/"tmp"
    here.mkdir(exist_ok=True)
    tmp=Path(mkdtemp(dir=here,prefix="r7-"))
    table_cases()
    for w,lib in ((1,2),(2,2),(0,3)):
        result=stage_case(tmp/f"ok-{w}",w,lib)
        check(result["library"]==lib and result["grade"]=="STAGE_TELEMETRY_ONLY","stage upgraded")
        print("OK sealed stage, period=1 quality=1 weather",w,"library",lib)
    for vis in (1,2,3):
        ok=stage_case(tmp/f"fog-{vis}",0,2,visibility=vis)
        check(ok["library"]==2,"wrong visible fog stage")
        print("OK 690 stage rows, weather=0 visibility",vis,"library",ok["library"])
    blocked("nonclear stage lib 3","route drift",lambda:stage_case(tmp/"wrong",1,3))
    blocked("missing stage weather","stage mode or weather",lambda:stage_case(tmp/"missing",None,3))
    blocked("row weather mismatch","row 217 settings drift",lambda:stage_case(tmp/"row",1,2,True))
    archive_cases(tmp)
    anti_promotion()
    print("OK R7 controls")


if __name__=="__main__":
    main()
