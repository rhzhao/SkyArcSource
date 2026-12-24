"""Count replay attempts and child outcomes from the enrolled file list, never a success pointer."""
from collections import Counter
from pathlib import PurePosixPath
import re

from frozen_inputs import D,parse,sha
from grade_pin import FINAL,LIBS
from verify import check,unique
from run_contract import verify_row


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
    check(type(doc) is dict and doc.get("tool") in ("intake R8","intake R9","intake R10")
          and doc.get("grade_py")==FINAL,"intake source")
    rows=doc["runs"]
    check(type(rows) is list and rows and all(type(r) is dict and type(r["build"]) is int and
          r["build"]==build and type(r["fields"]) is dict and type(r["frames"]) is list and
          type(r["grade"]) is str and r["grade"] for r in rows),"bad intake document")
    keys=unique((r["run"],r) for r in rows)
    check(keys.keys()==set(expected),"intake run inventory")
    for key,r in keys.items():
        item=expected[key]
        verify_row(r,item)
        check(type(r["quality"]) is type(r["period"]) is type(r["weather"]) is int
              and r["weather"]==item["weather"],"intake weather or scalar type")
        check(r["dir"]==str(D/f"frames/b{build}/images"/item["label"]) and
              all(r[k]==item[k] for k in ("arm","mode","quality","period")),"intake identity")
    return any(r["grade"]=="拒收" for r in rows)


def inspect(folder,raw,receipts,expected,verify=False,revision=None):
    check(expected and all(expected.values()),"empty run inventory")
    check(revision not in (9,10) or verify,"missing verify plan")
    plan=tasks(receipts,expected,verify)
    log=raw.get(folder+"status.txt",b"")
    seen={}
    faults=[]
    abnormal=set()
    missing=[]
    modern=revision==10 or any(folder+k in raw for k in ("expected.txt","ran.txt")) or any(
        b"intake R10" in raw.get(folder+f"intake-{b}/intake.json",b"") for b in expected)
    if modern:
        for key in ("expected.txt","ran.txt"):
            if folder+key not in raw:
                missing.append(key)
            elif sorted(raw[folder+key].decode("utf8","replace").splitlines())!=sorted(plan):
                faults.append(dict(reason="wrong task inventory",file=key))
    for index,line in enumerate(log.splitlines(),1):
        text=line.decode("utf8","replace")
        m=re.fullmatch(r"(?:正常|拒收) (\S+) rc=(\d+)",text)
        if m and (text.startswith("拒收 ")!=(m[2]=="10")):
            abnormal.add(m[1])
            faults.append(dict(line=index,raw=text,reason="exit label mismatch"))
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
    # Bind each cited pass to the actual bytes of this attempt, including the first read.
    pinned={}
    for items in expected.values():
        for row in items.values():
            ticket=row.get("ticket")
            if ticket and not folder.startswith("evidence/failed-run/"):
                for name,digest in ((ticket["receipt"],ticket["check_sha256"]),
                                    ("read-"+ticket["receipt"],ticket["source_sha256"])):
                    check(name in plan.values() and pinned.setdefault(name,digest)==digest,
                          "cited receipt missing from plan or ambiguous")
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
                    if revision or modern:
                        check(parse(payload)["tool"]==f"intake R{revision or 10}","wrong intake revision")
                    if key in seen:
                        check(rc==(10 if rejected else 0),"exit does not match rejection")
                elif key.startswith("verify-"):
                    b=int(key.split("-")[1])
                    message=f"完整：{len(expected[b])} 个运行"
                    if modern:
                        doc=parse(raw[folder+f"intake-{b}/intake.json"])
                        count=sum(r["grade"]=="拒收" for r in doc["runs"])
                        message=f"一致：{len(expected[b])} 个运行，其中拒收 {count}"
                    check(payload.decode().strip()==message,"bad verify output")
                elif name.endswith(".json"):
                    check(name not in pinned or sha(payload)==pinned[name],"cited check bytes differ")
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
                eligible=state=="COMPLETE",exit_code=0 if state=="COMPLETE" else 10 if state=="REJECTED" else 2,
                adoption_authorized=False)


def ledger(raw,receipts,expected,enrolled=(),verify=False,revision=None):
    names=set(enrolled)|set(raw)
    runs=[inspect(folder,raw,receipts,expected,verify,revision) for folder in directories(names)]
    check(runs,"no attempts")
    counts=Counter(r["status"] for r in runs)
    children=Counter(step["outcome"] for r in runs for step in r["steps"])
    exits={r["exit_code"] for r in runs}
    return dict(exit_code=2 if 2 in exits else 10 if 10 in exits else 0,adoption_authorized=False,
                attempts=len(runs),complete=counts["COMPLETE"],rejected=counts["REJECTED"],
                faults=counts["FAULT"],missing=counts["MISSING"],quarantined=counts["QUARANTINED"],
                planned=sum(r["planned"] for r in runs),reported_lines=sum(r["reported_lines"] for r in runs),
                actual_success=children["OK"],child_outcomes=children,entries=runs)
