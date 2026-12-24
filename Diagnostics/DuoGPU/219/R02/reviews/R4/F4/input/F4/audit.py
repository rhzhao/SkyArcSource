"""Reject incomplete, stale or unclassified R4 results. Offline, read-only."""
from pathlib import Path
from collections import Counter
import json
import re
import sys
import csv
import check
import core
import cpu
import glass_patch
from unittest.mock import patch as override

J=check.J
E=J/"evidence"


def manifest(root, name):
    rows=(root/name).read_text().splitlines()
    seen=set()
    for line in rows:
        digest,rel=line.split("  ",1)
        assert rel not in seen and (root/rel).resolve().is_relative_to(root)
        assert check.sha((root/rel).read_bytes())==digest,rel
        seen.add(rel)
    print(name,len(seen),"matched")
    return seen


def files():
    review=core.D/"reviews/R3/F4"
    artifacts=manifest(E,"SHA256SUMS")
    assert artifacts=={str(p.relative_to(E)) for p in E.rglob("*") if p.is_file()}-{"SHA256SUMS"}
    assert len(artifacts)==155
    asserts={"input.sha256":"66206b9cad50e65f44d0a0796524e3046fce145832b0e77486b742d21f844e6a",
             "decision.md":"3d6feab39289ce1b58da58290b2e4b91b3990fa91749bb4772f959e157b2ee73"}
    for name,expected in asserts.items():
        assert check.sha((review/name).read_bytes())==expected
    for role,expected in (("NF4","c24d109de7e59d6d861b93c8117e9c3707ef48c762efeff622f8f799e5bb2da9"),
                          ("JF4","e9b057e483d4032b522c7a1b5bb3a1f3816a55426ce5b28e477266e56835d174")):
        assert check.sha((core.D/"jobs/F4/R3"/role/"report.md").read_bytes())==expected
    assert len(manifest(review/"input","../input.sha256"))==155
    old=(review/"input/F4/terrain.log").read_text().splitlines()
    assert [stats(l)["reduced"] for l in old if l.startswith("F4 ")]==[4578,4591,4568]*5
    assert sum(stats(l)["onErr"] for l in old if l.startswith("blend "))==118
    assert sum(sum(stats(l)[k] for k in ("slope","hills","night")) for l in old if l.startswith("Fine "))==2548
    assert all(stats(l)["reduced"]==0 for l in old if l.startswith("Life "))
    print("Frozen R3 evidence: F4 drift 4578/4591/4568, Fine 2548, Blend 118, Life zero reductions")
    with (J/"impact.csv").open() as f:
        rows=list(csv.DictReader(f))
        assert len(rows)==len({r["change_id"] for r in rows}) and all(all(r.values()) for r in rows)
    findings=json.loads((E/"M1.json").read_text())
    assert len(findings)==22
    for key,items in findings.items():
        assert not [i for i in items if i["level"]=="FAIL" or (i["level"]=="WARN" and i["cat"]!="采样")]
        assert sum(i["cat"]=="链" for i in items)==3
        print(key,"sampling warnings",sum(i["level"]=="WARN" for i in items))
    lock=json.loads((E/"gh/fingerprints.json").read_text())
    assert lock["state"].startswith("quarantined")
    for path,digest in lock["sources"].items():
        assert check.sha((J/path).read_bytes())==digest
    for lib in core.HASHES:
        src=(check.B/(lib+".metal")).read_text()
        assert check.sha(src.encode())==lock["libraries"][lib]["input"]
        for mode in ("split","on"):
            body=glass_patch.glass_block(src,mode)
            assert body==(E/"gh"/mode/(lib+".metal")).read_text()
            assert check.sha(body.encode())==lock["libraries"][lib][mode]
            assert body in (E/("Glass-"+mode)/(lib+".metal")).read_text()
            for tag,fn in check.ARMS.items():
                out=fn(src,mode)
                assert (E/(tag+"-"+mode)/(lib+".metal")).read_text()==out
    print("PASS 110 whole libraries and 10 private blocks regenerated from A1")


def stats(line):
    return {k:int(v) for k,v in re.findall(r"(\w+)=(\d+)",line)}


def logs(name,kind):
    lines=iter((J/name).read_text().splitlines())
    failures=Counter()
    for lib in core.HASHES:
        if kind=="negative":
            import negative
            with override.multiple(cpu.patch,**negative.overrides()):
                code=("#define NEGATIVE 1\n"+cpu.source(lib,False)).encode()
        else:
            code=cpu.source(lib,kind in ("glass","volatile"),kind=="volatile").encode()
        for flags in cpu.FLAGS:
            token=check.sha(code+" ".join(flags).encode())[:16]
            assert next(lines)==" ".join([lib,kind,token,*flags])
            if kind in ("glass","volatile"):
                line=next(lines)
                assert "cells 512/511" in line
                drift=int(flags[0]!="-O0")
                assert stats(line)==dict(base511=drift,candidate511=0,reads=14)
                counts=stats(next(lines))
                assert counts["cases"]==counts["threeD"]==38362
                assert counts["steep"]==4536 and counts["rectangularOr2"]==130 and counts["waterBypass"]==5914
                delta=stats(next(lines))
                assert delta["addresses"]==delta["total"]==drift
                assert sum(delta.values())==2*drift
                failures["address"]+=drift
                continue
            row=next(lines)
            while row.startswith("first "):
                row=next(lines)
            assert stats(row)==dict(masks=1926,hit=821,miss=1105,edge=486,steps=1440,overlap=320,
                                    steep=720,high=441,doubleLookup=0,realAirport=162,cityNorth=27)
            assert stats(next(lines))["cases"]==9708
            total=0
            for tag in ("Split","F4","Shore","Pave","Sand","City","Life" if kind=="negative" else "Runway","Fine"):
                line=next(lines)
                assert line.startswith(tag+" ")
                result=stats(line)
                count=sum(result[k] for k in ("slope","hills","night","UV"))
                if kind=="terrain":
                    assert result["increased"]==result["UV"]==0
                    if tag=="Shore":
                        assert result["maxOmit"]==1 and count==(12 if flags[0]=="-O2" else 0)
                    elif tag=="Fine":
                        assert bool(count)==(flags[0]=="-O1")
                    else:
                        assert count==0,(tag,lib,flags)
                    if tag=="Pave":
                        assert result["reduced"]==412 and result["maxOmit"]==49
                total+=count
                failures[tag]+=count
            far=stats(next(lines))
            assert far["UV"]==far["hills"]==far["night"]==0 and far["nightReduced"]==564
            assert far["hillReduced"]==dict(hardware=733,daylight=821,clear_dusk=821,nocturnal=468,night=468)[lib]
            tail=stats(next(lines))
            if kind=="terrain":
                assert tail["splitErr"]==tail["onErr"]==tail["sandDirect"]==tail["cityDirect"]==0
            if lib in ("night","nocturnal"):
                assert tail["bypassNight"]==9708 and tail["reachable"]==tail["exits"]==tail["onErr"]==0
            failures["Blend"]+=tail["onErr"]
            assert tail["total"]==total+sum(tail[k] for k in ("splitErr","onErr","sandDirect","cityDirect"))
            if flags[0]=="-O0":
                assert tail["total"]==0
        if kind=="negative":
            break
    assert next(lines,None) is None
    if kind=="negative":
        assert all(failures[tag]>0 for tag in ("Life","Shore","F4","City"))
    print(name,"verified. Isolated deltas",+failures)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    if "--sealed" in sys.argv:
        main=manifest(J,"MAIN.sha256")
        assert {"core.py","glass_patch.py","glass.metal","check.py","patch.py","cpu.py",
                "negative.py","mask_edges.cpp","mask_edges.py","fixture.cpp","terrain.cpp","gh_edges.cpp","audit.py","evidence/SHA256SUMS"}<=main
        delivery=manifest(J,"DELIVERY.sha256")
        assert delivery==main|{"MAIN.sha256","report.md","R3-to-R4.diff"}
        assert delivery=={f.name for f in J.iterdir() if f.is_file() and f.name!="DELIVERY.sha256"}|{"evidence/SHA256SUMS"}
    import mask_edges
    code=mask_edges.source()
    lines=iter((J/"mask_edges.log").read_text().splitlines())
    for flags in cpu.FLAGS:
        token=check.sha(code+" ".join(flags).encode())[:16]
        assert next(lines)==" ".join(["mask",token,*flags])
        assert stats(next(lines))==dict(seams=441,cases=79380,hits=11322,errors=0)
    assert next(lines,None) is None
    print("Pave/Far mask bytes identical in all five libraries. Seam and epoch logs verified.")
    logs("terrain.log","terrain")
    logs("gh_edges.log","glass")
    logs("volatile.log","volatile")
    logs("negative.log","negative")
    for glass in (False,True):
        data={lib:check.sha(cpu.source(lib,glass).encode()) for lib in core.HASHES}
        assert (data["daylight"]==data["clear_dusk"])== (not glass)
        print("host independent source count", "glass" if glass else "terrain",len(set(data.values())),data)
    files()
