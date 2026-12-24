"""Offline ledger of already produced records. No raw captures, timing tables, or scorer runs."""
from collections import Counter
from pathlib import Path
import argparse

import build_index
import attempts as replay
from frozen_inputs import D,Archive,parse,sha
import field_review
import grade_pin
import handoff
import proof
import selection
import run_contract as contract
from verify import check,save,unique

HERE=Path(__file__).resolve().parent
PINS="886ddb364732679a47b563b424fcafb9f1c8e7ff691647cd27ac1128009c871e"
DIR=HERE/"evidence/peer/r8"
BATCH="regrade-094346"
OLD="evidence/"+handoff.BATCH+"/"
NEW="evidence/"+BATCH+"/"
ARCHIVE=D/"reviews/R8/MSL/input/M1"


def snapshot():
    pins=build_index.read(HERE/"evidence/peer/r8.sha256",PINS)
    items=unique((k,h) for h,k in (s.split("  ",1) for s in pins.decode().splitlines()))
    peer=HERE/"evidence/peer"
    source=build_index.read(peer/"m1-r8-source.sha256",
        "f35dbf2d5b9dc362ba4f1464f67c976da4fb09c79271fcf24d66aefaddbd41bb")
    evidence=build_index.read(peer/"m1-r8-evidence.sha256",
        "20c05ec2988305f9205db7d4aa0624e46085400a8c03b54bf35ac64120e7f992")
    enrolled=unique((n,h) for blob in (source,evidence) for h,n in
                    (s.split("  ",1) for s in blob.decode().splitlines()))
    check(len(items)==48 and items.items()<=enrolled.items(),"input not in peer final")
    local={"libtable2.py":HERE/"libtable2.py","grade.py":HERE/"grade.py",
           "evidence/libtable2.json":HERE/"evidence/peer/libtable2.json"}
    data={k:build_index.read(local.get(k,DIR/k),h) for k,h in items.items()}
    check(data["grade.py"]==grade_pin.verified(grade_pin.LOCAL) and
          sha(data["libtable2.py"])==selection.R8_PIN and
          data["evidence/libtable2.json"]==(HERE/"evidence/peer/libtable2.json").read_bytes(),
          "shared table or grader drift")
    # Enumerate the full M1 manifest, including unsuccessful attempts outside the selected subset.
    for key,h in enrolled.items():
        if key.startswith(("evidence/regrade-","evidence/failed-run/")) and key not in data:
            data[key]=build_index.read(ARCHIVE/key,h)
    return data


def task_steps(log,receipts):
    expected={"planes220","planes221","intake-220","intake-221"}
    expected.update(action+"-"+k for k in receipts for action in ("回读","收据"))
    rows=unique((name,(state,rc)) for state,name,rc in
                (s.split() for s in log.decode().splitlines()))
    check(set(rows)==expected,"wrong step inventory")
    for name,(state,rc) in rows.items():
        check(state=="正常" and rc=="rc=0","unexpected task status "+name)
    return len(rows)


def records(data,folder,tool_build,packages=None):
    prefix="evidence/"+folder+"/"
    # The 20 pairs are pinned to one successful check batch. Their paths are data only.
    results=[]
    expected=set()
    for b in (220,221):
        package=build_index.package(b) if packages is None else packages[b]
        for role,tag in [*(("adm",arm) for arm in ("F","FS","F2","G","GS")),
                         ("diag","GP"),*(("plane",p) for p in build_index.PLANES)]:
            key=role+str(b)+"-"+tag
            expected.add(key)
            raw=data[prefix+key+".json"]
            first=data[prefix+"read-"+key+".json"]
            row=parse(raw)
            plane=role=="plane"
            slots=package["planes" if plane else "arms"][tag]
            path=(Path("tmp")/folder/("planes"+str(b))/tag if plane else
                  D/"packages"/package["package"]/"proof/src/graphics/src/apple/bench219"/tag)
            check(row["cand_dir"]==str(path) and row["package"] is (role=="adm") and
                  row["tool_build"]==tool_build and field_review.assess(first)=="无效","check context "+key)
            view=proof.classify(row,slots,role=="adm",tag,first)
            check(not view["external_seal_verified"] and field_review.assess(raw)==view["static_grade"],
                  "static disagreement "+key)
            results.append(dict(receipt=key+".json",build=b,package=package["package"],manifest=package["manifest"],
                                purpose=role,arm="GP" if plane else tag,plane=tag if plane else None,
                                directory=str(path),five_slots=slots,check_sha256=sha(raw),
                                source_sha256=sha(first),grade=view["static_grade"]))
    return results,expected


def checks(data):
    results,expected=records(data,BATCH,"R8")
    check({p.name for p in (DIR/NEW).glob("*.json")}==
          {prefix+k+".json" for k in expected for prefix in ("read-","")},"unexpected batch inventory")
    n=task_steps(data[NEW+"status.txt"],expected)
    runs={}
    for b in (220,221):
        source=build_index.read(HERE/f"evidence/R5/strata/{b}.json",
              Archive("R5").files[f"M5/evidence/strata/{b}.json"])
        runs[b]=unique((r["run"],r) for r in parse(source)["inventory"])
    enrolled=[line.split("  ",1)[1] for line in
              (HERE/"evidence/peer/m1-r8-evidence.sha256").read_text().splitlines()]
    runs=contract.enroll(runs,contract.roster(),contract.packages(),BATCH,results,data)
    inventory=replay.ledger(data,expected,runs,enrolled)
    selected=next(r for r in inventory["entries"] if r["directory"]==NEW)
    check(selected["eligible"] and selected["actual_success"]==n,"invalid selected batch")
    inventory["checked"]=dict(name=BATCH,steps=selected["actual_success"],status="RECORDS_ONLY",
                              sha256=sha(data[NEW+"status.txt"]),
                              totals=Counter(x["grade"] for x in results),records=results)
    return inventory


def files(row):
    return unique((x["file"],x) for x in row["frames"])


def reconcile(b,prior,old,new):
    a=unique((r["run"],r) for r in prior["inventory"])
    x=unique((r["run"],r) for r in old["runs"])
    y=unique((r["run"],r) for r in new["runs"])
    check(set(a)==set(x)==set(y) and len(a)=={220:38,221:148}[b],"lost historical run")
    rows=[]
    failures={}
    for group in prior["groups"].values():
        for shot,item in group["shots"].items():
            for c in item["comparisons"]:
                if c["status"]=="ROLLBACK_A":
                    failures.setdefault(c["run"],[]).append(dict(shot=shot,**c["delta"]))
    for name,rec in a.items():
        left,right=x[name],y[name]
        check(left["build"]==right["build"]==b and all(rec[k]==left[k]==right[k]
              for k in ("arm","period","quality","mode")) and
              all(left[k]==right[k] for k in ("dir","weather","plane")) and
              right["dir"]==str(D/f"frames/b{b}/images"/rec["label"]),"changed identity "+name)
        before,after=files(left),files(right)
        check(list(before)==list(after),"missing or reordered frame "+name)
        # Retain both old outcomes even if one evaluator didn't see the failure.
        failed=any("失败" in s or s in ("拒收","INVALID","ROLLBACK_A")
                   for s in (left["grade"],right["grade"],rec["grade"]))
        rollback=failures.pop(rec["label"],[])
        rule=right["fields"].get("选库规则",{})
        missing=["visibility_in_intake","runtime_binding","external_consumption"]
        if rec["mode"]=="photos":
            missing.extend(["app_weather","app_visibility","app_crc_or_attestation"])
        if rec["grade"]=="INCOMPLETE":
            missing.extend(rec["missing"])
        dusk=right["quality"]==right["period"]==1 and right["weather"]==0
        if dusk:
            missing.append("clear_dusk_rule")
        check("visibility" not in left and "visibility" not in right,
              "new visibility evidence needs separate review")
        rows.append(dict(run=name,label=rec["label"],period=rec["period"],quality=rec["quality"],
                         mode=rec["mode"],arm=rec["arm"],plane=right["plane"],frame_files=len(before),
                         R5=rec["grade"],R7=left["grade"],R8_peer=right["grade"],
                         R8_peer_rule=rule,disputed_selection=dusk and rule.get("state")=="已证",
                         missing=missing,retained_failure=failed or bool(rollback),color_failures=rollback,
                         M5="ROLLBACK_A" if rollback else "RETAIN_FAILURE" if failed else "INCOMPLETE"))
    check(not failures,"unaccounted archived color failure")
    colors=[c for row in rows for c in row["color_failures"]]
    check(len(colors)==(7 if b==221 else 0),"changed color failure count")
    return dict(build=b,planned=len(a),retained=len(rows),color_rollbacks=len(colors),
                affected_pixels=sum(c["pixels"] for c in colors),peak=max((c["peak"] for c in colors),default=0),
                status=Counter(r["M5"] for r in rows),
                frame_files=sum(r["frame_files"] for r in rows),peer_selection_conflicts=sum(
                    r["disputed_selection"] for r in rows),fixed=sum(r["mode"]=="photos" for r in rows),
                R7_grades=Counter(r["R7"] for r in rows),R8_peer_grades=Counter(r["R8_peer"] for r in rows),
                archived_pair_failures=new["archives"],eligible_for_comparison=0,rows=rows)


def link(rows,checks,source):
    indexed=unique(((x["build"],x["arm"],x["plane"]),x) for x in checks)
    counts=Counter()
    originals=unique((r["run"],r) for r in source["runs"])
    for row in rows["rows"]:
        peer=originals[row["run"]]
        field=peer["fields"]["M1 静审"]
        label=field["text"]
        if field["state"]!="已证":
            origin="NO_CHECK"
        elif row["arm"] in ("A","VS","VO","V"):
            check(label=="A 原文，无需检查","wrong baseline claim")
            origin="BASELINE_TEXT"
        else:
            record=indexed[(rows["build"],row["arm"],row["plane"])]
            check(label.startswith(str([record["receipt"]])+"：") and
                  ("最低为"+record["grade"]) in label,"wrong static receipt")
            row["check_sha256"]=record["check_sha256"]
            origin="CHECK_TEXT_ONLY"
        row["static_reference"]=origin
        counts[origin]+=1
    rows["static_references"]=counts


def report():
    data=snapshot()
    attempts=checks(data)
    pins=handoff.manifest()
    result=[]
    for b in (220,221):
        key=f"intake-{b}/intake.json"
        old=build_index.read(handoff.M1/OLD/key,pins[OLD+key])
        new=data[NEW+key]
        name=f"evidence/R5/strata/{b}.json"
        r7=build_index.read(handoff.M1.parent.parent/"input.sha256",
                            "61e0b56a012762a3f0c53407fa66684b1e9dd36dfe4cf96504124edf31710ae0")
        pins7=unique((n,h) for h,n in (s.split("  ",1) for s in r7.decode().splitlines()))
        raw=build_index.read(HERE/name,pins7["M5/"+name])
        row=reconcile(b,parse(raw),parse(old),parse(new))
        link(row,attempts["checked"]["records"],parse(new))
        row.update(R5_sha256=sha(raw),R7_sha256=sha(old),R8_sha256=sha(new))
        check(row["frame_files"]=={220:670,221:2287}[b] and
              row["status"]["RETAIN_FAILURE"]=={220:0,221:8}[b],"failure or frame count drift")
        result.append(row)
    return dict(inputs=PINS,attempts=attempts,by_build=result,raw_capture_replayed=False,
                independently_verified_visibility=False,package_approved=False,release_approved=False,
                external_seals_verified=0)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    obj=report()
    save(args.out,obj)
    for row in obj["by_build"]:
        print(row["build"],row["retained"],row["frame_files"],row["status"],row["peer_selection_conflicts"])
