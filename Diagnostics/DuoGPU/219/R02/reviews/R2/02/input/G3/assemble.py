"""Materialize self-contained review sources under this job only. No shared installation."""
import argparse
import json
from difflib import unified_diff
from pathlib import Path
import check
import inplace
import patch
import city_only

ROOT=check.JOB
BL=check.A1


def put(path,body,emit):
    path=ROOT/path
    if ROOT not in path.resolve().parents or path.resolve()!=path:
        raise ValueError("redirected output")
    if path.exists():
        if path.read_bytes()!=body.encode(): raise ValueError("drift "+str(path))
    else:
        if not emit: raise ValueError("missing "+str(path))
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as f: f.write(body.encode())


def diff(a,b,aname,bname):
    return "".join(unified_diff(a.splitlines(True),b.splitlines(True),aname,bname))


def main():
    if not __debug__: raise SystemExit("assertions required")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit",action="store_true",help="create missing review files only")
    emit=parser.parse_args().emit
    fp=json.loads((ROOT/"fingerprints.json").read_text())["production"]
    fp.update(json.loads((ROOT/"gi_production.json").read_text())["production"])
    fp["GC"]=json.loads((ROOT/"gc_production.json").read_text())
    old=(check.D/"jobs/02/R1/G3/patch.py").read_text()
    assert check.HASH(old)=="f70e9b5c3752daa57c9831481ed8ccc2013b9f391218a25fd531de2e8ba0fb96"
    put("R1-to-R2.diff",diff(old,(ROOT/"patch.py").read_text(),"R1/G3/patch.py","R2/G3/patch.py"),emit)
    for i,name in enumerate(patch._RT,1):
        a=(BL/name).read_text()
        assert check.HASH(a)==fp["A"][str(i)]
        variants={"GS":patch.transform(a,"split"),"G":patch.transform(a),
                  "GT":patch.retain_tint(a,"on"),"GIS":inplace.transform(a,"split"),
                  "GI":inplace.transform(a),"GC":city_only.transform(a)}
        for key,s in variants.items():
            assert check.HASH(s)==fp[key][str(i)]
            put("full/"+key+"/"+name,s,emit)
            if i==1:
                target="GT-vs-G.hardware.diff" if key=="GT" else key+".hardware.diff"
                ref="G" if key=="GT" else "A"
                put(target,diff(variants["G"] if ref=="G" else a,s,ref+"/"+name,key+"/"+name),emit)
        if i==1:
            put("G.R1-to-R2.hardware.diff",diff(patch.r1_transform(a),variants["G"],"R1-G/"+name,"G/"+name),emit)
        for key,mod,manifest in (("G",patch,"g3"),("GI",inplace,"gi"),("GC",city_only,"gc")):
            entries=json.loads((ROOT/(manifest+".json")).read_text())
            for label,row in entries.items():
                diag=mod.diagnostic(a,label[0],"M5-ID" if label[-1]=="E" else "G3-MAT")
                assert check.HASH(diag)==row[str(i)]
                put("diagnostic/"+key+"/"+label+"/"+name,diag,emit)
        print("PASS",name,"6 research candidates and 12 independent GP libraries")
    print("No work/ output. G and GS archival only. ship=A")


if __name__=="__main__":main()
