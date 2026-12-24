"""Read the two archived Build 219 reports and their raw PNG, route and camera provenance."""
from collections import defaultdict
from pathlib import Path
import csv
from hashlib import sha256
import json
import check

TICKS=(150,264,429,504,549)
LOCK={"splitGlass":"680f3c25062461682a01884beb02e8c1cdf8adede0b251c135261ba05c722bf6",
      "glass219":"024f7c7cc02dcceae7c77272301b8c0de49cc7ac58f16d1d33bca1ad2ed4abd0"}


def rows(p):
    with p.open(newline="") as h:
        return list(csv.DictReader(h))


def read(name,arm):
    p=check.D/f"images/b219/{name}.csv"
    assert sha256(p.read_bytes()).hexdigest()==LOCK[name]
    original=rows(p)
    production=json.loads((check.JOB/"fingerprints.json").read_text())["production"]
    data={}
    for r in original:
        if r["arm"]=="A": continue
        period=int(r["period"])
        shot=int(r["image"][5:7])
        k=(period,shot)
        assert k not in data and r["arm"]==arm and r["q"]=="1" and r["a_samples"]=="5"
        ref=[q for q in original if q["arm"]=="A" and q["period"]==r["period"] and q["image"]==r["image"]]
        assert len(ref)==5 and len(set(q["run"] for q in ref))==5
        assert r["base_sha"] in [q["sha256"] for q in ref]
        img=Path(r["path"])
        base=img.parent
        assert sha256(img.read_bytes()).hexdigest()==r["sha256"]
        nora,flight,route=[rows(base/f"{f}.csv") for f in ("nora","flight","route218")]
        assert len(nora)==len(flight)==len(route)==690
        ix=TICKS[shot-1]+60
        f,t,q=flight[ix],nora[ix],route[ix]
        app=json.loads((base/"nora219.json").read_text())
        assert str(app["build"])=="219" and app["run"]==r["run"] and app["lab"]["actual"]==arm
        assert int(t["serial"])==int(q["serial"])==ix+1 and int(t["id"])==shot and t["shot"]=="1"
        assert t["t"]==f["t"] and t["aircraft"]=="Arc07" and int(f["period"])==period
        assert f["quality"]==f["rt"]=="1" and f["interrupted"]=="0" and f["status"]=="4"
        assert q["library"]==str(2+period) and q["requested"]==q["actual"]==q["library_origin"]==q["arm"]==arm
        assert q["library_sha256"]==production["GS" if arm=="GS" else "R1-G"][q["library"]]
        identity=[[row[x] for x in fields.split()] for row,fields in (
            (t,"cx cy cz gear shot throttle aircraft"),(f,"period scene t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather"),
            (q,"library resources planar"))]
        data[k]=(r,identity)
    assert set(data)=={(p,i) for p in (0,1) for i in range(1,6)}
    return data


def main():
    gs,g=read("splitGlass","GS"),read("glass219","G")
    for key in sorted(gs):
        r,s=gs[key][0],g[key][0]
        assert gs[key][1]==g[key][1] and r["base_sha"]==s["base_sha"]
        assert r["sha256"]==s["sha256"] and Path(r["path"]).read_bytes()==Path(s["path"]).read_bytes()
        assert all(r[x]==s[x] for x in ("beyond","peak","over8","excess","position"))
        print("R1 G/GS same encoded PNG",key,"beyond",r["beyond"],"peak",r["peak"],"over8",r["over8"],r["sha256"])
    for key,data in (("GS",gs),("R1-G",g)):
        print(key,"beyond by period",[sum(int(r["beyond"]) for (q,i),(r,_) in data.items() if q==p) for p in (0,1)],
              "maximum",max(int(r["peak"]) for r,_ in data.values()),"over8",sum(int(r["over8"]) for r,_ in data.values()))
    print("REJECT BOTH. Reports establish output differences versus five A runs, not the cause or hit equivalence.")


if __name__=="__main__": main()
