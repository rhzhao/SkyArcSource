"""Small CPU-only controls. No images or external executables."""
from copy import deepcopy
import json
import struct
from unittest.mock import patch
import zlib

from run_contract import FIELDS
import attempts,forensics as fx,grade_pin,night_sources as night,selection
from frozen_inputs import D,sha
from r4_controls import toy_receipt,block
from verify import check


def encode(doc):
    return json.dumps(doc).encode()


def selection_cases():
    tbl=selection.table
    for lib in (2,3):
        check(tbl.judge(lib,1,1,0,True,None)[0]=="缺证" and
              tbl.facts(lib,1,1,0,True,None)["相符"] is None,"missing visibility inferred")
    for lib in (0,1):
        check(tbl.judge(lib,1,1,0,True,None)[0]=="真实回退","lost fallback")
    for i,m in enumerate(selection.METRES):
        check(selection.visibility({"visibility":str(i)},{"visibility_m":str(m)},csv=True)==i,
              "wrong units")
    block("alias conflict",lambda:selection.visibility({"visibility":1,"visibility_m":0}))
    block("main 5",lambda:selection.observe("5",3,1,0,False,0,"route"))
    print("OK missing visibility for 2 and 3, fallback for 0 and 1, no admission")


def replay_cases():
    stem="evidence/regrade-ok/"
    item=dict(label="aa",arm="A",mode="photos",quality=1,period=1,plane=None,weather=0)
    row=dict(item,run="x",fields={},frames=[dict(file="21.png")],build=220,grade="缺证",dir=str(D/"frames/b220/images/aa"))
    def ledger(rc=0,grade="缺证",body=None,extra=None,abnormal=False):
        fields={k:dict(state="已证",text="fixture") for k in FIELDS}
        fields["M1 静审"]["text"]="A 原文，无需检查"
        fields["选库规则"]["state"]="违例" if grade=="拒收" else "缺证"
        example=dict(row,grade=grade,status="有违例" if grade=="拒收" else "字段不全",
                     fields=fields,limits=[],**{"class":"不可达"})
        doc=dict(tool="intake R9",grade_py=grade_pin.FINAL,runs=[example])
        label="异常" if abnormal else "拒收" if rc==10 else "正常"
        raw={stem+"status.txt":f"正常 planes220 rc=0\n{label} intake-220 rc={rc}\n正常 verify-220 rc=0\n".encode(),
             stem+"planes220.log":b"observed",stem+"verify-220.log":"完整：1 个运行\n".encode(),
             stem+"intake-220/intake.json":encode(doc) if body is None else body}
        raw.update(extra or {})
        return attempts.ledger(raw,[],{220:{"x":item}},verify=True)
    for name,case,status,n in (
            ("control",ledger(),"COMPLETE",3),("rc10",ledger(10,"拒收"),"REJECTED",2),
            ("crash",ledger(1,"拒收"),"FAULT",2),("exception",ledger(2,abnormal=True),"FAULT",2),
            ("false 10",ledger(10),"FAULT",2),("false 0",ledger(0,"拒收"),"FAULT",2),
            ("truncated",ledger(body=b'{"runs":['),"FAULT",2),
            ("wrong inventory",ledger(body=encode(dict(tool="intake R9",grade_py=grade_pin.FINAL,
                                                        runs=[dict(row,run="other")]))),"FAULT",2),
            ("missing",ledger(body=b""),"MISSING",2),
            ("verify wrong count",ledger(extra={stem+"verify-220.log":b"ok"}),"FAULT",2)):
        entry=case["entries"][0]
        check(entry["status"]==status and entry["actual_success"]==n and
              entry["eligible"]==(status=="COMPLETE"),name)
        print("OK",name,status,n)
    more=ledger(extra={"evidence/failed-run/changed-name/file":b"x",
                       "evidence/regrade-else/status.txt":b"bad",
                       "evidence/failed-run/orphan.out":b"failed"})
    check(more["attempts"]==4 and more["missing"]==2 and more["faults"]==1 and
          more["complete"]==1 and more["actual_success"]==3,"lost attempts")
    print("OK changed name, orphan and extra attempt",more["attempts"],more["child_outcomes"])


def ticket_cases():
    slots={k:str(i)*64 for i,k in enumerate(grade_pin.LIBS,1)}
    slots["night"]=grade_pin.A1_NIGHT
    r=dict(toy_receipt(slots),night_policy="a1",tool_build="R8",at="b")
    first=encode(dict(r,frozen=None,frozen_from=None,package=False,at="a"))
    r["frozen_from"]=dict(kind="readback",tool="msl219 R5",sha256=sha(first))
    key=dict(build=220,package="p",manifest="c"*64,purpose="adm",arm="G",plane=None,
             directory="toy",five_slots=slots,grade="受限准入",check_sha256=sha(encode(r)),source_sha256=sha(first))
    def classify(record=key,doc=r):
        return night.fallback(key,[record],encode(doc),first)
    check(classify()=="DECLARATION_ONLY","night positive")
    for k,v in dict(arm="F",purpose="diag",plane="A-E",package="other",build=221,
                    manifest="e"*64,directory="other",five_slots=dict(slots,hardware="d"*64)).items():
        block("borrow "+k,lambda:classify(dict(key,**{k:v})))
    block("GP ticket",lambda:classify(dict(key,arm="GP",plane="G-E",purpose="plane")))
    block("only slot",lambda:classify(dict(key,five_slots={"night":slots["night"]})))
    for altered in (dict(r,tool="apply219 R5"),dict(r,written=True),dict(r,package=False),
                    dict(r,night_policy="chain"),dict(r,cand_dir="other")):
        block("wrong ticket",lambda:classify(dict(key,check_sha256=sha(encode(altered))),altered))
    return slots


def source_cases(slots):
    text="Duo219 requested=G actual=G res=aa nocturnal=G:"+slots["nocturnal"]
    start=lambda line:night.startup(line,slots,"G","aa")
    check(start(text)=={"nocturnal":True},"missing filled")
    block("duplicate nocturnal",lambda:start(text+" nocturnal=-:- night=G:"+slots["night"]))
    block("wrong hash",lambda:start(text+" night=G:"+slots["daylight"]))
    block("wrong origin",lambda:start(text.replace("nocturnal=G","nocturnal=GP")))
    lab=dict(resources="aa",requested="G",actual="G",partial="",libs={
        "nocturnal":dict(id=4,origin="G",sha256=slots["nocturnal"],loaded=True),
        "night":dict(id=5,origin="-",sha256="",loaded=False)})
    def loads_for(doc):
        return night.lab_loads(doc,slots,"G","aa")
    check(loads_for(lab)=={"nocturnal":True,"night":False} and loads_for(None)=={},
          "lab source missing")
    block("lab cross epoch",lambda:loads_for(dict(lab,resources="bb")))
    for k,v in (("sha256",slots["night"]),("origin","GP"),("loaded",1)):
        wrong=deepcopy(lab)
        wrong["libs"]["nocturnal"][k]=v
        block("lab "+k,lambda:loads_for(wrong))
    def solve(main=None,town=None,h=None,loads=None,failed=None):
        return night.constraints(main,town,h,loads or {},slots,qualified=True,failure=failed)
    core=solve(1,loads={"startup":start(text)})
    check(set(core["conflict"])=={"route.library","startup.nocturnal"},"wrong minimal core")
    for full,main,town,name in ((True,4,4,"full"),(False,1,5,"mixed")):
        loads={k:dict(nocturnal=full,night=not full) for k in ("startup","app","command")}
        digest=slots[grade_pin.LIBS[town-1]]
        good=solve(main,town,digest,loads)
        check(good["possible"]==[name] and good["missing"]==["draw","actual_PSO"] and not good["admit"],
              "draw inferred")
        drift=deepcopy(loads)
        drift["app"]["night"]=full
        check(solve(main,town,digest,drift)["conflict"],"dual-load missed")
        check(solve(main,None,None,{},failed="fault")["real_failure"]=="fault","lost failure")
    x=solve(1)
    check("command.town" in x["missing"] and x["observed"]=={"route.library":1},"town imputed")
    check(solve(1,5,slots["nocturnal"])["conflict"] and solve(5)["conflict"],"wrong town digest or route")
    check(solve()["possible"]==["full","mixed"],"missing treated as false")
    print("OK full and mixed declarations, no binding or draw inferred, minimal core",core["conflict"])


def blind_cases():
    bits=[0]*192
    bits[88:92]=fx.wire.SUN_BITS[1]
    bits[172]=bits[173]=0x3f800000
    bits[112:114]=struct.unpack("<2I",struct.pack("<2f",1536,1081))
    def blind(b):
        return fx.predict(b,1536,1081,"1")
    dusk=blind(bits)
    other=bits[:]
    other[91]=0
    check(dusk["period"]==1 and dusk["library"]==3 and blind(other)["period"]==3 and
          "town" not in blind(other),"matched only three words")
    for k,v in [(176,None),(176,5),(88,bits[88]+1),(168,1),(20,0x7f800000),(183,1),(177,1)]:
        other=bits[:]
        other[k]=v
        block("masked or invalid "+str(k),lambda:blind(other))
    block("unsupported FX",lambda:fx.predict(bits,1536,1081,"0"))
    for v in (1,2,3):
        other=bits[:]
        other[176]=struct.unpack("<I",struct.pack("<f",selection.METRES[v]))[0]
        check(blind(other)["library"]==2,"fog derived from observed slot")
    check(fx.observations({"period":{"run":3},"library":{"route":2}},dusk)==
          [["period","run","conditional"],["library","route","conditional"]] and blind(bits)==dusk,
          "label leakage")
    with patch.dict(fx.wire.SIZES,{1:(2,1)}):
        data=bytes(16)
        crc=zlib.crc32(data)
        blob=b"GP219v1 2 1 1 21 1 3.6 3 abc xyz 0 0 toy\n"+data+struct.pack("<I",crc)
        cmd=dict(cold=False,schema="GP219-R2",same_command=True,payload_crc32=crc)
        check(fx.header(blob,cmd)["shot"]==21,"header")
        block("CRC",lambda:fx.header(blob[:-5]+b"x"+blob[-4:],cmd))
        block("other command",lambda:fx.header(blob,dict(cmd,same_command=False)))
        block("cold",lambda:fx.header(blob,dict(cmd,cold=True)))
    print("OK four sun words, label independence, CRC, cold, unknown and nonfinite")


if __name__=="__main__":
    selection_cases()
    replay_cases()
    source_cases(ticket_cases())
    blind_cases()
    print("OK R9 CPU controls")
