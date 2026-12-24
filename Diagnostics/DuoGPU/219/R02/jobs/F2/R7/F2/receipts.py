"""Read-only cross-check against M1 R6's static receipt classifier."""
import hashlib
import json
from pathlib import Path
from verify import BUILDS, JOB
import group_gate
import patch

def main():
    import gradelock, receipt_guard
    grade = gradelock.load()
    if not __debug__:
        raise ValueError("assertions required")
    parent=patch.baseline()
    orig=patch.render(parent,"split",lambda s,m:s)
    for v,(mod,sub,_) in BUILDS.items():
        for mode in ("split","on"):
            name="m1-"+v+"-"+mode
            policy="a1" if v in ("fog","entry") else "chain"
            want=patch.reference(v,mode)
            assert patch.fingerprints(patch.render(parent,mode,mod.transform))==want
            assert not group_gate.inspect_group(JOB/"generated"/sub/mode,want)
            for suffix in (".json",".receipt.json"):
                r=json.loads((JOB/"evidence"/(name+suffix)).read_text())
                assert r["tool_build"]=="R6"
                grade_info=receipt_guard.classify(r, JOB/"evidence"/(name+".json"),grade=grade)
                assert grade_info["class"]=="同版资料", grade_info
                assert not any("复读未通过" in item for item in grade_info["why"]),grade_info
                level,reasons=grade.receipt_grade(r)
                assert level==("受限准入" if policy=="a1" or mode=="split" else "准入"), reasons
                assert r["frozen_from"]["kind"]=="apply"
                if suffix==".receipt.json":
                    assert r["frozen_from"]["sha256"]==hashlib.sha256((JOB/"evidence"/(name+".json")).read_bytes()).hexdigest()
                assert r["night_policy"]==policy and r["mode"]==mode
                assert {k+".metal":h for k,h in r["cand_sha256"].items()}==want
                if suffix==".json":
                    assert r["written"] and hashlib.sha256((JOB/Path(r["patch"]).name).read_bytes()).hexdigest()==r["patch_sha256"]
                if policy=="a1":
                    assert (JOB/"generated"/sub/mode/"night.metal").read_bytes()==orig["night.metal"]
                print(name+suffix,policy,grade_info["class"],level,sum(f["level"]=="WARN" for f in r["findings"]),"WARN")
if __name__=="__main__":
    main()
