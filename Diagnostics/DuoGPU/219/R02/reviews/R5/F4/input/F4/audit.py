"""Reject incomplete, stale or unclassified R5 results. Offline, read-only."""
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
    review=core.D/"reviews/R4/F4"
    artifacts=manifest(E,"SHA256SUMS")
    assert artifacts=={str(p.relative_to(E)) for p in E.rglob("*") if p.is_file()}-{"SHA256SUMS"}
    assert len(artifacts)==143
    asserts={"input.sha256":"e25db57b7e98ee5693e21d8ebc9880312bc8dc03c00e4b0cab51c5579d12121d",
             "decision.md":"e4153b898d6bf735f09c23f5c3b2a4481fb8d7ae479f0151d9614bfbef620720"}
    for name,expected in asserts.items():
        assert check.sha((review/name).read_bytes())==expected
    for role,expected in (("NF4","98a4585741f2a206413bf2eca0e25fffb06972fa50ea0ecccb982a8751fb780e"),
                          ("JF4","61039776b785507bfa3102cca5a7069c7dcbec18785f217b319504157511fcfd")):
        assert check.sha((core.D/"jobs/F4/R4"/role/"report.md").read_bytes())==expected
    assert len(manifest(review/"input","../input.sha256"))==185
    old=(review/"input/F4/terrain.log").read_text().splitlines()
    assert sum(stats(l)["slope"] for l in old if l.startswith("Shore "))==60
    assert sum(sum(stats(l)[k] for k in ("slope","hills","night")) for l in old if l.startswith("Fine "))==3257
    assert "Blend 118" in cpu.frozen("audit.log")
    print("R4 parent: Shore 60, Fine 3257, R3 Blend 118 all quarantined")
    status=json.loads((E/"status.json").read_text())
    assert status["default"]=="A" and not status["eligible_for_pack"] and status["exclusive"]
    assert set(status["quarantined"])=={"RockPair","Glass","GlassVolatile"}
    assert set(status["offline_only"]+status["quarantined"])==set(check.ARMS)
    assert status["mask_proof_sha256"]==check.sha((J/"mask_edges.log").read_bytes())
    with (J/"impact.csv").open() as f:
        rows=list(csv.DictReader(f))
        assert len(rows)==len({r["change_id"] for r in rows}) and all(all(r.values()) for r in rows)
    findings=json.loads((E/"M1.json").read_text())
    assert len(findings)==20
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
    print("PASS 100 whole libraries and 10 private blocks regenerated from A1")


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


def shore_log():
    import shore
    data=cpu.source("hardware",False,prior=True)
    flags=" ".join(cpu.FLAGS[-1])
    def key(src):
        return check.sha(src.encode()+flags.encode())[:16]
    assert "hardware terrain "+key(data)+" -O2" in cpu.frozen("terrain.log")
    log=(J/"shore.log").read_text()
    results=[]
    for label,gates in (("both",("1395","1536")),("wetOnly",("1395",)),("grainOnly",("1536",)),("neither",())):
        h=label+" "+key(shore.variant(data,gates))+" "+flags
        segment=log.split(h+"\n")[1].split("Shore slope=")
        results.append((segment[0],int(segment[1].split()[0])))
    assert results[0]==results[2] and results[0][1]==12 and "first Shore #7695" in results[0][0]
    assert results[1]==results[3]==("",0)
    raw=shore.variant(data,("1536",))
    for name in ("_e1576.x","_e1576.y","_e1584.x","_e1584.y","_e1645.x","_e1683.x","_e1699.x","_e1769.x","grain_4","_e1536","_e1799.x",None):
        assert "trace-"+(name or "all")+" "+key(shore.traced(raw,name))+" "+flags in log
    assert "trace _e1536 reached=1/1 bits=3e701c00/3e701c00" in log and "trace gravel.x reached=0/0" in log
    assert "trace _e1576.y reached=1/1 bits=3e8cfbef/3e8cfbef" in log
    assert "trace _e1584.y reached=1/1 bits=3e6c7c36/3e6c7c34" in log
    print("Shore #7695 R4 O2 source matched. Both / wet-only / grain-only / neither = 12/0/12/0")


def rock_log():
    import rock_cpu
    lines=iter((J/"rock.log").read_text().splitlines())
    diffs=Counter()
    for lib in core.HASHES:
        code=rock_cpu.source(lib)
        for flags in cpu.FLAGS:
            token=check.sha(code+" ".join(flags).encode())[:16]
            assert next(lines)==" ".join([lib,token,*flags])
            row=next(lines)
            if row.startswith("first pair "): row=next(lines)
            counts=stats(row)
            assert counts["cases"]==28800 and counts["wrongRGB"]==960
            assert counts["cases"]==sum(counts[k] for k in ("eligible","night","airport","ranges"))
            assert counts["removed"]==counts["eligible"]*10
            assert counts["eligible"]=={"hardware":15680,"daylight":19600,"clear_dusk":19600,
                                        "night":0,"nocturnal":0}[lib]
            crags,direct,control,path=(stats(next(lines)) for _ in range(4))
            assert direct["nearFarUV"]==direct["nearPairUV"]==0
            for d in (control,path):
                assert d["normal"]==d["visibility"]==d["orderedUV"]==0
            if flags[0]=="-O0":
                assert not any(sum(d.values()) for d in (crags,direct,control,path))
            elif counts["eligible"]:
                assert path["split"]>0 and path["on"]>0
                diffs[flags[0]+" split"]+=path["split"]
                diffs[flags[0]+" on"]+=path["on"]
            else:
                assert not any(path.values()) and not any(control.values())
    assert next(lines,None) is None
    print("RockPair disabled including split. Host path component deltas",diffs)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    if "--sealed" in sys.argv:
        main=manifest(J,"MAIN.sha256")
        assert {"core.py","glass_patch.py","glass.metal","check.py","patch.py","cpu.py",
                "rock_cpu.py","rock_cpu.cpp","mask_edges.cpp","mask_edges.py","mask_grid.cpp","shore.py",
                "fixture.cpp","terrain.cpp","gh_edges.cpp","audit.py","evidence/SHA256SUMS"}<=main
        delivery=manifest(J,"DELIVERY.sha256")
        assert delivery==main|{"MAIN.sha256","report.md","R4-to-R5.diff"}
        assert delivery=={f.name for f in J.iterdir() if f.is_file() and f.name!="DELIVERY.sha256"}|{"evidence/SHA256SUMS"}
    import mask_edges
    mask_edges.require_clean((J/"mask_edges.log").read_text())
    print("15 mask extracts identical. FMA grids, seam and epoch logs verified.")
    logs("terrain.log","terrain")
    logs("gh_edges.log","glass")
    logs("volatile.log","volatile")
    shore_log()
    rock_log()
    for glass in (False,True):
        data={lib:check.sha(cpu.source(lib,glass).encode()) for lib in core.HASHES}
        assert (data["daylight"]==data["clear_dusk"])==(not glass)
        print("host independent source count", "glass" if glass else "terrain",len(set(data.values())),data)
    files()
