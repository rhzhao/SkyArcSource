"""JM-R7-02 text experiment. Python standard library only. Never imports or executes a candidate."""
import argparse
from collections import Counter
import csv
from difflib import SequenceMatcher
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

D=Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
A1="03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
F1="1e8a3cf9519290909d8979f5a62c510ba5c2a1ff54f20d80b7914b117ba691ad"
R7="61e0b56a012762a3f0c53407fa66684b1e9dd36dfe4cf96504124edf31710ae0"
SLOTS=("hardware","daylight","clear_dusk","nocturnal","night")


def require(ok,why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return sha256(data).hexdigest()


def original(path,pin):
    require(path.is_file() and path.resolve()==path,"missing or linked input "+str(path))
    data=path.read_bytes()
    require(sha(data)==pin,"changed input "+str(path))
    return data


def manifest(path,pin):
    rows=original(path,pin).decode().splitlines()
    keys={n:h for h,n in (line.split("  ",1) for line in rows)}
    require(len(keys)==len(rows),"duplicate member")
    return keys


def unique(items):
    require(len(dict(items))==len(items),"duplicate key")
    return dict(items)


def edits(before,after):
    # Keep line endings, order and duplicates. Never strip whitespace, constants or calls.
    return [(i,j,tuple(after[k:l])) for op,i,j,k,l in
            SequenceMatcher(None,before,after,autojunk=True).get_opcodes() if op!="equal"]


def delta(lines,ops):
    return [(tuple(lines[i:j]),added) for i,j,added in ops]


def delta_hash(blocks):
    h=sha256()
    for block in blocks:
        for side in block:
            h.update(len(side).to_bytes(8,"big"))
            for line in side:
                h.update(len(line).to_bytes(8,"big"))
                h.update(line)
    return h.hexdigest()


def project(base,special,changes):
    # Only offsets from A1 hardware -> A1 slot are allowed. Ambiguous boundaries go to review.
    result=[]
    cursor=0
    for i,j,new in changes:
        if any(not (j<a or b<i) for a,b,_ in special):
            return None
        shift=sum(len(repl)-(b-a) for a,b,repl in special if b<i)
        result.extend(base[cursor:i+shift])
        result.extend(new)
        cursor=j+shift
    result.extend(base[cursor:])
    return b"".join(result)


def compare(hw,base,candidate,other):
    hw,base,after,slot=[x.splitlines(keepends=True) for x in (hw,base,candidate,other)]
    h=edits(hw,after)
    s=edits(base,slot)
    a,b=delta(hw,h),delta(base,s)
    spec=edits(hw,base)
    projected=project(base,spec,h)
    mismatch=next((i for i in range(max(len(a),len(b))) if a[i:i+1]!=b[i:i+1]),None)
    sample=None
    if mismatch is not None and mismatch<min(len(a),len(b)):
        for side,kind in enumerate(("removed","added")):
            left,right=a[mismatch][side],b[mismatch][side]
            if left==right:
                continue
            i=next(i for i in range(max(len(left),len(right))) if left[i:i+1]!=right[i:i+1])
            sample=dict(kind=kind,offset=i,
                        hardware=b"".join(left[i:i+1]).decode(),
                        slot=b"".join(right[i:i+1]).decode())
            break
    same=projected==other
    status=("SPECIALIZATION_OVERLAP" if projected is None else
            "TEXT_ONLY" if same and a==b and h else "REVIEW_DIFFERENCE")
    return dict(status=status,hardware_blocks=len(a),slot_blocks=len(b),hardware_delta=delta_hash(a),
                slot_delta=delta_hash(b),first_different_block=mismatch,first_change=sample,
                hardware_line=h[mismatch][0]+1 if mismatch is not None and mismatch<len(h) else None,
                slot_line=s[mismatch][0]+1 if mismatch is not None and mismatch<len(s) else None,
                A1_specializations=len(spec),A1_delta=delta_hash(delta(hw,spec)),
                projected_sha256=sha(projected) if projected is not None else None,
                exact_reconstruction=same,context_free_equal=a==b)


def trial():
    root=D/"reviews/R4/F1"
    pins=manifest(root/"input.sha256",F1)
    peer=D/"reviews/R7/MSL"
    peer_pins=manifest(peer/"input.sha256",R7)
    a1=manifest(D/"baseline/A1.sha256",A1)
    require(set(a1)=={k+".metal" for k in (*SLOTS,"apple","post")},"A1 shape")
    originals={Path(n).stem:original(D/"baseline/A1"/n,h) for n,h in a1.items()}
    @lru_cache(maxsize=80)
    def pair(name,hardware,slot):
        return compare(originals["hardware"],originals[name],hardware,slot)
    def read(key):
        return original(root/"input"/key,pins[key])
    rows=[]
    gates=csv.DictReader(read("F1/evidence/m1/gates.csv").decode().splitlines())
    for g in gates:
        kind,mode=g["family"],g["mode"]
        folder={"F":"F1","page":"F1/page"}.get(kind,"F1/jf1/"+kind)
        patch="F1/page_patch.py" if kind=="page" else folder+"/patch.py"
        raw={k:read(f"{folder}/{mode}/{k}.metal") for k in SLOTS}
        slots={k:sha(x) for k,x in raw.items()}
        rec=dict(family=kind,mode=mode,slots=slots,R4_failures=int(g["failures"]),R4_reason=g["reasons"],
                 patch=sha(read(patch)),peer=None,external_seal=False)
        if mode=="off":
            require(all(x==originals[k] for k,x in raw.items()),"changed off")
            rec["status"]="UNCHANGED_OFF"
        else:
            if kind!="page":
                name="main" if kind=="F" else kind
                key=f"M1/evidence/f1-entry-r7/{name}-{mode}.json"
                data=original(peer/"input"/key,peer_pins[key])
                other=json.loads(data,object_pairs_hook=unique)
                require(other["mode"]==mode and other["out_sha256"]==slots and
                        other["patch_sha256"]==rec["patch"] and other["tool"]=="entrycheck R7" and
                        other["night_a1"] is False and type(other["verdict"]) is bool,"wrong peer")
                rec["peer"]=dict(file=key,sha256=sha(data),verdict=other["verdict"])
            rec["relations"]={k:pair(k,raw["hardware"],raw[k]) for k in SLOTS[1:]}
            exact=all(x["status"]=="TEXT_ONLY" for x in rec["relations"].values())
            rec["status"]="TEXT_ONLY" if exact else "PER_SLOT_REVIEW"
            rec["disagreement"]=None if not rec["peer"] else rec["peer"]["verdict"]!=exact
            rec["combined"]="TEXT_ONLY" if (exact and rec["peer"] and rec["peer"]["verdict"]
                                              and not rec["R4_failures"]) else "PER_SLOT_REVIEW"
        rows.append(rec)
    require(len(rows)==len({(r["family"],r["mode"]) for r in rows})==24 and
            sum(r["R4_failures"] for r in rows)==13,"missing prior gate")
    return dict(A1=A1,F1=F1,R7=R7,rows=rows,planned=len(rows),totals=Counter(r["status"] for r in rows),
                per_slot=Counter(x["status"] for r in rows for x in r.get("relations",{}).values()),
                disagreements=[(r["family"],r["mode"]) for r in rows if r.get("disagreement")],
                combined=Counter(r["combined"] for r in rows if "combined" in r),
                release_approved=False,package_approved=False,external_seals_verified=0)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    result=trial()
    with parser.parse_args().out.open("x") as out:
        json.dump(result,out,ensure_ascii=False,indent=2)
        out.write("\n")
    print(result["totals"],result["per_slot"],result["combined"],result["disagreements"])
