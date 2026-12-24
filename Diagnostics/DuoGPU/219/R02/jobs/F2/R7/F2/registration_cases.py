"""Independent offline NF2-R6-01 controls. No generator or verify.py test builders."""
import csv
import json
from pathlib import Path
from copy import deepcopy
import sys
import group_gate

# External test vectors from predeclared ASCII JSON, checked with shasum.
# Only the first list is admissible. The other pins isolate structural errors.
FULL="0fb399ee1fc0b4900e1bcbc380bb4ac3a5d09548b73ba8215f326a2870a1f480"
ROLLBACK="ffc3342b70fa3c37dde41008edf157b81afa6185676f3fd57fc6bd97b9002d08"
GAP="6bcc3a3fbc771b7eeb743ad70c451fb95aebf96d94fee9d9438cb8320661e2f0"
PLAN=dict(period=1,quality=1,weather=0,visibility=0)
SEAL="9e00077ab6de831f"

def ticket(i,scene):
    command=dict(passes=["main","shadow","mirror"],command_id="c"+str(i))
    return dict(submission_id="s"+str(i),scene_epoch=scene,run_id="pilot",frame_index=i,commands=[command])

def collect(reg,expected):
    rows=[]
    for t in reg:
        identity={k:t[k] for k in ("run_id","frame_index","submission_id","scene_epoch")}
        binding=dict(identity,epoch=4,arm="F2",platform="ios",variant="entry",mode="on",
                     seal=SEAL,lib_id=3,active_sha256=expected["clear_dusk.metal"],plan=PLAN.copy())
        _,frame=group_gate.preset("ios",**PLAN)
        libs={}
        for n,name in enumerate(("hardware","daylight","clear_dusk","nocturnal","night"),1):
            digest=expected[name+".metal"]
            libs[name+".metal"]=dict(id=n,arm="F2",epoch=4,variant="entry",mode="on",
                source_sha256=digest,compiled="ok" if n<5 else "fallback_unused",loaded=n<5,
                origin="F2" if n<5 else "-",sha256=digest if n<5 else "",note="")
        row=dict(identity,epoch=4,platform="ios",variant="entry",mode="on",seal=SEAL,
                 requested="F2",actual="F2",lib_id=3,active_sha256=expected["clear_dusk.metal"],
                 fixed_sha256=group_gate.FROZEN.copy(),fallback="none",partial="",libs=libs,
                 frame=frame,atomic=True,late_rejected=True,retire_after_last_use=True,
                 route=dict(binding=deepcopy(binding),frame=deepcopy(frame)),
                 snapshot=dict(binding=deepcopy(binding),versions=dict.fromkeys(group_gate.SCENE,t["scene_epoch"])),
                 execution=[dict(deepcopy(c),binding=deepcopy(binding),completed=True,foreground=True,
                                 cancelled=False,gpu_error=False,late=False) for c in t["commands"]])
        rows.append(row)
    return dict(run_id="pilot",closed=True,frames=rows)

def vectors():
    full=[ticket(7,41),ticket(8,42),ticket(9,42)]
    yield "presealed_41_42_42",full,FULL,None
    yield "rollback_matching_pin",full[:2]+[ticket(9,41)],ROLLBACK,"registration"
    yield "gap_matching_pin",full[::2],GAP,"registration"
    yield "substitute_pin",full,GAP,"registration_sha256"
    yield "no_registrar_pin",full,None,"registration_sha256"
    yield "drop_failed_tail",full[:2],FULL,"registration_sha256"
    yield "drop_failed_head",full[1:],FULL,"registration_sha256"
    yield "drop_middle_renumber",full[:1]+[dict(full[-1],frame_index=8)],FULL,"registration_sha256"
    yield "rewrite_scene_and_callbacks",full[:2]+[ticket(9,43)],FULL,"registration_sha256"
    changed=deepcopy(full)
    changed[2]["commands"][0]["command_id"]="replacement"
    yield "rewrite_command_and_callbacks",changed,FULL,"registration_sha256"
    yield "failed_tail_intact",full,FULL,"9:completion:c9"

def exercise(decide, *, check=True):
    out=csv.writer(sys.stdout,lineterminator="\n")
    out.writerow("case valid_sample accepted_frames publish invalidated_ids reasons".split())
    expected=group_gate.reference("entry","on")
    for label,reg,pin,reason in vectors():
        run=collect(reg,expected)
        if label=="failed_tail_intact":
            run["frames"][-1]["execution"][0]["gpu_error"]=True
        result=decide("F2",expected,run,epoch=4,platform="ios",variant="entry",mode="on",
                      expected_seal=SEAL,source_failures=[],plan=PLAN.copy(),scene_epoch=None,
                      registration=reg,registration_sha256=pin)
        out.writerow([label,result["valid_sample"],result["accepted_frames"],result["publish"],
                      "|".join(map(str,result["invalidated_ids"])),"|".join(result["reasons"])])
        if check:
            assert result["reasons"]==([reason] if reason else []), (label,result)
            assert result["valid_sample"] is (reason is None)
            assert result["accepted_frames"]==(0 if reason else 3)
            assert result["publish"]==("A" if reason else "F2")
            assert result["invalidated_ids"]==([1,2,3,4,5] if reason else [])

if __name__=="__main__":
    if not __debug__:
        raise ValueError("assertions required")
    for (label, reg, pin, _), name in zip(vectors(), ("sealed","rollback","gap")):
        independent=json.loads((Path(__file__).parent/"evidence"/(name+".json")).read_bytes())
        assert group_gate.same(independent,reg) and group_gate._sealed(reg,pin),label
    exercise(group_gate.decide)
