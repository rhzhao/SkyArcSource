from edit import *
sub('launch.py','def export_hashes(d,receipt,verify_data=True):','def export_hashes(d,receipt,known=None):')
sub('launch.py','''        if verify_data or k in mandatory:
            check(digest(file)==h,"unsealed launch or stale export "+k)''','''        observed=(known or {}).get(k)
        check((observed if observed is not None else digest(file))==h,"unsealed launch or stale export "+k)''')
sub('gi220.py','export_hashes(d,rec,verify_data=False)','export_hashes(d,rec,known={"data/"+k:h for k,h in hashes.items()})')
sub('proof.py','    return dict(static_grade=level,reasons=why,\n                scope="FORMAL_STATIC_ONLY" if formal else "DIAGNOSTIC_ONLY",','''    scope="FORMAL_STATIC_ONLY" if formal else "DIAGNOSTIC_ONLY"
    return dict(static_grade=level,reasons=why,scope="PER_SLOT_FALLBACK" if fallback else scope,''')
sub("audit.py",'        receipt=read_json(directory/"result.json")','''        pins={0:"1202df6d57f933d074b8678fb47825432e58d92220ca2e3a688bac0a5b741e14",
              1:"a9e99dec6f635e000b1c228287b5acf7f9890a6a607aac0b5c43a7c3260f2f57"}
        check(digest(directory/"result.json")==pins[result["runs"][0]["identity"]["period"]],
              "wrong frozen 221 failure receipt")
        receipt=read_json(directory/"result.json")''')
sub("period_lock.py","def main():",'''def corroborate(plan,stamp_path,witness_path,pin):
    """Check a separately pinned observation. This is still not a hardware attestation."""
    check(witness_path and pin and not stamp_path.samefile(witness_path)
          and not stamp_path.is_symlink() and not witness_path.is_symlink()
          and digest(witness_path)==pin,"missing or aliased independent witness")
    h=digest(stamp_path)
    stamp=read_json(stamp_path)
    observed=observe(plan,stamp)
    fields=("run","serial","period","quality","weather","mixed","actual","reason","revoked_mask",
            "library","town","library_sha256","town_sha256","epoch_id","scene_snapshot_id","cb_epoch","effects")
    check(type(stamp["serial"]) is int and stamp["serial"]>0 and isinstance(stamp["run"],str)
          and stamp["run"].strip(),"missing observed run or serial")
    witness=read_json(witness_path)
    expected=dict(schema="M5-independent-observation-1",policy_sha256=wire.fingerprint(plan),
                  observed={k:stamp[k] for k in fields})
    check(wire.fingerprint(witness)==wire.fingerprint(expected) and digest(witness_path)==pin
          and digest(stamp_path)==h,"independent witness conflict or changed input")
    return dict(observation=observed,stamp_sha256=h,witness_sha256=pin,status="REVIEW_REQUIRED")


def main():''')
sub("period_lock.py",'    a.add_argument("--out",','''    a.add_argument("--witness",type=Path)
    a.add_argument("--witness-sha256")
    a.add_argument("--out",''')
sub("period_lock.py",'        check(not args.stamp or not args.stamp.samefile(args.m1),"same file cannot prove a policy")','''        check(bool(args.stamp)==bool(args.witness)==bool(args.witness_sha256),"need stamp, witness and external pin")
        check(not args.stamp or not (args.stamp.samefile(args.m1) or args.witness.samefile(args.m1)),
              "same file cannot prove a policy")''')
span("period_lock.py",'            result.update(observation=observe','    except (ValueError','''            result.update(corroborate(plan,args.stamp,args.witness,args.witness_sha256))
''')
sub("regrade.py",'peak=r["floor"]["peak"],cross=', 'peak=r["floor"]["peak"],conditioned=r["strata"],unconditioned_cross=')
sub("regrade.py",'    save(a.out,data)','''    for build in (220,221):
        grouped=base/"strata"/f"{build}.json"
        report=read_json(grouped)
        check(report["build"]==build and report["release_approved"] is False and report["package_approved"] is False,
              "wrong stratified report")
        data.setdefault("archive_by_series",{})[str(build)]=dict(sha256=digest(grouped),**{
            key:report[key] for key in ("totals","status","outcomes")})
    save(a.out,data)''')
