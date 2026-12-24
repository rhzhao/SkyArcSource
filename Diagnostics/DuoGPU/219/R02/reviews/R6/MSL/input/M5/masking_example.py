#!/usr/bin/env python3
"""Counterfactual only: keep an observed state but assign the other state's image in memory."""
import argparse
from pathlib import Path
from gp import SIZES
from pixels import cross,floor
from strata import compare,key
from verify import check,inventory,png,read_json,save


def example(plan):
    raw=read_json(plan)
    runs,_,_=inventory(raw,plan.parent)
    shot="Nora-05"
    images={r["label"]:png(r,shot,SIZES[2]) for r in runs[:5]}
    refs=[(r["label"],key(r["record"],shot),r["label"]) for r in runs[:5]]
    labels=list(images)
    low,high,base=floor(list(images.values()),labels)
    examples=[]
    for bit in (0,1):
        target=next(x for x in refs if x[1][0]==bit)
        other=next(x for x in refs if x[1][0]!=bit)
        old,_=cross(list(images.values()),labels,low,high,images[other[2]],"wrong_state")
        result=compare(refs,[("wrong_state",target[1],other[2])],images.__getitem__)
        row=result["comparisons"][0]
        check(old["outside"]["pixels"]==old["novel"]==0 and row["status"]=="ROLLBACK_A" and
              row["delta"]["pixels"]==base["pixels"]>0,"cross-state counterexample failed")
        examples.append(dict(original=target,substitution=other,old_outside=0,old_novel=0,
                             conditioned=row,actual_candidate=False))
    return dict(shot=shot,original_A_hashes={r["label"]:r["files"][shot+".png"] for r in runs[:5]},
                examples=examples)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("color",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    cases={path.stem:example(path) for path in sorted(a.color.glob("*.json"))}
    check(len(cases)==4,"expected two archived periods for each build")
    save(a.out,dict(counterfactual_only=True,release_approved=False,cases=cases))
    print({k:[e["conditioned"]["delta"]["pixels"] for e in v["examples"]] for k,v in cases.items()})
