from edit import *
sub("prepare.py",'    return dict(run=app["run"], common=common, requested=arm, arm=arm,','''    from strata import dispatch
    return dict(run=app["run"], common=common, requested=arm, arm=arm,dispatch=dispatch(whole),''')
sub("verify.py",'    gp_runs = {}','''    conditioned=bool(plan.get("production") and plan["series"]=="nora")
    if conditioned:
        from strata import differences,key,compare
        report["dispatch_differences"]=differences([r["record"] for r in runs])
        report["dispatch_columns"]=["streaming","uploads","charged","skips","cumulative_uploads","cumulative_charged"]
    gp_runs = {}''')
sub("verify.py",'        for row in item["cross"]:\n            if row["outside"]','''        if conditioned:
            entries=[(r["label"],key(r["record"],s),r) for r in runs]
            item["strata"]=compare(entries[:5],entries[5:],lambda r:png(r,s,output))
            for name in item["strata"]["reject"]:
                report["reject"].append(s+" "+name+" changed at matching stream state")
            if item["strata"]["missing"]:
                notes.append(s+" incomplete stream strata")
            item["cross_scope"]="unconditioned observation only"
        for row in item["cross"]:
            if conditioned:
                continue
            if row["outside"]''')
sub("verify.py",'        report["shots"][s] = item','''        if conditioned:
            item["evidence_grade"]=item["strata"]["status"]
            item["status"]="ROLLBACK_A" if item["strata"]["reject"] else (
                "INCOMPLETE" if item["strata"]["missing"] else "REVIEW_REQUIRED")
            if item["strata"]["missing"]:
                item["missing"].append("complete_same_state_references")
        report["shots"][s] = item''')
