"""Exercise both endpoints on real frozen receipts. No repair or downgrade of stale input."""
import argparse
from collections import Counter
from pathlib import Path
import importlib.util

import grade
import proof
from verify import check,digest,read_json,save
from gi_protocol import family


def read_both(peer,archive,new,peer_receipts):
    local=Path(__file__).with_name("grade.py")
    check(digest(peer)==digest(local),"M1 and M5 are not using identical grade.py")
    spec=importlib.util.spec_from_file_location("m1_peer_grade",peer)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    folders=[archive/"M1/evidence",archive/"M5/evidence/receipts",new]
    results=[]
    for folder in folders:
        old=folder!=new
        hits=0
        for file in sorted(folder.glob("*.json")):
            r=read_json(file)
            if "tool" not in r:
                continue
            hits+=1
            g1=module.receipt_grade(read_json(file))
            g5=grade.receipt_grade(read_json(file))
            check(g1==g5,"endpoints disagree "+file.name)
            if old:
                check(g5[0]=="无效","stale receipt accepted")
                try:
                    proof.classify(r,None)
                except ValueError as exc:
                    check("M1 grade:" in str(exc),"incorrect rejection reason")
                else:
                    raise ValueError("stale usable by M5")
            else:
                variant,plane=file.stem.split("-",1)
                raw,_,prod=family(variant=variant)
                formal=plane=="formal"
                slots=proof.named(prod[variant] if formal else raw[plane])
                scope=proof.receipt(file,slots,formal)
                check(g5[0]==scope["static_grade"]==("受限准入" if formal else "诊断"),
                      "unexpected readback scope")
            results.append(dict(path=str(file),sha256=digest(file),old=old,m1=g1,m5=g5))
        check(hits,"empty input "+str(folder))
    for prefix in ("adm","diag","plane"):
        paths=sorted(peer_receipts.glob(prefix+"*.json"))
        check(len(paths)=={"adm":10,"diag":2,"plane":8}[prefix],"incomplete R5 peer "+prefix)
        for file in paths:
            name,arm=file.stem[len(prefix):].split("-",1)
            raw=read_json(file)
            observed=module.receipt_grade(read_json(file))
            frozen=peer_receipts/(("read-plane" if prefix=="plane" else "read")+name+"-"+arm+".json")
            check(digest(frozen)==raw["frozen_from"]["sha256"],"changed peer freeze")
            if prefix=="plane":
                slots=proof.named(family(variant={"220":"GI","221":"GC3"}[name])[0][arm])
            else:
                slots=read_json(archive/"M1/evidence"/("pkg"+name+"-"+arm+".json"))["cand_sha256"]
            result=proof.receipt(file,slots,prefix=="adm",arm)
            local_grade=grade.receipt_grade(raw)
            check(observed==local_grade and observed[0]==result["static_grade"]==
                  ("受限准入" if prefix=="adm" else "诊断"),"peer scope drift")
            results.append(dict(path=str(file),sha256=digest(file),old=False,m1=observed,m5=local_grade,
                                archive_slot_match=True))
    check(digest(peer)==digest(local),"shared grade changed")
    return dict(checker_sha256=digest(local),records=results,
                totals=dict(Counter(("R4 " if x["old"] else "R5 ")+x["m1"][0] for x in results)),
                package_approved=False,release_approved=False)


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    for name in ("grade","archive","new","peer_receipts","out"):
        a.add_argument(name,type=Path)
    args=a.parse_args()
    result=read_both(args.grade,args.archive,args.new,args.peer_receipts)
    save(args.out,result)
    print(result["totals"])
