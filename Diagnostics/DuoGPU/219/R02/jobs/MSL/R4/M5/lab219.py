#!/usr/bin/env python3
"""A lab01 Nora five-repeat floor and one cross report per candidate, no pooling."""
import argparse
from pathlib import Path
from prepare import entry
from verify import NORA, check, save, verify
from hostcheck import check as hostcheck


def run(a,b,out,proof):
    out.mkdir()
    save(out/"sources.json",hostcheck(proof))
    def sample(path):
        return entry(path,"nora",NORA,"color")
    baseline=list(map(sample,a))
    plan=dict(action="floor",series="nora",plane="color",shots=NORA,A=baseline,B=[])
    targets=[("A",plan)]
    for path in b:
        item=sample(path)
        arm=item["record"]["arm"]
        check(arm not in ("A","GP"),"need a production candidate")
        targets.append((arm,dict(plan,action="cross",B=[item])))
    check(len(set(k for k,_ in targets))==len(targets),"duplicate arm")
    summary={}
    status=0
    for key,plan in targets:
        folder=out/key
        folder.mkdir()
        save(folder/"plan.json",plan)
        result,code=verify(plan,folder,folder,summary=True)
        save(folder/"report.json",result)
        summary[key]=dict(status=result["status"],reject=result["reject"],shots={
            s:dict(aa=x["floor"]["pixels"],peak=x["floor"]["peak"],bbox=x["floor"]["bbox_xyxy"],
                   cross=[dict(changed=c["changed_any"],novel=c["novel"],outside=c["outside"]["pixels"],
                               first=c["first_novel"]) for c in x["cross"]]) for s,x in result["shots"].items()})
        print(key,result["status"],result["reject"],flush=True)
        status=1 if 1 in (status,code) else max(status,code)
    save(out/"summary.json",summary)
    return status


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--a",nargs=5,type=Path,required=True)
    ap.add_argument("--b",nargs="*",type=Path,default=[])
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--proof",type=Path,required=True)
    raise SystemExit(run(**vars(ap.parse_args())))
