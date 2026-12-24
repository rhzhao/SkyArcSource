#!/usr/bin/env python3
"""Isolated, offline period policy trial. Never emits a C03 seal or deployable package."""
import argparse
from pathlib import Path
import sys

import gi_protocol as wire
from proof import LIBS, named, receipt
from verify import check, digest, read_json, save


def policy(variant,mask,report):
    check(type(mask) is int and 0<=mask<32 and bool(mask&1)==bool(mask&16),
          "unknown period mask or mixed hardware/night owners")
    prod=wire.family(variant=variant)[2]
    base,arm=named(prod["A"]),named(prod[variant])
    review=receipt(report,arm,formal=True)
    owners={}
    for i,name in enumerate(LIBS):
        enabled=bool(mask&(1<<i))
        owners[name]=dict(owner=variant if enabled else "A",sha256=(arm if enabled else base)[name],
                          reason="Normal" if enabled else "PolicyA")
    return dict(variant=variant,build=wire.BUILDS[variant],period_mask=mask,slots=owners,
                canonical_hw_sha256=arm["hardware"],m1_sha256=review["sha256"])


def observe(expected,stamp):
    """Recompute all slot decisions. The fixture is an observation, never a runtime signature."""
    check(wire.fingerprint(stamp["policy"])==wire.fingerprint(expected),"wrong five-slot owner or freeze")
    p,q=stamp["period"],stamp["quality"]
    check(type(p) is int and p in range(4) and type(q) is int and q in (1,2) and
          type(stamp["weather"]) is int and stamp["weather"]==0 and type(stamp["mixed"]) is bool,
          "unsupported period, quality, weather or fallback")
    mixed=stamp["mixed"]
    check(not mixed or (p==3 and q==1),"illegal mixed night")
    main=1 if q==2 or mixed else (2,3,1,4)[p]
    town=5 if mixed else main
    slots=expected["slots"]
    first,second=(slots[LIBS[k-1]] for k in (main,town))
    check(first["owner"]==second["owner"] and stamp["actual"]==first["owner"] and
          stamp["reason"]==first["reason"] and stamp["requested"]==expected["variant"] and
          type(stamp["library"]) is int and type(stamp["town"]) is int and
          stamp["library"]==main and stamp["town"]==town and
          stamp["library_sha256"]==first["sha256"] and stamp["town_sha256"]==second["sha256"],
          "fault, cross-library identity, or unexpected period withdrawal")
    check(type(stamp["revoked_mask"]) is int and stamp["revoked_mask"]==0,"fault latch is not policy")
    token=stamp["scene_snapshot_id"]
    epoch=stamp["epoch_id"]
    check(type(epoch) is int and 0<epoch<2**64 and type(stamp["cb_epoch"]) is int and
          stamp["cb_epoch"]==epoch and isinstance(token,str) and token.strip(),"missing or stale epoch")
    binding=dict(scene_snapshot_id=token,epoch_id=epoch,owner=first["owner"],
                 library_sha256=first["sha256"],town_sha256=second["sha256"])
    effects=("main","mirror","shadow","foliage","trace","hit","geometry","materials","lights")
    check(wire.fingerprint(stamp["effects"])==wire.fingerprint(dict.fromkeys(effects,binding)),
          "mixed effect snapshot")
    return "POLICY_A_ONLY" if first["reason"]=="PolicyA" else "CANDIDATE_ONLY"


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--variant",choices=wire.BUILDS,required=True)
    a.add_argument("--mask",type=lambda x:int(x,0),required=True)
    a.add_argument("--m1",type=Path,required=True)
    a.add_argument("--stamp",type=Path)
    a.add_argument("--out",type=Path,required=True)
    args=a.parse_args()
    result=dict(release_approved=False,package_approved=False,
                missing=["C03_period_seal","runtime_policy","independent_publication"])
    try:
        plan=policy(args.variant,args.mask,args.m1)
        result.update(policy=plan,status="SOURCE_ONLY")
        if args.stamp:
            result.update(observation=observe(plan,read_json(args.stamp)),
                          stamp_sha256=digest(args.stamp),status="REVIEW_REQUIRED")
    except (ValueError,OSError,TypeError,KeyError) as exc:
        result.update(status="INVALID",error=str(exc))
    save(args.out,result)
    print(result["status"])
    return 0 if result["status"]=="SOURCE_ONLY" else 2


if __name__=="__main__":
    sys.exit(main())
