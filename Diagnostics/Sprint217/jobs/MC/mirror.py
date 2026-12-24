"""Read-only CPU diagnostics, no screenshots. Distinguish encoding from visual necessity."""
import csv
import json
import math
import sys
import statistics as st
from port import C,D,SHADERS,need,sha

def rows(p):
    with p.open() as f:
        return list(csv.DictReader(f))

def median(values):
    return round(st.median(values),5) if values else None

def stages(p):
    result = {}
    for r in rows(p/"stages.csv"):
        k = r["repeat"],r["id"],r["stage"]
        need(k not in result,"duplicate stage")
        result[k] = r
    return result

def summarize(name,raw,s,labels):
    for n in labels:
        group = [r for r in raw if r["id"]==n]
        need(group, name+" "+n)
        runs = [s.get((r["serial"],n,"Planar reflection")) for r in group]
        if "planar" in group[0] and s:
            need(all(bool(x)==(r["planar"]=="1") for r,x in zip(group,runs)), "stage / pass mismatch")
        observed = sum(int(r["planar"]) for r in group) if "planar" in group[0] else sum(bool(x) for x in runs)
        vs = [float(x["v_ms"]) for x in runs if x]
        fs = [float(x["f_ms"]) for x in runs if x]
        main = [float(s[(r["serial"],n,"Survey and flight")]["f_ms"]) for r in group] if s else []
        skip = sum(int(r["skip"]) for r in group) if "skip" in group[0] else None
        points = [r["serial"] for r in group if r.get("shot")=="1"]
        print(name,n,len(group),observed,skip,median(vs),median(fs),median(main),",".join(points) or "-")

def checked():
    p = D/"run/Checked-stages-2-base"
    run = json.loads((p/"inputs.json").read_text())
    need((run["left_sea"],run["right_sea"])==(0,1),"SEA")
    raw = rows(p/"raw.csv")
    need(all((r["lib"],r["quality"],r["weather"],r["vis"])==("hardware","2","0","0") for r in raw),"ledger drift")
    s = stages(p)
    for arm in "AB":
        summarize("216q2-"+arm,[r for r in raw if r["arm"]==arm],s,"27 20 21 28 13 06 07 14 09 10 23 24".split())

def nora(name):
    path = D/"phone217"/name
    manifest = json.loads((path/"run.json").read_text())
    need(manifest["build"]==217 and (path/"metrics.json").is_file(),"need validated 217 log")
    p=path/"data"
    telemetry = rows(p/"nora.csv")
    frames = rows(p/"flight.csv")
    need(len(telemetry)==len(frames),"length")
    ledger = set()
    for i,(r,f) in enumerate(zip(telemetry,frames),1):
        need(str(i)==r["serial"] and (r["id"],r["t"])==(f["id"],f["t"]),"row mismatch")
        need(f["status"]=="4" and f["interrupted"]=="0" and int(f["period"])==manifest["period"],"interrupted")
        ledger.add(tuple([r["aircraft"]]+[f[k] for k in "period quality rt fx w h out_w out_h weather".split()]))
    need(len(ledger)==1,"changing configuration")
    print("#",name,"aircraft period q RT FX w h out_w out_h weather",*next(iter(ledger)))
    s=stages(p) if manifest["mode"]=="nora-stages" else {}
    summarize(name,[r for r in telemetry if float(r["t"])>=0],s,"01 02 03 04".split())

def edge_case():
    h=(C/"hardware.metal").read_text()
    need(sha(h)==SHADERS["hardware"],"wrong fleet")
    need("metal::float2(0.0005, 0.0018 + (0.0017 * _e62))" in h and h.count("reflected.sample(repeat_samp, lookup")==3,"water offsets")
    u=.998
    smudge=.0018+.0017*.5
    for height in (1004,480):
        def footprint(y):
            first=math.floor(y*height-.5)
            return first%height,(first+1)%height
        print("# linear repeat taps, height",height,"center,+,-",*(footprint(x) for x in (u,u+smudge,u-smudge)))
    # Alpha-only change, the center and both taps initially see sky.
    # Set both texture rows contributing to the positive tap to opaque for q2.
    for tag,center,plus,minus in [("sky",0,0,0),("wrapped_occluder",0,1,0),("clear_dark",1,1,1)]:
        alpha=center*.39+.61*(plus+minus)*.5
        print("#",tag,"blocked=",alpha,"direct multiplier=",1-alpha)

if __name__=="__main__":
    print("# series id count planar skip planar_v_med_ms planar_f_med_ms main_f_med_ms shot_serial")
    checked()
    for name in sys.argv[1:] or ("mac-p1","mac-r1","mac-s1"):
        nora(name)
    edge_case()
