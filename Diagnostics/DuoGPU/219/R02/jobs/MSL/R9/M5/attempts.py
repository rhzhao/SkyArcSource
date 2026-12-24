"""Count replay attempts and child outcomes from the enrolled file list, never a success pointer."""
from collections import Counter
from pathlib import PurePosixPath
import re

from frozen_inputs import D,parse,sha
from grade_pin import FINAL,LIBS
from verify import check,unique


def directories(names):
    found=set()
    logs=[]
    for name in names:
        path=PurePosixPath(name)
        check(not path.is_absolute() and ".." not in path.parts and str(path)==name,"unsafe manifest path")
        parts=path.parts
        if len(parts)<3 or parts[0]!="evidence":
            continue
        if parts[1]=="failed-run":
            if len(parts)>3:
                found.add("/".join(parts[:3])+"/")
            elif name.endswith(".out"):
                logs.append(name[:-4])
        elif parts[1].startswith("regrade-"):
            found.add("/".join(parts[:2])+"/")
    for stem in logs:
        if not any(d==stem+"/" or d.startswith(stem+"-") for d in found):
            found.add(stem+"/")
    return sorted(found)


def tasks(receipts,builds,verify=False):
    out={}
    for b in builds:
        out[f"planes{b}"]=f"planes{b}.log"
        out[f"intake-{b}"]=f"intake-{b}/intake.json"
        if verify:
            out[f"verify-{b}"]=f"verify-{b}.log"
    for key in sorted(receipts):
        out["回读-"+key]="read-"+key+".json"
        out["收据-"+key]=key+".json"
    return out


def intake(raw,build,expected):
    doc=parse(raw)
    check(type(doc) is dict and doc.get("tool") in ("intake R8","intake R9")
          and doc.get("grade_py")==FINAL,"intake source")
    rows=doc["runs"]
    check(type(rows) is list and rows and all(type(r) is dict and type(r["build"]) is int and
          r["build"]==build and type(r["fields"]) is dict and type(r["frames"]) is list and
          type(r["grade"]) is str and r["grade"] for r in rows),"bad intake document")
    keys=unique((r["run"],r) for r in rows)
    check(keys.keys()==set(expected),"intake run inventory")
    for key,r in keys.items():
        item=expected[key]
        states={v["state"] for v in r["fields"].values()}
        check(states and states<={"已证","缺证","违例"} and "选库规则" in r["fields"],"missing intake fields")
        status="有违例" if "违例" in states else "字段不全" if "缺证" in states else "所列字段已证"
        grades={"有违例":{"拒收"},"字段不全":{"缺证"},"所列字段已证":{
            "A 基线记录","诊断取证","诊断取证·M5 配对失败","静态与记录齐备·受限","静态与记录齐备（未验画质/命中/同代）"}}
        check(r["status"]==status and r["grade"] in grades[status],"intake grade conflict")
        check(r["dir"]==str(D/f"frames/b{build}/images"/item["label"]) and
              all(r[k]==item[k] for k in ("arm","mode","quality","period")),"intake identity")
    return any(r["grade"]=="拒收" for r in rows)


def inspect(folder,raw,receipts,expected,verify=False):
    plan=tasks(receipts,expected,verify)
    log=raw.get(folder+"status.txt",b"")
    seen={}
    faults=[]
    abnormal=set()
    missing=[]
    for index,line in enumerate(log.splitlines(),1):
        text=line.decode("utf8","replace")
        m=re.fullmatch(r"正常 (\S+) rc=(\d+)",text)
        if not m:
            m=re.fullmatch(r"异常 (\S+) rc=(\d+)(?: 预期 .*)?",text)
            if m and m[1] in plan:
                abnormal.add(m[1])
                faults.append(dict(line=index,raw=text,reason="child fault"))
                seen[m[1]]=None if m[1] in seen else int(m[2])
                continue
        if not m or m[1] not in plan:
            faults.append(dict(line=index,raw=text))
            continue
        key=m[1]
        if key in seen:
            faults.append(dict(line=index,raw=text,reason="duplicate"))
            seen[key]=None
        else:
            seen[key]=int(m[2])
    rows=[]
    for key,name in plan.items():
        rc=seen.get(key)
        payload=raw.get(folder+name)
        absent=[]
        if key not in seen:
            absent.append("status:"+key)
        if not payload:
            absent.append(name)
        missing.extend(absent)
        error=None
        rejected=False
        if key in seen and (key in abnormal or rc is None or rc not in ((0,10) if key.startswith("intake-") else (0,))):
            error="child exit or duplicate"
        if payload:
            try:
                if key.startswith("intake-"):
                    b=int(key.split("-")[1])
                    rejected=intake(payload,b,expected[b])
                    if key in seen:
                        check(rc==(10 if rejected else 0),"exit does not match rejection")
                elif key.startswith("verify-"):
                    b=int(key.split("-")[1])
                    check(payload.decode().strip()==f"完整：{len(expected[b])} 个运行","bad verify output")
                elif name.endswith(".json"):
                    record=parse(payload)
                    check(record["tool"]=="msl219 R5" and type(record["cand_sha256"]) is dict
                          and set(record["cand_sha256"])==set(LIBS),"wrong check output")
            except (ValueError,KeyError,TypeError,IndexError,UnicodeError) as exc:
                error=str(exc)
        outcome="FAULT" if error else "MISSING" if absent else "REJECTED" if rejected else "OK"
        rows.append(dict(step=key,rc=rc,outcome=outcome,missing=absent,error=error,
                         sha256=sha(payload) if payload else None))
    counts=Counter(x["outcome"] for x in rows)
    # A failed directory remains quarantined even if its surviving files look good.
    failed=folder.startswith("evidence/failed-run/")
    state=("FAULT" if faults or counts["FAULT"] else "MISSING" if missing else
           "REJECTED" if counts["REJECTED"] else "QUARANTINED" if failed else "COMPLETE")
    return dict(directory=folder,status=state,status_sha256=sha(log) if log else None,
                reported_lines=len(log.splitlines()),planned=len(plan),actual_success=counts["OK"],
                counted_children=dict(counts),unusable_lines=faults,missing=missing,steps=rows,
                eligible=state=="COMPLETE")


def ledger(raw,receipts,expected,enrolled=(),verify=False):
    names=set(enrolled)|set(raw)
    runs=[inspect(folder,raw,receipts,expected,verify) for folder in directories(names)]
    check(runs,"no attempts")
    counts=Counter(r["status"] for r in runs)
    children=Counter(step["outcome"] for r in runs for step in r["steps"])
    return dict(attempts=len(runs),complete=counts["COMPLETE"],rejected=counts["REJECTED"],
                faults=counts["FAULT"],missing=counts["MISSING"],quarantined=counts["QUARANTINED"],
                planned=sum(r["planned"] for r in runs),reported_lines=sum(r["reported_lines"] for r in runs),
                actual_success=children["OK"],child_outcomes=children,entries=runs)
