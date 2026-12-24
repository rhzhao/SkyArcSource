"""Small fabricated in-memory receipts. Does not run M1, touch frames, or use a device."""
from copy import deepcopy
import json
from pathlib import Path
from contextlib import contextmanager

import attempts
from frozen_inputs import D,sha
import grade_pin as grade
import night_sources as night
from r4_controls import toy_receipt
import run_contract as contract
import selection
from verify import check


@contextmanager
def blocked(label,word,missing=False):
    try:
        yield
    except ValueError as exc:
        check(isinstance(exc,selection.Missing)==missing and word in str(exc),
              f"{label} wrong failure: {exc}")
        print("MISSING" if missing else "BLOCK",label,str(exc))
    else:
        raise AssertionError("accepted "+label)


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True).encode()


def fixture(arm="F",plane=None,b=220,policy="chain",a1=False,mode=None,diagnostic=False):
    folder="regrade-test"
    slots={k:sha(k.encode()) for k in grade.LIBS}
    if a1:
        slots["night"]=grade.A1_NIGHT
    pkg=dict(build=b,package=f"dev{b}",manifest=sha(str(b).encode()),arms={arm:slots},planes={plane:slots})
    meta=dict(build=b,arm=arm,plane=plane,period=3,quality=1,resources="a"*16,lock=pkg["manifest"])
    tag=plane or arm
    purpose="plane" if plane else "adm"
    filename=purpose+str(b)+"-"+tag+".json"
    path=(Path("tmp")/folder/f"planes{b}"/plane if plane else
          D/"packages"/pkg["package"]/"proof/src/graphics/src/apple/bench219"/arm)
    doc=dict(toy_receipt(slots),at="second",tool_build="R8",cand_dir=str(path),
             night_policy=policy,mode=mode or contract.mode(arm),package=not plane and not diagnostic)
    first=encode(dict(doc,at="first",frozen_from=None,frozen=None,package=False))
    doc["frozen_from"]=dict(kind="readback",tool="msl219 R5",sha256=sha(first))
    raw=encode(doc)
    rec=dict(build=b,arm=arm,plane=plane,receipt=filename,package=pkg["package"],manifest=pkg["manifest"],
             five_slots=slots,purpose=purpose,directory=str(path),grade="诊断" if plane else "受限准入",
             check_sha256=sha(raw),source_sha256=sha(first))
    pref="evidence/"+folder+"/"
    return meta,pkg,folder,[rec],{pref+filename:raw,pref+"read-"+filename:first}


def night_fixture(full=False,**options):
    args=fixture(**options)
    meta,pkg,_,_,_=args
    arm=meta["arm"]
    slots=pkg["arms"][arm]
    name="nocturnal" if full else "hardware"
    meta["library_sha256"]=slots[name]
    route=dict(arm=arm,requested=arm,actual=arm,library_origin=arm,resources=meta["resources"],
               library=4 if full else 1,library_sha256=slots[name])
    lab=dict(requested=arm,actual=arm,resources=meta["resources"],partial="",libs={})
    tokens=["Duo219",f"requested={arm}",f"actual={arm}","res="+meta["resources"]]
    for i,k in enumerate(grade.LIBS,1):
        enabled=i<4 or (i==4)==full
        lab["libs"][k]=dict(id=i,loaded=enabled,origin=arm if enabled else "-",sha256=slots[k] if enabled else "")
        tokens.append(k+"="+(arm+":"+slots[k] if enabled else "-:-"))
    return [*args,route," ".join(tokens),lab,deepcopy(lab),4 if full else 5,slots["nocturnal" if full else "night"]]


def nights():
    for options in (dict(full=True),dict(),dict(policy="a1",a1=True)):
        case=night_fixture(**options)
        reply=night.review(*case)
        check(reply["level"]=="DECLARATION_ONLY" and not reply["binding_verified"] and not reply["admit"]
              and reply["missing"]==["draw","actual_PSO"],"promoted night")
        print("OK night",case[5]["library"],case[-2],options,reply["level"])
    with blocked("undeclared A1","undeclared A1"):
        night.review(*night_fixture(a1=True))
    for full in (False,True):
        case=night_fixture(full)
        case[6]=case[6].replace(case[-1],"d"*64)
        with blocked("loaded wrong digest "+str(full),"wrong launch slot"):
            night.review(*case)
        case=night_fixture(full)
        case[-1]="f"*64
        with blocked("town digest "+str(full),"night source conflict"):
            night.review(*case)
    case=night_fixture()
    case[5]["library"]=5
    with blocked("main 5","wrong night main"):
        night.review(*case)
    case=night_fixture()
    case[3].clear()
    with blocked("missing check","missing night check",True):
        night.review(*case)
    case=night_fixture()
    case[6]=case[6].split(" night=")[0]
    check(night.review(*case)["level"]=="MISSING","launch missing silently accepted")
    case=night_fixture()
    case[-2]=None
    check(night.review(*case)["level"]=="MISSING","inferred town from hash")
    with blocked("same directory diagnostic","wrong receipt mode"):
        night.review(*night_fixture(diagnostic=True))
    case=night_fixture()
    case[3][0]["grade"]="无效"
    with blocked("failed ticket","invalid static role"):
        night.review(*case)
    case=night_fixture()
    name=next(k for k in case[4] if k.endswith("/adm220-F.json"))
    bad=json.loads(case[4][name])
    bad["findings"][0]["level"]="FAIL"
    case[4][name]=encode(bad)
    case[3][0]["check_sha256"]=sha(case[4][name])
    with blocked("same directory raw failed finding","M1 grade"):
        night.review(*case)
    case=night_fixture()
    case[5]["library_origin"]="GP"
    with blocked("wrong arm at runtime","route identity"):
        night.review(*case)
    print("OK missing launch and town are unknown, never false or inferred")


def roles():
    for arm in ("F","FS","G","GS","F2","GP"):
        args=fixture(arm,"A-E" if arm=="GP" else None)
        x=contract.binding(*args)
        check(x["mode"]==("split" if arm in ("FS","GS") else "on"),"arm mode")
    args=fixture()
    args[0]["plane"]="FS"
    with blocked("F borrows FS plane","non-GP"):
        contract.binding(*args)
    with blocked("unregistered GP","unregistered GP"):
        contract.binding(*fixture("GP","G-X"))
    for arm,mode in (("F","split"),("FS","on"),("GS","on")):
        with blocked(arm+" mode","wrong receipt mode"):
            contract.binding(*fixture(arm,mode=mode))
    meta,pkg,folder,rec,data=fixture()
    other=fixture(b=221)
    check(other[3][0]["five_slots"]==rec[0]["five_slots"],"wrong same-text fixture")
    rec[0]["package"]=other[3][0]["package"]
    with blocked("cross package same bytes","package mismatch"):
        contract.binding(meta,pkg,folder,rec,data)
    args=fixture()
    first=next(k for k in args[-1] if "/read-" in k)
    args[-1][first]+=b" "
    with blocked("wrong first read","readback digest"):
        contract.binding(*args)
    args[3][0]["source_sha256"]=sha(args[-1][first])
    with blocked("wrong first read with changed index","wrong readback source"):
        contract.binding(*args)
    args=fixture()
    args[3].append(deepcopy(args[3][0]))
    with blocked("duplicate check","duplicate check"):
        contract.binding(*args)
    h=pkg["arms"]["F"]["daylight"]
    meta.update(period=0,library_sha256=h)
    check(contract.header(meta,2,h,pkg["arms"]["F"])==[],"day header")
    with blocked("formal header disagreement","run header"):
        contract.header(dict(meta,library_sha256="b"*64),2,h,pkg["arms"]["F"])
    s=dict(pkg["arms"]["F"],hardware=grade.A1_HARDWARE,night=grade.A1_NIGHT)
    bare=dict(toy_receipt(s),frozen_from=dict(kind="apply",tool="apply219 R5",sha256="1"*64))
    for policy in ("chain","a1"):
        r=dict(bare,night_policy=policy)
        check(grade.load(grade.LOCAL).receipt_grade(r)[0]=="准入" and
              grade.receipt_grade(r)[0]=="受限准入" and grade.lowest([("准入",[])])[0]=="受限准入",
              "post-grade cap missing")
    print("OK six roles, header, chain and A1 caps")


def example(arm="F",failed=False):
    plane="A-E" if arm=="GP" else None
    ticket=contract.binding(*fixture(arm,plane)) if arm!="A" else None
    fields={k:dict(state="已证",text="fixture") for k in contract.FIELDS}
    desc="A 原文，无需检查" if ticket is None else (
        str([ticket["receipt"]])+"：1 份收据最低为"+ticket["grade"]+"（"+"；".join(ticket["reasons"])+"）。只是静态结论")
    fields["M1 静审"]["text"]=desc
    if arm=="GP":
        verdict="诊断取证·M5 配对失败" if failed else "诊断取证"
        limits=[contract.PAIR_PREFIX+"test"] if failed else []
    elif arm=="A":
        verdict="A 基线记录"
        limits=[]
    else:
        verdict="静态与记录齐备·受限"
        limits=ticket["reasons"][:]
    identity=dict(mode="photos",period=0,quality=1,weather=0,arm=arm,plane=plane)
    expected=dict(identity,label="aa",ticket=ticket,pair_failed=failed,frame_names=["07.png"])
    row=dict(identity,dir=str(D/"frames/b220/images/aa"),run="x",fields=fields,limits=limits,
             grade=verdict,status="所列字段已证",build=220,frames=[{"file":"07.png"}])
    row["class"]="诊断观测" if plane else "同版资料"
    return row,expected


def grades():
    for arm,failed in (("F",False),("A",False),("GP",True),("GP",False)):
        row,item=example(arm,failed)
        verdict=contract.verify_row(row,item)
        check(verdict["pair_failed"]==failed,"failure dropped")
        for name,value in (("grade","A 基线记录" if arm=="F" else "静态与记录齐备·受限"),
                           ("class","错误"),("status","字段不全")):
            with blocked("swapped "+arm+" "+name,"status, grade or class"):
                contract.verify_row(dict(row,**{name:value}),item)
    row,item=example()
    for k in sorted(contract.FIELDS):
        bad=deepcopy(row)
        del bad["fields"][k]
        with blocked("drop "+k,"exact 13"):
            contract.verify_row(bad,item)
    bad=deepcopy(row)
    bad["fields"]["选库规则"]["state"]="OK"
    with blocked("unknown field","field state"):
        contract.verify_row(bad,item)
    with blocked("drop limits","dropped restriction"):
        contract.verify_row(dict(row,limits=[]),item)
    with blocked("lost frame","empty frame proof"):
        contract.verify_row(dict(row,frames=[]),item)
    with blocked("drop binding","ticket role"):
        contract.verify_row(row,dict(item,ticket=None))
    bad=deepcopy(row)
    bad["fields"]["M1 静审"]["text"]=bad["fields"]["M1 静审"]["text"].replace("adm220","adm221")
    with blocked("other receipt","wrong cited"):
        contract.verify_row(bad,item)
    row,item=example("GP",True)
    with blocked("remove GP failure","pair failure"):
        contract.verify_row(dict(row,limits=[],grade="诊断取证"),item)
    print("OK all fields, role grades, failure retention and categories")


def children():
    prefix="evidence/regrade-test/"
    def case(rc=0,reject=False,alter=None):
        row,item=example("A")
        if reject:
            row.update(status="有违例",grade="拒收",**{"class":"不可达"})
            row["fields"]["库来源"]["state"]="违例"
        doc=dict(tool="intake R10",grade_py=grade.FINAL,runs=[row])
        tasks="planes220\nintake-220\nverify-220\n"
        code="正常" if rc==0 else "拒收" if rc==10 else "异常"
        status=f"正常 planes220 rc=0\n{code} intake-220 rc={rc}\n正常 verify-220 rc=0\n"
        raw={"status.txt":status.encode(),"expected.txt":tasks.encode(),"ran.txt":tasks.encode(),
             "intake-220/intake.json":encode(doc),"planes220.log":b"synthetic receipt",
             "verify-220.log":f"一致：1 个运行，其中拒收 {int(reject)}".encode()}
        if alter:
            alter(raw)
        result=attempts.ledger({prefix+k:v for k,v in raw.items()},[],{220:{"x":item}},verify=True)
        check(result["planned"]==3 and not result["adoption_authorized"],"denominator or pointer")
        return result
    for name,res,exit_code,n in (
            ("complete",case(),0,3),("rejection",case(10,True),10,2),
            ("false zero",case(0,True),2,2),("false ten",case(10),2,2),("crash",case(2),2,2),
            ("missing verify",case(alter=lambda r:r.pop("verify-220.log")),2,2),
            ("missing status",case(alter=lambda r:r.update({"status.txt":b""})),2,0),
            ("missing one",case(alter=lambda r:r.update({"status.txt":r["status.txt"].split(b"\n",1)[1]})),2,2),
            ("unrecognized",case(alter=lambda r:r.update({"status.txt":r["status.txt"]+b'extra\n'})),2,3),
            ("lost plan",case(alter=lambda r:r.pop("expected.txt")),2,3),
            ("short plan",case(alter=lambda r:r.update({"expected.txt":b"planes220\n"})),2,3),
            ("truncated",case(alter=lambda r:r.update({"intake-220/intake.json":b"{"})),2,1)):
        check(res["exit_code"]==exit_code and res["actual_success"]==n and
              res["entries"][0]["eligible"]==(exit_code==0),"step outcome "+name)
        print("OK",name,exit_code,n,res["child_outcomes"])
    with blocked("empty plan","empty run inventory"):
        attempts.ledger({prefix+"status.txt":b""},[],{220:{}},verify=True)
    with blocked("empty intake","bad intake"):
        attempts.intake(encode(dict(tool="intake R10",grade_py=grade.FINAL,runs=[])),220,{})


def visibility():
    see=selection.visibility_sources
    check(see({},None,[{}],[{}]) is None,"missing climate inferred")
    for i,m in enumerate(selection.METRES):
        check(see(dict(visibility=i),dict(visibility_m=m),[dict(visibility=str(i))],
                  [dict(visibility_m=str(m))])==i,"wrong conversion")
    for src,dst in [([dict(visibility="0",visibility_m="8000")],[{}]),
                    ([dict(visibility="0")],[dict(visibility="2")]),
                    ([dict(visibility="0"),dict(visibility="2")],[{},{}])]:
        with blocked("visibility disagreement","visibility conflict"):
            see({},None,src,dst)
    with blocked("missing row","partial visibility",True):
        see({},None,[dict(visibility="0"),{}],[{},{}])
    with blocked("bool alias","invalid visibility"):
        see(dict(visibility=True),None,[{}],[{}])
    with blocked("header vs route","visibility conflict"):
        see(dict(visibility=2),None,[{}],[dict(visibility="0")])
    print("OK aliases, no column kept missing")



def full_plan():
    """Two synthetic builds, one F intake each, all 20 receipt pairs and 46 statuses."""
    prefix="evidence/regrade-test/"
    raw={}
    enrolled={}
    names=set()
    for b in (220,221):
        for arm,plane in ([(x,None) for x in sorted(contract.FORMAL)]+[("GP",p) for p in sorted(contract.PLANES)]):
            case=fixture(arm,plane,b)
            raw.update(case[-1])
            names.add(case[3][0]["receipt"][:-5])
            if arm=="F":
                ticket=contract.binding(*case)
        extra=fixture("GP",b=b,diagnostic=True)
        raw.update({k.replace(f"adm{b}-GP",f"diag{b}-GP"):v for k,v in extra[-1].items()})
        names.add(f"diag{b}-GP")
        row,item=example()
        row.update(build=b,dir=str(D/f"frames/b{b}/images/aa"),run=f"test{b}")
        row["fields"]["M1 静审"]["text"]=row["fields"]["M1 静审"]["text"].replace("adm220",f"adm{b}")
        enrolled[b]={row["run"]:dict(item,ticket=ticket)}
        raw[prefix+f"planes{b}.log"]=b"synthetic build"
        raw[prefix+f"verify-{b}.log"]="一致：1 个运行，其中拒收 0".encode()
        raw[prefix+f"intake-{b}/intake.json"]=encode(dict(tool="intake R10",grade_py=grade.FINAL,runs=[row]))
    plan=attempts.tasks(names,enrolled,True)
    check(len(plan)==46,"synthetic inventory")
    raw[prefix+"expected.txt"]=raw[prefix+"ran.txt"]="".join(x+"\n" for x in sorted(plan)).encode()
    raw[prefix+"status.txt"]="".join("正常 "+x+" rc=0\n" for x in plan).encode()
    def run(label,updates,code,count):
        data=dict(raw)
        for key,v in updates.items():
            if v is None:
                del data[prefix+key]
            else:
                data[prefix+key]=v
        obj=attempts.ledger(data,names,enrolled,verify=True,revision=10)
        check(obj["planned"]==46 and obj["exit_code"]==code and obj["actual_success"]==count
              and not obj["adoption_authorized"],label+" "+str(obj["child_outcomes"]))
        print("OK R10 46-step ledger",label,code,count,obj["child_outcomes"])
    run("complete",{},0,46)
    run("lost verify",{"verify-221.log":None},2,45)
    run("omitted status",{"status.txt":raw[prefix+"status.txt"].split(b"\n",1)[1]},2,45)
    run("extra same status",{"status.txt":raw[prefix+"status.txt"]+"正常 planes220 rc=0\n".encode()},2,45)
    run("changed pass",{"read-adm221-F.json":raw[prefix+"read-adm220-F.json"]},2,45)
    key="intake-221/intake.json"
    doc=json.loads(raw[prefix+key])
    row=doc["runs"][0]
    row.update(status="有违例",grade="拒收",**{"class":"不可达"})
    row["fields"]["库来源"]["state"]="违例"
    report=encode(doc)
    line=raw[prefix+"status.txt"].replace("正常 intake-221 rc=0".encode(),"拒收 intake-221 rc=10".encode())
    count="一致：1 个运行，其中拒收 1".encode()
    run("true rejection",{key:report,"status.txt":line,"verify-221.log":count},10,45)
    run("false zero",{key:report,"verify-221.log":count},2,45)
    run("false ten",{"status.txt":line},2,45)
    run("truncated",{key:report[:-1]},2,44)
    run("missing plans",{"expected.txt":None,"ran.txt":None},2,46)
    doc=json.loads(raw[prefix+key])
    del doc["runs"][0]["fields"]["诊断平面"]
    run("dropped field",{key:encode(doc)},2,45)


if __name__=="__main__":
    nights()
    roles()
    grades()
    children()
    full_plan()
    visibility()
    print("OK R10 synthetic controls")
