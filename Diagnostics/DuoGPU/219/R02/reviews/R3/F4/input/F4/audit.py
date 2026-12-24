"""Reject incomplete, stale or unclassified R3 results. Offline, read-only."""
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
    review=core.D/"reviews/R2/F4"
    artifacts=manifest(E,"SHA256SUMS")
    assert artifacts=={str(p.relative_to(E)) for p in E.rglob("*") if p.is_file()}-{"SHA256SUMS"}
    assert len(artifacts)==129
    asserts={"input.sha256":"680ad60a3cf9f3941e357e92d83e556f8e8da5d5c9d9f2767203a841a2cdfc61",
             "decision.md":"2379e09636218ca13e7810186fc3d421d124ea0b45d5599d7de147f0a7289a3b"}
    for name,expected in asserts.items():
        assert check.sha((review/name).read_bytes())==expected
    for role,expected in (("NF4","fd1adc0b42bf15c0bf38fe63a42e27e7cb1f89e58e17ba162c13e760ad26ec85"),
                          ("JF4","7df79c1cfb550c0c6df89b11497e2cb574dd9cfd3c4ad8cec2c64deab8775c92")):
        assert check.sha((core.D/"jobs/F4/R2"/role/"report.md").read_bytes())==expected
    assert len(manifest(review/"input","../input.sha256"))==102
    with (J/"impact.csv").open() as f:
        rows=list(csv.DictReader(f))
        assert len(rows)==len({r["change_id"] for r in rows}) and all(all(r.values()) for r in rows)
    findings=json.loads((E/"M1.json").read_text())
    assert len(findings)==18
    for key,items in findings.items():
        assert not [i for i in items if i["level"]=="FAIL" or (i["level"]=="WARN" and i["cat"]!="采样")]
        assert sum(i["cat"]=="链" for i in items)==3
        print(key,"sampling warnings",sum(i["level"]=="WARN" for i in items))
    lock=json.loads((E/"gh/fingerprints.json").read_text())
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
    print("PASS 90 whole libraries and 10 private blocks regenerated from A1")


def stats(line):
    return {k:int(v) for k,v in re.findall(r"(\w+)=(\d+)",line)}


def logs(name,kind):
    lines=iter((J/name).read_text().splitlines())
    failures=Counter()
    for lib in core.HASHES:
        if kind=="negative":
            import negative
            with override.multiple(cpu.patch,**{k:getattr(negative,k) for k in ("_zero","_life","_shore","_city")}):
                code=("#define NEGATIVE 1\n"+cpu.source(lib,False)).encode()
        else:
            code=cpu.source(lib,kind=="glass").encode()
        for flags in cpu.FLAGS:
            token=check.sha(code+" ".join(flags).encode())[:16]
            assert next(lines)==" ".join([lib,kind,token,*flags])
            if kind=="glass":
                assert "cells 512/511, rejected 511" in next(lines)
                counts=stats(next(lines))
                assert counts["cases"]==counts["threeD"]==38362
                assert counts["steep"]==4536 and counts["rectangularOr2"]==130 and counts["waterBypass"]==5914
                assert not any(stats(next(lines)).values())
                continue
            row=next(lines)
            while row.startswith("first "):
                row=next(lines)
            assert stats(row)["cases"]==7593
            total=0
            for tag in ("Split","F4","Shore","Life","Sand","City","Runway","Fine"):
                line=next(lines)
                assert line.startswith(tag+" ")
                result=stats(line)
                count=sum(result[k] for k in ("slope","hills","night","UV"))
                if kind=="terrain" and tag!="Fine":
                    assert count==0,(tag,lib,flags)
                total+=count
                failures[tag]+=count
            tail=stats(next(lines))
            if kind=="terrain":
                assert tail["splitErr"]==tail["sandDirect"]==tail["cityDirect"]==0
            if lib in ("night","nocturnal"):
                assert tail["bypassNight"]==7593 and tail["reachable"]==tail["exits"]==tail["onErr"]==0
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
                "negative.py","fixture.cpp","terrain.cpp","gh_edges.cpp","audit.py","evidence/SHA256SUMS"}<=main
        manifest(J,"DELIVERY.sha256")
    logs("terrain.log","terrain")
    logs("gh_edges.log","glass")
    logs("negative.log","negative")
    files()
