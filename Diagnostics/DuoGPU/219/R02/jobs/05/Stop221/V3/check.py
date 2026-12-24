"""Offline checks for the intake decision only. No renderer or image diff."""
from collections import Counter
from pathlib import Path
import csv
import io
import json
import sys

import intake as it


def check():
    here=Path(__file__).resolve().parent
    a,v="a"*64,"b"*64
    for zero in (True,False,None):
        for args,state in (
            ((a,None,None),"MISSING_A_V_PAIR"), ((a,v,470),"CHANGED"),
            ((a,a,0),"EXACT_THIS_PAIR_ONLY"), ((a,v,0),"UNRESOLVED_BYTES")):
            it.require(it.picture_result(*args,vo_zero=zero)==state, (zero,state))
        for invalid in ((a,a,1),(a,v,-1),(a,v,False),("A","V",0)):
            try:
                it.picture_result(*invalid,vo_zero=zero)
            except ValueError:
                continue
            raise AssertionError(invalid)
    print("VO zero/nonzero/unavailable cannot turn absent, changed or unresolved outputs into matches.")
    try:
        it.receive(here/"missing-archive")
    except (OSError,ValueError):
        pass
    else:
        raise AssertionError("missing evidence accepted")
    decision,targets=it.receive()
    it.require(decision==it.document(here/"decision.json") and
               (decision["decision"],decision["image_equivalence"],decision["timing_allowed"],
                decision["default"],decision["changed_pixels"],decision["over8"])==
               ("STOP_V_221",False,False,"A",2677,100),"stop boundary")
    out=io.StringIO()
    w=csv.DictWriter(out,fieldnames=list(targets[0]),lineterminator="\n")
    w.writeheader()
    w.writerows(targets)
    it.require(out.getvalue()==(here/"targets.csv").read_text(),"target inventory")
    fixed,nora=targets[:28],targets[28:]
    it.require([t["target"] for t in fixed]==[f"{i:02}.png" for i in range(1,29)] and
               all(t["same_view_vo"]=="absent" for t in fixed) and
               [t["target"] for t in fixed if not int(t["v_candidates"])]==
               ["09.png","11.png","23.png","25.png"],"fixed coverage")
    it.require([(t["period"],t["serial"]) for t in nora]==
               [(p,i) for p in (0,1) for i in (211,325,490,565,610)] and
               all("actual_v" not in t for t in nora),"Nora coverage")
    counts=Counter(t["image_evidence"] for t in targets)
    it.require(counts=={"CHANGED":7,"EXACT_THIS_PAIR_ONLY":21,"MISSING_A_V_PAIR":10},counts)
    print("Pinned receipts and archived outputs agree.",json.dumps(dict(counts),sort_keys=True))
    print("28 fixed targets without matching VO. Both Nora tracks without V. STOP_V_221, A only.")


if __name__=="__main__":
    sys.dont_write_bytecode=True
    check()
