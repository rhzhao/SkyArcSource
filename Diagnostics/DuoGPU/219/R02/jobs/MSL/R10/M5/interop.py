"""R10 static comparison. Uses enrolled text only and never consumes predictions or opens captures."""
from pathlib import Path
from collections import Counter
import sys

import attempts,batch,build_index as bi,grade_pin,selection
import run_contract as contract
import re
from frozen_inputs import parse,sha
from verify import check,save,unique

HERE=Path(__file__).resolve().parent
PEER=HERE/"evidence/peer"
PIN="21e046288cd01e4fd95593ff7566bb8a6a5144c538b769c97103258bfd94e58a"


def snapshot():
    manifest=bi.read(PEER/"r9.sha256",PIN)
    pins=unique((k,h) for h,k in (s.split("  ",1) for s in manifest.decode().splitlines()))
    originals=[bi.read(PEER/f"m1-r9-{name}.sha256",h) for name,h in (
        ("source","25f155105180ef09bd61333ff6b6a7c1ef934f72cb23df9306cfe7c250902dd8"),
        ("evidence","f13ec7fc4b16c7fc1c21f7870933ad11f1ce3c2d766f651010e2b6a2c50245e0"))]
    all_files=unique((k,h) for raw in originals for h,k in
                     (s.split("  ",1) for s in raw.decode().splitlines()))
    check(pins.items()<=all_files.items() and all(k in pins for k in all_files
          if k.startswith(("evidence/regrade-","evidence/failed-run/"))),"incomplete peer snapshot")
    check(pins["grade.py"]==grade_pin.FINAL and pins["libtable3.py"]==selection.PIN,"wrong R9 peer")
    rows=parse(bi.read(PEER/"libtable3.json",pins["evidence/libtable3.json"]))
    check(rows==selection.table.rows() and len(rows)==576,"table drift")
    paths={p.relative_to(PEER/"r9").as_posix():p for p in (PEER/"r9").rglob("*") if p.is_file()}
    check(set(paths)=={k for k in pins if k.startswith("evidence/") and k!="evidence/libtable3.json"},
          "peer inventory changed")
    return {k:bi.read(p,pins[k]) for k,p in paths.items()}


R10_PIN="b98d1d24dba52704a88a1726d7e0ede1fedb0950f8dd679a5814f4af932a9f2c"


def snapshot10():
    pins=bi.read(PEER/"r10.sha256",R10_PIN)
    members=unique((k,h) for h,k in (s.split("  ",1) for s in pins.decode().splitlines()))
    check(members["grade.py"]==grade_pin.FINAL and members["libtable3.py"]==selection.PIN,
          "changed grade or table")
    files={p.relative_to(PEER/"r10").as_posix():p for p in (PEER/"r10").rglob("*") if p.is_file()}
    check(set(files)=={k for k in members if k.startswith("evidence/")},"R10 peer drift")
    return {k:bi.read(p,members[k]) for k,p in files.items()}


def review(version,data,folder,source,prior,packages,previous):
    prefix="evidence/"+folder+"/"
    records,names=batch.records(data,folder,"R8",packages)
    for record in records:
        check_doc=parse(data[prefix+record["receipt"]])
        record.update(mode=check_doc["mode"],night_policy=check_doc["night_policy"],
                      tool_build=check_doc["tool_build"])
    enrolled=contract.enroll(source,prior,packages,folder,records,data)
    for b in enrolled:
        for key,item in enrolled[b].items():
            prev=previous[b][key]
            item["frame_names"]=list(batch.files(prev))
            item["expected_limits"]=prev["limits"]
    ledger=attempts.ledger(data,names,enrolled,verify=version!=8,revision=version)
    active=next(x for x in ledger["entries"] if x["directory"]==prefix)
    check(active["eligible"] and active["actual_success"]==active["planned"],"incomplete R"+str(version)+" intake")
    results={}
    for b in enrolled:
        raw=data[prefix+f"intake-{b}/intake.json"]
        doc=parse(raw)
        check(doc["tool"]==f"intake R{version}" and doc["rule_checked_builds"]=={str(b):True},"wrong intake")
        for row in doc["runs"]:
            key=row["run"]
            item=enrolled[b][key]
            verdict=contract.verify_row(row,item)
            ticket=item["ticket"] if verdict["claimed_check"] else None
            obs=prior[b][key]
            # Legacy field only has a 12-character prefix. Never claim a whole hash was observed there.
            field=row["fields"]["单一库"]
            found=None
            if field["state"]=="已证":
                match=re.fullmatch(r"(\d+) 行全部为 library=([0-4]) ([a-f0-9]{12})… resources=(\S+)",field["text"])
                check(match and int(match[1])>0,"malformed legacy library declaration")
                lid=int(match[2])
                found=dict(library=lid,prefix=match[3],rows=int(match[1]))
                if "library" in obs:
                    check(lid==obs["library"] and obs["rows"]==found["rows"],"selected library drift")
                if ticket:
                    check(lid in range(1,5),"fallback not a candidate slot")
                    slot=ticket["five_slots"][grade_pin.LIBS[lid-1]]
                    check(slot.startswith(match[3]),"different cited slot")
                    if "library_sha256" in item:
                        check(item["library_sha256"]==slot,"historical slot drift")
            note=any(x.startswith(contract.PAIR_PREFIX) for x in row["limits"])
            issue="PAIR_NOTE_WITHOUT_MATCHING_RUN" if note and not item["pair_failed"] else None
            results[(b,key)]=dict(verdict,selection=row["fields"]["选库规则"]["state"],
                receipt=ticket["receipt"] if ticket else None,
                mode=ticket["mode"] if ticket else None,night_policy=ticket["night_policy"] if ticket else None,
                source_scope="sealed text index only",
                check_sha256=ticket["check_sha256"] if ticket else None,
                first_read_sha256=ticket["source_sha256"] if ticket else None,
                intake_sha256=sha(raw),printed_slot=found,issue=issue,
                evidence_class="TEXT_ASSOCIATION" if ticket else "BASELINE" if verdict["role"]=="baseline" else "MISSING")
    return ledger,records,results


def report():
    v9=snapshot()
    v10=snapshot10()
    v8=batch.snapshot()
    pk=contract.packages()
    locked=contract.roster()
    source={b:unique((r["run"],r) for r in contract.frozen(
        f"M5/evidence/R5/strata/{b}.json")["inventory"]) for b in pk}
    def runs(data,folder):
        return {b:unique((r["run"],r) for r in parse(data[f"evidence/{folder}/intake-{b}/intake.json"])["runs"])
                for b in pk}
    r8=runs(v8,batch.BATCH)
    r9=runs(v9,"regrade-100011")
    r10=runs(v10,"regrade-101842")
    audits={}
    refs={}
    for ver,data,folder,other in ((8,v8,batch.BATCH,r9),(9,v9,"regrade-100011",r8),
                                  (10,v10,"regrade-101842",r9)):
        ledger,records,refs[ver]=review(ver,data,folder,source,locked,pk,other)
        audits[str(ver)]=dict(attempts=ledger,checks=records)
    rows=[]
    for b,group in locked.items():
        for key,old in group.items():
            a,x,y=[refs[v][b,key] for v in (8,9,10)]
            check(x["selection"]==y["selection"]==old["M5"],"unresolved rule mismatch")
            check(x["grade"]==y["grade"]==old["grade"],"unresolved grade mismatch")
            if old["R8_disputed"]:
                check(a["selection"]=="已证" and y["selection"]=="缺证","lost disputed selection")
            fields=[k for k in sorted(contract.FIELDS) if r9[b][key]["fields"][k]!=r10[b][key]["fields"][k]]
            rows.append(dict(build=b,run=key,label=source[b][key]["label"],arm=old["arm"],plane=old["plane"],
                 locked_status=old["locked_status"],R8_disputed=old["R8_disputed"],R8=a,R9=x,R10=y,
                 changed_fields=fields,files=old["files"],header_verified=False,runtime_verified=False))
    check(sum(r["R8_disputed"] for r in rows)==56 and len(rows)==186,"lost records")
    totals=[]
    for b in pk:
        local=[r for r in rows if r["build"]==b]
        totals.append(dict(build=b,runs=len(local),files=sum(r["files"] for r in local),
                      association=Counter(r["R10"]["evidence_class"] for r in local),
                      grades=Counter(r["R10"]["grade"] for r in local),
                      disputed=sum(r["R8_disputed"] for r in local),
                      fields=Counter(f for r in local for f in r["changed_fields"]),
                      anomalies=[r["label"] for r in local if r["R10"]["issue"]]))
    return dict(inputs={"9":PIN,"10":R10_PIN},audit=audits,rows=rows,by_build=totals,
                comparable=0,external_seals_verified=0,admit=False,raw_capture_replayed=False)



def differences(obj,path):
    import csv
    with path.open("x",encoding="utf-8",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(["build","run","source","R8_selection","R9_selection","R10_selection","R8_grade",
                    "R9_grade","R10_grade","R10_class","R10_check_sha256","R10_first_sha256",
                    "R10_pair_failure","R10_issue","R9_to_R10_field_text_changes","locked"])
        for row in obj["rows"]:
            current=row["R10"]
            w.writerow([row["build"],row["run"],row["label"],
                        *[row[f"R{i}"][field] for field in ("selection","grade") for i in (8,9,10)],
                        current["category"],current["check_sha256"],current["first_read_sha256"],
                        current["pair_failed"],current["issue"],"|".join(row["changed_fields"]),
                        row["locked_status"]])



if __name__=="__main__":
    check(len(sys.argv) in (2,3),"usage: interop.py output.json [differences.csv]")
    obj=report()
    save(Path(sys.argv[1]),obj)
    if len(sys.argv)==3:
        differences(obj,Path(sys.argv[2]))
    print(obj["by_build"])
    for version,group in obj["audit"].items():
        print(version,group["attempts"]["child_outcomes"])
