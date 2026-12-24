"""R9 M1/M5 text comparison. Uses the route CSV, never the leave-out predictions."""
from pathlib import Path
from collections import Counter
import sys

import attempts,batch,build_index as bi,grade_pin,night_sources,selection
from forensics import tab
from frozen_inputs import D,Archive,parse,sha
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


def observed(b,r,peer):
    """Check a rule on its own. Even a match is insufficient for climate comparability."""
    root=D/f"frames/b{b}/images"/r["label"]
    meta=parse(bi.read(root/"run.json",r["run_sha256"]))
    check(meta["run"]==r["run"] and meta["build"]==b and meta["arm"]==peer["arm"]
          and all(meta.get(k)==peer.get(k) for k in ("mode","plane","period","quality","weather")),
          "identity conflict")
    field=peer["fields"]["选库规则"]
    row=dict(run=r["run"],mode=r["mode"],arm=r["arm"],plane=peer["plane"],period=r["period"],
             quality=r["quality"],weather=meta["weather"],M1=field,grade=peer["grade"],M5="缺证",
             complete_sha256=r.get("complete_sha256"),run_sha256=r["run_sha256"],comparable=False)
    if not r.get("complete_sha256"):
        row["reason"]="missing export seal"
        return row
    seal=parse(bi.read(root/"complete.json",r["complete_sha256"]))
    pins=seal["hashes"]
    check(seal["run"]==r["run"] and pins["run.json"]==r["run_sha256"],"seal conflict")
    if r["mode"] not in ("nora-photos","photos"):
        row["reason"]="not a verified flight mode"
        return row
    flight,route=[tab(bi.read(root/n,pins[n])) for n in ("data/flight.csv","data/route218.csv")]
    check(len(flight)==len(route)>0 and all(a["serial"]==str(i) and a["arm"]==meta["arm"]
          for i,a in enumerate(route,1)),"route serial or arm")
    check(all(all(f[k]==str(meta[k]) for k in ("weather","period","quality")) for f in flight),
          "flight conflict")
    vis={selection.visibility(f,a,csv=True) for f,a in zip(flight,route)}
    libs={a["library"] for a in route}
    check(len(vis)==len(libs)==1 and libs<={"0","1","2","3","4"},"drift within run")
    v=vis.pop()
    seen=int(libs.pop())
    check(selection.visibility(meta) in (None,v),"metadata visibility conflict")
    args=(meta["period"],meta["quality"],meta["weather"],None,v)
    expected,_=selection.expected(*args)
    rule,why=selection.table.judge(seen,*args)
    facts=selection.table.facts(seen,*args)
    check(facts["预期"]==sorted(expected) and facts["有观测"],"inconsistent table")
    row.update(library=seen,visibility=v,rows=len(route),route_sha256=pins["data/route218.csv"],
               flight_sha256=pins["data/flight.csv"],facts=facts,reason=why,
               M5={"一致":"已证","缺证":"缺证"}.get(rule,"违例"))
    return row


def report():
    data=snapshot()
    prior=batch.report()
    previous_data=batch.snapshot()
    archive=Archive("R5")
    runs={b:unique((r["run"],r) for r in archive.read(f"M5/evidence/strata/{b}.json")["inventory"])
          for b in (220,221)}
    receipts={r["receipt"][:-5] for r in prior["attempts"]["checked"]["records"]}
    inventory=attempts.ledger(data,receipts,runs,verify=True)
    good=[r for r in inventory["entries"] if r["eligible"]]
    check(len(good)==1,"ambiguous successful R9 selection")
    folder=good[0]["directory"]
    records,expected=batch.records(data,folder.split("/")[1],"R8")
    check(receipts==expected,"receipt roles changed")
    for record in records:
        name=record["receipt"]
        raw=data[folder+name]
        record["night_policy"]=parse(raw)["night_policy"]
        if record["night_policy"]=="a1":
            record["night_scope"]=night_sources.fallback(record,records,raw,data[folder+"read-"+name])
    rows=[]
    totals=[]
    for group in prior["by_build"]:
        b=group["build"]
        key=f"intake-{b}/intake.json"
        doc=parse(data[folder+key])
        check(doc["tool"]=="intake R9" and doc["rule_checked_builds"]=={str(b):True},"no rule check")
        peers=unique((r["run"],r) for r in doc["runs"])
        old=unique((r["run"],r) for r in parse(previous_data[batch.NEW+key])["runs"])
        check(set(old)==set(peers)==set(runs[b]),"lost run")
        local=[]
        for prev in group["rows"]:
            k=prev["run"]
            r=peers[k]
            check(list(batch.files(old[k]))==list(batch.files(r)),"changed frame set")
            row=observed(b,runs[b][k],r)
            row.update(build=b,R8_disputed=prev["disputed_selection"],locked_status=prev["M5"],
                       files=len(r["frames"]),equal=row["M5"]==row["M1"]["state"])
            if prev["disputed_selection"]:
                check(row["M5"]==row["M1"]["state"]=="缺证","retrospective upgrade")
            local.append(row)
        rows.extend(local)
        totals.append(dict(build=b,run_count=len(local),match=sum(x["equal"] for x in local),
                      rules=Counter(x["M5"] for x in local),files=sum(x["files"] for x in local),
                      unresolved=sum(x["R8_disputed"] for x in local),locked=group["status"],
                      peer_sha256=sha(data[folder+key])))
    return dict(snapshot=PIN,attempts=inventory,checks=records,rows=rows,by_build=totals,
                comparable=0,external_seals_verified=0,admit=False)


if __name__=="__main__":
    obj=report()
    save(Path(sys.argv[1]),obj)
    print(obj["by_build"],obj["attempts"]["child_outcomes"])
    check(all(x["equal"] for x in obj["rows"]),"M1/M5 selection disagreement")
