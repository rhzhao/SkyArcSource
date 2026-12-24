exec(open('tmp/change.py').read().split("change('selection'")[0])
section('launch','    if lab is None:', '    check(lab["requested"]', '''    check(type(lab) is dict,"missing app lab, archive only")
''')
section('launch','        if tag.is_file():','    check(launch_summary(path)', '''        check(not tag.is_symlink() and receipt["hashes"].get("data/photos219.json")==digest(tag),
              "unsealed photos219.json")
        app=read_json(tag)
        check_app(d,meta,app)
        check(lab is None or lab==app["lab"],"changed photo lab")
        lab=app["lab"]
''')
change('launch','    check(type(app["schema"])','    check(type(app) is dict and type(app.get("lab")) is dict and type(app["schema"])')
change('launch','    check_rt(app["lab"]["rt"],app["gpu"])','''    check_rt(app["lab"]["rt"],app["gpu"])
    check(app["lab"]["actual"]==app["lab"]["requested"]==meta["arm"],"wrong app arm")
    if int(meta["build"])>=220:
        check(app["lab"]["partial"]=="" and app["lab"]["seal"]==seal(app["lab"]),"bad app seal")''')
change('prepare','    from selection import loaded\n','    from selection import loaded,Missing\n')
change('prepare','    from selection import Missing,climate\n','    check(not (d/"photos219.json").is_symlink(),"linked photo receipt")\n')
change('prepare','    from launch import check_app\n    vis=check_app(d,meta,app)','''    from launch import check_app
    # Retain the original sidecar bytes across the two launch checks.
    sidecar=digest(d/"photos219.json")
    vis=check_app(d,meta,app)''')
change('prepare','    app = read_json(d/"photos219.json")\n','')
change('prepare','    sidecar=digest(d/"photos219.json")','    sidecar=digest(d/"photos219.json")\n    app=read_json(d/"photos219.json")')
change('prepare','    device=carrier(d,files,meta,route[0],app["lab"])','    device=carrier(d,dict(files,**{"photos219.json":sidecar}),meta,route[0],app["lab"])\n    check(digest(d/"photos219.json")==sidecar,"changed photo receipt")')
change('stratify','from selection import loaded, climate, Missing','from selection import loaded, Missing')
change('stratify','    h=route[0]["library_sha256"]\n    origin="A" if arm in ("A","VS","VO","V") else arm\n','')
change('stratify','    q,p,arm=meta["quality"],meta["period"],meta["arm"]','    q,p=meta["quality"],meta["period"]')
change('gi220','    if app is not None:\n        identity.update({k:app[k] for k in ("gpu","model","os")})','    if nora:\n        identity.update({k:app[k] for k in ("gpu","model","os")})')
change('gi220','    check_logged_rt(log,app["lab"] if app else None)','    identity["rt_log"]=check_logged_rt(log,app["lab"] if app else None)')
change('gi220','r["plane"]+".app_identity_crc_climate_end_state"','r["plane"]+".app_identity_crc_end_state"')
change('gi220','    audit.ledger(out/"frames.csv",result)','''    result["coverage"]=dict(planned=len(shots)+(len(EAST) if east else 0),
                            retained=len(result["frames"]),
                            statuses=dict(__import__("collections").Counter(r["status"] for r in result["frames"].values())),
                            app_receipts=sum(bool(r["app_receipt"]) for r in runs),expected_app_receipts=4)
    if result["coverage"]["app_receipts"]!=4:
        result["evidence_grade"]="INCOMPLETE"
    audit.ledger(out/"frames.csv",result)''')
change('gi220','import argparse','import argparse\nfrom collections import Counter')
change('gi220','dict(__import__("collections").Counter','dict(Counter')
change('gi220','    lab=app["lab"] if app is not None else read_json','    lab=app["lab"] if app is not None else read_json')
change('gi220','    if not runs[0]["nora"]:', '    if not runs[0]["nora"]:')
change('gi220','        report=dict(status="INCOMPLETE" if isinstance(e,Missing) else "INVALID",variant=a.variant,error=', '''        report=dict(status="INCOMPLETE" if isinstance(e,Missing) else "INVALID",variant=a.variant,
                    attempted_planes=[dict(plane=k,root=str(v)) for k,v in zip(PLANES,a.runs)],
                    expected_shots=[] if a.prove_only else (a.shots or NORA)+(EAST if a.east else []),
                    error=''')
change('proof','if r.get("tool_build")=="R7":','if r.get("tool_build") in ("R7","R8"):')
change('proof','malformed R7 metadata','malformed check metadata')
change('handoff','            view=proof.classify(r,slots,role=="adm",tag,first)','''            directory=(Path("tmp")/BATCH/("planes"+str(b))/tag if role=="plane" else
                       D/"packages"/external["package"]/"proof/src/graphics/src/apple/bench219"/tag)
            check(r["cand_dir"]==str(directory),"wrong source path for build, arm or plane")
            view=proof.classify(r,slots,role=="adm",tag,first)''')
change('grade_pin','return "受限准入",[*reasons,"M5 requires chain for full admission"]','return "受限准入",["M5 requires chain for full admission"]')
change('evidence_scope','profile = dict(archived_proved=proved, archived_missing=missing)','''profile = dict(archived_proved=proved, archived_missing=missing,
                           R8_unverified=["visibility","actual_PSO_binding","external_consumption"],
                           R8_use="ARCHIVE_ONLY")''')
change('evidence_scope','diagnostics[key] = dict(path=path, frames=frames, frozen_summary=d)','''check(sum("shot" in x for x in frames)==34,"capture denominator drift")
        diagnostics[key] = dict(path=path, frames=frames, frozen_summary=d,planned=34,
                                uncompared=34-d["compared"],whole_group_approved=False)''')
