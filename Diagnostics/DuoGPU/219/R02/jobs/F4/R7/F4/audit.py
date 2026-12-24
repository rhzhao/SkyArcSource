"""Reject incomplete, stale or unclassified R7 results. Offline, read-only."""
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
    review=core.D/"reviews/R6/F4"
    artifacts=manifest(E,"SHA256SUMS")
    assert artifacts=={str(p.relative_to(E)) for p in E.rglob("*") if p.is_file()}-{"SHA256SUMS"}
    assert len(artifacts)==130
    assert all("RockPair" not in name for name in artifacts)
    for name,expected in (("input.sha256","58a365ed153832dc65c015c7ee0bac5bf0709191e3acc805d993b038dc839836"),
                          ("decision.md","0a0e07fb13ec19f3c5760075b796a1bdd8c36ea7e841e6f0beddff700b44daa5")):
        assert check.sha((review/name).read_bytes())==expected
    for role,expected in (("NF4","6e5cc45e61fbcbf0558c6771f615992eddf2cc45f26a4efa7bef309bcaa41de9"),
                          ("JF4","091e5deb56c866abae6ee4249cf7885141850b2eeb93657662985acc7b613866")):
        assert check.sha((core.D/"jobs/F4/R6"/role/"report.md").read_bytes())==expected
    assert len(manifest(review/"input","../input.sha256"))==164
    prior=review/"input/F4"
    assert "R5 frozen failure" in (prior/"audit.log").read_text()
    for name in ("terrain.log","gh_edges.log","volatile.log","mask_edges.log","lighting.log"):
        assert (J/name).read_bytes()==(prior/name).read_bytes()
    print("R6 five unchanged logs authenticated and CPU input fingerprints matched; no new run claimed")
    assert check.sha((core.D/"baseline/218.sha256").read_bytes())=="82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"
    source=core.D/"baseline/src218"
    hashes=(core.D/"baseline/218.sha256").read_text().splitlines()
    for f in ("graphics/src/apple/frame.rs","graphics/src/apple/scene.rs","graphics/src/world/lighting/period.rs","graphics/src/world/reflection.rs"):
        assert check.sha((source/f).read_bytes())+"  "+f in hashes
    assert check.sha((core.D/"baseline/A1.sha256").read_bytes())=="03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
    for line in (core.D/"baseline/A1.sha256").read_text().splitlines():
        digest,f=line.split()
        src=(check.B/f).read_bytes()
        assert check.sha(src)==digest and check.patch.transform_rock_pair(src.decode(),"off").encode()==src
        if Path(f).stem in core.HASHES:
            for mode in ("split","on"):
                check.reject(check.patch.transform_rock_pair,src.decode(),mode)
    print("A1 seven sources match. RockPair off identical, both active modes rejected in five libraries.")
    check.sealed_identity()
    status=json.loads((E/"status.json").read_text())
    assert status["default"]=="A" and not status["eligible_for_pack"] and status["exclusive"]
    assert set(status["quarantined"])=={"Glass","GlassVolatile"}
    assert "RockPair" in status["retired"]
    assert set(status["offline_only"]+status["quarantined"])==set(check.ARMS)
    assert status["mask_proof_sha256"]==check.sha((J/"mask_edges.log").read_bytes())
    with (J/"impact.csv").open() as f:
        rows=list(csv.DictReader(f))
        assert len(rows)==len({r["change_id"] for r in rows}) and all(all(r.values()) for r in rows)
    findings=json.loads((E/"M1.json").read_text())
    assert len(findings)==18 and set(findings)=={tag+"-"+mode for tag in check.ARMS for mode in ("split","on")}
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
                rel=Path(tag+"-"+mode)/(lib+".metal")
                assert (E/rel).read_text()==out
                old=(prior/"evidence"/rel).read_text()
                assert old.count("// duo219 F4-R6 ")==1
                assert old.replace("// duo219 F4-R6 ","// duo219 F4-R7 ")==out
                assert "f4Pair" not in out and "F4RockData" not in out
    print("PASS only version trailer changed across 90 retained R6 libraries")
    print("PASS 90 whole libraries and 10 private blocks regenerated from A1")


def stats(line):
    return {k:int(v) for k,v in re.findall(r"(\w+)=(\d+)",line)}


def logs(name,kind):
    lines=iter((J/name).read_text().splitlines())
    failures=Counter()
    for lib in core.HASHES:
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
            for tag in ("Split","F4","Pave","Sand","City","Runway"):
                line=next(lines)
                assert line.startswith(tag+" ")
                result=stats(line)
                assert sum(result[k] for k in ("slope","hills","night","UV","increased"))==0
                if tag=="Pave":
                    assert result["reduced"]==412 and result["maxOmit"]==49
            far,night=stats(next(lines)),stats(next(lines))
            counts={"hardware":(611,2427,122),"daylight":(821,0,0),"clear_dusk":(821,0,0),
                    "nocturnal":(0,9708,468),"night":(0,9708,468)}[lib]
            assert far==dict(hills=0,reduced=counts[0],nightDispatch=counts[1])
            assert night==dict(direct=0,directReduced=564,routed=0,routedReduced=counts[2],routedUV=0)
            assert stats(next(lines))==dict(errors=0,sandDirect=0,cityDirect=0,farCombinedUV=0)
    assert next(lines,None) is None
    print(name,"verified. Quarantined deltas",+failures)


def light_logs():
    import lighting
    lines=iter((J/"lighting.log").read_text().splitlines())
    for kind in ("Cloud","Zero"):
        for lib in core.HASHES:
            data=lighting.source(lib,kind)
            for flags in cpu.FLAGS:
                token=check.sha(data+" ".join(flags).encode())[:16]
                assert next(lines)==" ".join([kind,lib,token,*flags])
                route,sun,shadow,work,rt,neg=(stats(next(lines)) for i in range(6))
                for label in ("split","on","split-on"):
                    assert next(lines)==label+" vis=0 light=0 jet=0 rgba=0 uv=0 shape=0"
                periods={"hardware":7,"daylight":2,"clear_dusk":1,"nocturnal":1,"night":1}[lib]
                assert route["total"]==8539*periods
                assert route["total"]==sum(route[k] for k in ("night","far","normal","runway","blend"))
                if lib in ("night","nocturnal"):
                    assert route["night"]==route["total"] and not any(sum(x.values()) for x in (sun,shadow,work,rt,neg))
                    continue
                active=periods-int(lib=="hardware")
                assert route["night"]==8539*int(lib=="hardware")
                assert route["exact"]==active*27 and route["airportFar"]==3*active
                assert route["airportNear"]==active and route["near"]==3*active and route["transition"]==3*active
                assert sun["day"]==8536*int(lib!="clear_dusk") and sun["dusk"]==8536
                assert sun["sunset"]==8536*int(lib=="hardware")
                assert sun["skipped"]==int(kind=="Cloud")*3*sun["sunset"]
                assert sun["saved"]==5*sun["skipped"]
                assert shadow["zero"]+shadow["landingFull"]==shadow["full"]
                assert all(shadow[k]>0 for k in ("single","five","nine","partial","tiny","outside","edge","landingFull"))
                assert rt["dusk"]==neg["forceDusk"]==920 and rt["duskZero"]==170 and rt["tall"]>0
                assert rt["day"]==neg["forceDay"]==920*int(lib!="clear_dusk")
                assert rt["dayZero"]==156*int(lib!="clear_dusk")
                assert neg["tinyChanged"]>0
                assert neg["invalidSign"]==neg["invalidNaN"]==int(kind=="Zero" and flags[0]=="-O0")
                assert all(work[k]>0 for k in ("water","rock","other"))
                if kind=="Cloud":
                    assert not any(work[k] for k in ("detail","district","town","any","compare","closest"))
                    assert not rt["dayAny"]+rt["duskAny"]+rt["dayClosest"]+rt["duskClosest"]
                else:
                    assert all(work[k]>0 for k in ("detail","district","town","any","compare","closest"))
                    assert work["detail"]==shadow["zero"] and work["district"]==work["compare"]
                    assert rt["duskAny"]==279 and rt["duskClosest"]==(51 if lib=="clear_dusk" else 55)
            print("CPU",kind,lib,"3 flags and 3 comparisons matched, total per flag",route["total"])
    assert next(lines,None) is None


def street_log(log):
    import street
    lines=iter(log.splitlines())
    for lib in core.HASHES:
        data=street.source(lib)
        active={"hardware":3,"daylight":2,"clear_dusk":1,"nocturnal":0,"night":0}[lib]
        night=int(lib in ("hardware","nocturnal","night"))
        for i,flags in enumerate(cpu.FLAGS):
            key=check.sha(data+" ".join(flags).encode())[:16]
            assert next(lines)==" ".join(["street",lib,key,*flags])
            assert next(lines)=="wrong 4.94 visibility=3f7ffe8e/3f800000"
            assert next(lines)=="wrong center visibility=3ec7ae14/3f800000"
            assert next(lines)=="bounds interiorRejected=2 seamHeaders=4"
            neutral=stats(next(lines))["neutral"]
            assert neutral==(3356,3344,3338)[i]
            assert stats(next(lines))==dict(samples=5550,reads=33729,records=9873,tagged=960,
                                          skipped=neutral,empty=121,rotated=6861,overlap=364)
            assert stats(next(lines))==dict(low=1,equal=1,high=1,wrongShort=1,wrongCenter=1,
                                          invalid=7 if i==0 else 5,epochs=5,stale=3)
            for name,count,clips,blend,live in (("main",1440,0,480,912),("mirror",1360,80,448,848)):
                line=next(lines)
                assert line.startswith(name+" ")
                assert stats(line)==dict(samples=count*(active+night),clipped=clips*(active+night),
                    night=count*night,runway=80*active,airport=80*active,blends=blend*active,
                    active=live*active,skipped=2*live*active)
            for path in ("direct","main","mirror"):
                for pair in ("A-split","A-on","split-on"):
                    assert next(lines)==path+" "+pair+" contact=0 order=0 normal=0 albedo=0 vis=0 rgba=0 uv=0 route=0"
        print("HOST ONLY",lib,"street 3 flags, 3 pairs and controls matched, active period count",active)
    assert next(lines,None) is None


def check_street():
    log=(J/"street.log").read_text()
    street_log(log)
    # Mutate actual rows in memory. A failing split, missing negative control,
    # read reordering or stale output must not be accepted as a clean audit.
    for before,after in (("main A-split contact=0","main A-split contact=1"),
                         ("wrongShort=1","wrongShort=0"),("order=0","order=1"),
                         ("stale=3","stale=0")):
        assert before in log
        check.reject(street_log,log.replace(before,after,1),err=AssertionError)
    print("PASS reject split delta, missing 4.94 control, altered order and stale output")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    if "--sealed" in sys.argv:
        main=manifest(J,"MAIN.sha256")
        assert {"core.py","glass_patch.py","glass.metal","check.py","patch.py","cpu.py",
                "lighting.py","lighting.cpp","light_stubs.cpp","light_types.cpp","mask_edges.cpp","mask_edges.py","mask_grid.cpp", "lighting.log",
                "street.py","street.cpp","street_table.cpp","street.log",
                "fixture.cpp","terrain.cpp","gh_edges.cpp","audit.py","evidence/SHA256SUMS"}<=main
        delivery=manifest(J,"DELIVERY.sha256")
        assert delivery==main|{"MAIN.sha256","report.md","R6-to-R7.diff"}
        assert delivery=={f.name for f in J.iterdir() if f.is_file() and f.name!="DELIVERY.sha256"}|{"evidence/SHA256SUMS"}
    import mask_edges
    mask_edges.require_clean((J/"mask_edges.log").read_text())
    print("15 mask extracts identical. FMA grids, wrong subcell, half select, seam and epoch logs verified.")
    logs("terrain.log","terrain")
    logs("gh_edges.log","glass")
    logs("volatile.log","volatile")
    light_logs()
    check_street()
    for glass in (False,True):
        data={lib:check.sha(cpu.source(lib,glass).encode()) for lib in core.HASHES}
        assert (data["daylight"]==data["clear_dusk"])==(not glass)
        print("host independent source count", "glass" if glass else "terrain",len(set(data.values())),data)
    files()
