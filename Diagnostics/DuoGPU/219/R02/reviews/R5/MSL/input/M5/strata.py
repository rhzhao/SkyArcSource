"""State keys contain only observed uploads. Equal keys cannot prove page identity."""
from collections import defaultdict
import numpy as np
from pixels import pair
from verify import check


def dispatch(timeline):
    count=total=0
    out=[]
    for serial,row in enumerate(timeline,1):
        check(row["serial"]==serial,"gap in stream history")
        count+=row["uploads"]
        total+=row["charged"]
        out.append([row["streaming"],row["uploads"],row["charged"],row["skips"],count,total])
    return out


def key(record,shot):
    frame=record["frames"][shot]
    x=record["dispatch"][frame["serial"]-1]
    return (x[0],x[4],x[5],int(frame["camera"]["planar"]))


def differences(records):
    check(len({len(r["dispatch"]) for r in records})==1,"mixed trajectory lengths")
    return {str(i):rows for i,rows in enumerate(zip(*(r["dispatch"] for r in records)),1)
            if any(row!=rows[0] for row in rows[1:])}


def compare(a,b,load):
    """Items are (label, K, file identity). Never pair to another key."""
    groups=defaultdict(list)
    candidates=defaultdict(list)
    for keyset,items in ((groups,a),(candidates,b)):
        for label,k,source in items:
            keyset[k].append((label,source))
    check(len({r[0] for r in a+b})==len(a)+len(b),"duplicate run")
    result=dict(layers=[],comparisons=[],reject=[],missing=[])
    for k in sorted(set(groups)|set(candidates)):
        refs=groups[k]
        anchor=None
        deltas=[]
        if refs:
            anchor=load(refs[0][1])
            for name,source in refs[1:]:
                image=load(source)
                if not np.array_equal(anchor,image):
                    deltas.append(pair(anchor,image,refs[0][0],name))
        status="STRATUM_UNMATCHED" if not refs else ("STRATUM_AMBIGUOUS" if deltas else
                "SINGLE_REFERENCE" if len(refs)==1 else "REPEAT_EXACT")
        result["layers"].append(dict(key=k,refs=[r[0] for r in refs],status=status,conflicts=deltas))
        if deltas:
            result["missing"].append(dict(key=k,reason=status))
        for name,source in candidates[k]:
            row=dict(run=name,key=k,reference_status=status)
            if not refs or deltas or len(a)<5:
                row.update(status="INCOMPLETE",reason=status if len(a)>=5 else "NEED_FIVE_A")
                result["missing"].append(row)
            else:
                delta=pair(anchor,load(source),refs[0][0],name)
                row.update(status="ROLLBACK_A" if delta["pixels"] else "COLOR_STRATIFIED_ONLY",delta=delta)
                if delta["pixels"]:
                    result["reject"].append(name)
            result["comparisons"].append(row)
    result["status"]="ROLLBACK_A" if result["reject"] else (
        "INCOMPLETE" if result["missing"] or len(a)<5 else ("COLOR_STRATIFIED_ONLY" if b else "COLOR_FLOOR_ONLY"))
    return result
