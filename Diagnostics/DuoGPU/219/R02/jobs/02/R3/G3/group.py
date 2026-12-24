"""Read-only cross-job checks. Not required for standalone assembly."""
import json
import sys
import patch
from pathlib import Path
from collections import Counter
from freeze import D,A1,JOB,digest


def main():
    if not __debug__: raise SystemExit("assertions required")
    module=D/"jobs/MSL/R3/M1"
    sys.path.insert(0,str(module))
    import msl219
    print("M1",digest(Path(msl219.__file__).read_bytes()))
    for name,expected in (
            ("gc3.json","0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a"),
            ("gc3_production.json","6051415c853f9450020ff33f1b0b50eeff86a43e77433033720fccdd48c1f9b6"),
            ("gc3_deltas.json","c02e8899795e97b255f583152d7596518fd1f6bf71960be585e17cbdc837c234")):
        for root in (JOB,JOB.parent/"G1",D/"jobs/MSL/R3/M5"):
            assert digest((root/name).read_bytes())==expected
        print("G3/G1/M5",name,expected)
    assert (JOB.parent/"G2/gc3.json").read_bytes()==(JOB/"gc3.json").read_bytes()
    ref=json.loads((JOB.parent/"M3/out/m3plane/m3plane.json").read_bytes())
    assert ref["parent_manifest"]["sha256"]==digest((JOB/"gc3.json").read_bytes())
    assert ref["probe_sha256"]==digest((JOB/"probe.py").read_bytes())
    print("G2 plane registry and M3 GC3 A parent OK")
    formal=json.loads((JOB/"gc3_production.json").read_bytes())["production"]
    probes=json.loads((JOB/"gc3.json").read_bytes())
    for tag,table in {**formal,**probes}.items():
        if tag=="A": continue
        root=JOB/("full" if tag in formal else "diagnostic/GC3")/tag
        shas={Path(name).stem:table[str(i)] for i,name in enumerate(patch._RT,1)}
        issues=msl219.check_set(A1,root,mode="split" if tag=="GCS3" else "on",frozen=shas)
        print(tag,"5/5",dict(Counter((x["level"],x["cat"]) for x in issues)),flush=True)
        for row in issues:
            if row["level"]=="WARN" and row["cat"]!="签名":
                print(row)
        assert not [x for x in issues if x["level"]=="FAIL"],issues
    print("PASS 6 x 5 frozen files; diagnostic only")


if __name__=="__main__":
    main()
