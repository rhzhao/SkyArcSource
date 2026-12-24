#!/usr/bin/env python3
"""Isolated, offline period policy trial. Never emits a C03 seal or deployable package."""
import argparse
from pathlib import Path
import sys

import gi_protocol as wire
from proof import LIBS, named, receipt
from verify import check, digest, read_json, save, EFFECTS
from gp import library_for


def policy(variant,mask,report):
    check(type(mask) is int and 1<=mask<32 and bool(mask&1)==bool(mask&16),
          "unknown period mask or mixed hardware/night owners")
    prod=wire.family(variant=variant)[2]
    base,arm=named(prod["A"]),named(prod[variant])
    review=receipt(report,arm,formal=True)
    check(review["night_policy"]=="chain" and not review["fallback_slots"],
          "the full source must be one canonical five-slot family")
    owners={}
    for i,name in enumerate(LIBS):
        enabled=bool(mask&(1<<i))
        owners[name]=dict(owner=variant if enabled else "A",sha256=(arm if enabled else base)[name],
                          reason="Normal" if enabled else "PolicyA")
    return dict(variant=variant,build=wire.BUILDS[variant],period_mask=mask,slots=owners,
                canonical_hw_sha256=arm["hardware"],m1_sha256=review["sha256"],
                source_grade=review["static_grade"],source_slots=arm,night_policy=review["night_policy"])


def observe(expected,stamp):
    """Recompute all slot decisions. The fixture is an observation, never a runtime signature."""
    check(wire.fingerprint(stamp["policy"])==wire.fingerprint(expected),"wrong five-slot owner or freeze")
    p,q=stamp["period"],stamp["quality"]
    check(type(p) is int and p in range(4) and type(q) is int and q in (1,2) and
          type(stamp["weather"]) is int and stamp["weather"] in range(3) and type(stamp["mixed"]) is bool,
          "unsupported period, quality, weather or fallback")
    mixed=stamp["mixed"]
    check(not mixed or (p==3 and q==1),"illegal mixed night")
    check(type(stamp.get("visibility")) is int and stamp["visibility"] in range(4),"missing visibility")
    main=library_for(p,q,stamp["weather"],stamp.get("nocturnal_loaded"),stamp["visibility"])
    check(mixed==(p==3 and q==1 and main==1),"night fallback disagrees with loaded state")
    if p==3 and q==1:
        check(stamp.get("night_loaded") is mixed,"missing or contradictory town load")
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
    effects=EFFECTS
    check(wire.fingerprint(stamp["effects"])==wire.fingerprint(dict.fromkeys(effects,binding)),
          "mixed effect snapshot")
    return "POLICY_A_ONLY" if first["reason"]=="PolicyA" else "CANDIDATE_ONLY"


def corroborate(plan,stamp_path,witness_path,pin):
    """Check a separately pinned observation. This is still not a hardware attestation."""
    check(witness_path and pin and not stamp_path.samefile(witness_path)
          and not stamp_path.is_symlink() and not witness_path.is_symlink()
          and digest(witness_path)==pin,"missing or aliased independent witness")
    h=digest(stamp_path)
    stamp=read_json(stamp_path)
    observed=observe(plan,stamp)
    fields=("run","serial","period","quality","weather","visibility","mixed","actual","reason","revoked_mask",
            "library","town","library_sha256","town_sha256","epoch_id","scene_snapshot_id","cb_epoch","effects")
    if stamp["period"]==3 and stamp["quality"]==1:
        fields+=("nocturnal_loaded","night_loaded")
    check(type(stamp["serial"]) is int and stamp["serial"]>0 and isinstance(stamp["run"],str)
          and stamp["run"].strip(),"missing observed run or serial")
    witness=read_json(witness_path)
    expected=dict(schema="M5-independent-observation-1",policy_sha256=wire.fingerprint(plan),
                  observed={k:stamp[k] for k in fields})
    check(wire.fingerprint(witness)==wire.fingerprint(expected) and digest(witness_path)==pin
          and digest(stamp_path)==h,"independent witness conflict or changed input")
    return dict(observation=observed,stamp_sha256=h,witness_sha256=pin,status="REVIEW_REQUIRED")


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--variant",choices=wire.BUILDS,required=True)
    a.add_argument("--mask",type=lambda x:int(x,0),required=True)
    a.add_argument("--m1",type=Path,required=True)
    a.add_argument("--stamp",type=Path)
    a.add_argument("--witness",type=Path)
    a.add_argument("--witness-sha256")
    a.add_argument("--out",type=Path,required=True)
    args=a.parse_args()
    result=dict(release_approved=False,package_approved=False,
                missing=["independent_freeze","C03_period_seal","runtime_policy","independent_publication"])
    try:
        check(bool(args.stamp)==bool(args.witness)==bool(args.witness_sha256),"need stamp, witness and external pin")
        check(not args.stamp or not (args.stamp.samefile(args.m1) or args.witness.samefile(args.m1)),
              "same file cannot prove a policy")
        plan=policy(args.variant,args.mask,args.m1)
        result.update(policy=plan,status="SOURCE_ONLY")
        if args.stamp:
            result.update(corroborate(plan,args.stamp,args.witness,args.witness_sha256))
    except (ValueError,OSError,TypeError,KeyError) as exc:
        result.update(status="INVALID",error=str(exc))
    save(args.out,result)
    print(result["status"])
    return 0 if result["status"]=="SOURCE_ONLY" else 2


if __name__=="__main__":
    sys.exit(main())
