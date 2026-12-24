"""Bind the two independently built GP packages to one reviewed source pair."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import os

from patch import frozen

def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def bound_receipt(reg):
    from verify import unique
    text=reg.get("m1_text","")
    require(text and hashlib.sha256(text.encode()).hexdigest()==reg["m1_sha"],"missing or mismatched M1 bytes")
    r=json.loads(text,object_pairs_hook=unique)
    names=("hardware","daylight","clear_dusk","nocturnal","night")
    hashes=r.get("cand_sha256",{})
    require(set(hashes)==set(names) and all(re.fullmatch("[0-9a-f]{64}",v) for v in hashes.values())
            and hashes[names[reg["library"]-1]]==reg["candidate_gp_sha"],"wrong M1 candidate or library")
    from proof import classify
    if reg.get("payload")=="M5-ID":
        variants=frozen("sources.json")["variants"].values()
        expected={names[v["library"]-1]:v["M5-ID"] for v in variants if v["arm"]==reg["target_arm"]}
    else:
        require(reg.get("payload")=="G1","missing diagnostic payload identity")
        expected=reg["candidate_slots"]
        require(reg["inactive_slots_measured"] is False,"non-active GP slots cannot be measured here")
    return classify(r,expected,arm=reg.get("target_arm"))


def validate(reg,approval_sha256=None):
    keys = {"library","target_arm","payload","source_sha","baseline_gp_sha","candidate_gp_sha",
            "m1_sha","baseline_package","candidate_package"}
    keys.add("m1_text")
    if reg.get("payload")=="G1":
        from verify import unique
        keys.update(("candidate_slots","inactive_slots_measured","approval_text"))
        raw=reg["approval_text"]
        pin=approval_sha256 or os.environ.get("M5_G1_APPROVAL_SHA256")
        require(isinstance(raw,str) and hashlib.sha256(raw.encode()).hexdigest()==pin,
                "G1 needs an independent, pinned original approval")
        external=json.loads(raw,object_pairs_hook=unique)
        projected={k:v for k,v in reg.items() if k not in ("m1_text","inactive_slots_measured","approval_text")}
        require(json.dumps(external,sort_keys=True)==json.dumps(projected,sort_keys=True),
                "registration diverges from pinned approval")
    require(set(reg)==keys, "missing/unknown registry fields")
    for k in keys-{"library","target_arm","payload","m1_text","candidate_slots","inactive_slots_measured","approval_text"}:
        require(re.fullmatch("[0-9a-f]{64}", reg[k]),"invalid registry digest "+k)
    lib, arm, kind = reg["library"], reg["target_arm"], reg["payload"]
    require(type(lib) is int and lib in (1,2,3,4) and kind in ("G1","M5-ID"),"bad GP library")
    row = frozen("sources.json")["variants"].get(reg["source_sha"])
    require(row and row["arm"]==arm and arm!="A" and row["library"]==lib, "wrong target source")
    require(reg["baseline_gp_sha"]==frozen("fingerprints.json")[str(lib)][kind] and
            reg["candidate_gp_sha"]!=reg["baseline_gp_sha"], "GP control or baseline mismatch")
    bound_receipt(reg)
    if kind=="M5-ID":
        require(reg["candidate_gp_sha"]==row[kind],
                "wrong diagnostic source or M1 receipt for target")
    else:
        # G1's D payload is separately authored. Never register a known E/production library.
        forbidden = {v[k] for v in frozen("fingerprints.json").values() for k in ("G1","M5-ID","A","split")}
        rows = frozen("sources.json")["variants"]
        forbidden.update(rows)
        forbidden.update(v[k] for v in rows.values() for k in ("M5-ID","split"))
        from gi_protocol import BUILDS, family
        for variant in BUILDS:
            planes,_,prod=family(variant=variant)
            for hashes in [*planes.values(),*prod.values()]:
                forbidden.update(hashes.values())
        slots=reg["candidate_slots"]
        require(len(set(slots.values()))==5 and not set(slots.values()).intersection(forbidden),
                "invalid G1 diagnostic or inactive slot reuse")
    require(reg["baseline_package"]!=reg["candidate_package"], "different GP builds need distinct package IDs")
    return reg


def authorize(reg, role, lib, kind, digest):
    if reg is None:
        expected = frozen("fingerprints.json")[str(lib)][kind]
    else:
        validate(reg)
        require(role in ("A","B") and reg["library"]==lib and reg["payload"]==kind,
                "wrong registry group, library or payload")
        expected = reg["baseline_gp_sha" if role=="A" else "candidate_gp_sha"]
    require(digest==expected,"unregistered GP library")


def main():
    from verify import read_json, save, digest
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--approval",type=Path,required=True,help="signed-off registry with m1_sha")
    p.add_argument("--approval-sha256",help="external SHA of the original five-slot approval, mandatory for G1")
    p.add_argument("--m1",type=Path,required=True,help="M1 check --json for this diagnostic")
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    reg=read_json(args.approval)
    if reg.get("payload")=="G1":
        require(args.approval.resolve()!=args.m1.resolve() and digest(args.approval)==args.approval_sha256,
                "need a separately pinned G1 slot approval")
        reg["inactive_slots_measured"]=False
        reg["approval_text"]=args.approval.read_bytes().decode()
    reg["m1_text"]=args.m1.read_bytes().decode()
    validate(reg,args.approval_sha256)
    require(reg["m1_sha"]==digest(args.m1),"M1 changed while reading")
    require(digest(args.source)==reg["source_sha"] and digest(args.candidate)==reg["candidate_gp_sha"],
            "wrong files for approval")
    save(args.out,reg)


if __name__=="__main__":
    main()
