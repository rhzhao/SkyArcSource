"""Check 217 Nora photo, A/A repeat and dark *telemetry*, never image data.
Use python3 -B check_nora.py <normal-dir> <repeat-dir> <dark-dir>.
A common, intact fleet control is required on all three arms. No timing claim.
"""
import csv
import json
from pathlib import Path
import sys
from port import SHADERS, KEEP, need

ROUTE="943d680d2219c490c5b7c676eb4c02e46d6ffd04e6349721788a2f50d0d697a2"
PHOTOS={150:"01",264:"02",429:"03",504:"04"}
CONTROL={k+".metal":v for k,v in {**SHADERS,**KEEP}.items()}

def check(runs):
    need(len(runs)==3,"expected normal, repeat, dark")
    meta = []
    for (m,rs,clears),mode in zip(runs,("photo","photo","dark")):
        key,period,q,actual,tag = m["spec"].split(":")
        need(actual==mode and period in ("1","0") and q in ("1","2"),"unexpected run")
        need(m["route"]==ROUTE and m["libs"]==CONTROL, "not frozen stock 217 and route")
        need([int(r["frame"]) for r in rs]==list(range(-60,630)), "not a complete run")
        need(clears==(690 if mode=="dark" else 0), "bad mirror clear count")
        lib = "hardware" if q=="2" else "clear_dusk" if period=="1" else "daylight"
        for i,r in enumerate(rs):
            need((int(r["serial"]),r["lib"],r["period"],r["quality"],r["gear"])==(i+1,lib,period,q,"0"), "slot")
            need(r["proof"]=="0" and int(r["skip"])==int(mode=="dark"), "unexpected SEA")
            if mode=="dark": need(r["planar"]=="0","dark still drew mirror")
        meta.append((key,period,q,m["exe"]))
    need(len(set(meta))==1,"mixed inputs")
    result = []
    for a,b,c in zip(*(item[1] for item in runs)):
        for field in "serial id frame t x y z cx cy cz speed agl bank throttle gear lib quality period".split():
            need(a[field]==b[field]==c[field], "pose mismatch "+field)
        need(a["planar"]==b["planar"],"A/A planar mismatch")
        frame=int(a["frame"])
        if frame in PHOTOS:
            need(a["id"]==PHOTOS[frame],"wrong marker")
            result.append((a["id"],frame,a["serial"],a["planar"],tuple(x["pending"] for x in (a,b,c)),tuple(x["heat"] for x in (a,b,c))))
    return result

def load(path):
    p=Path(path)
    need((p/"ok").is_file(), "incomplete")
    with (p/"raw.csv").open() as f: rows=list(csv.DictReader(f))
    return json.loads((p/"run.json").read_text()),rows,(p/"log").read_text().count("211 clear elided mirror")

def synthetic():
    test=[]
    for mode in ("photo","photo","dark"):
        meta=dict(spec="A:1:2:"+mode+":fixture",route=ROUTE,exe="fixture",libs=dict(CONTROL))
        rows=[]
        for i in range(-60,630):
            row=dict.fromkeys("x y z cx cy cz speed agl bank throttle gear pending heat proof".split(),"0")
            row.update(frame=str(i),t=str(i/30),serial=str(i+61),id=PHOTOS.get(i,"01"),lib="hardware",period="1",quality="2",
                       skip=str(int(mode=="dark")),planar=str(int(mode!="dark")))
            rows.append(row)
        test.append((meta,rows,690 if mode=="dark" else 0))
    need(len(check(test))==4,"synthetic")
    for o,k,v in [(test[0][0],"route","fit2"),(test[1][1][211],"cx","5"),(test[2][1][211],"skip","0"),
                  (test[0][0]["libs"],"hardware.metal","216"),(test[0][1][565],"proof","1")]:
        old=o[k]
        o[k]=v
        try: check(test)
        except ValueError: pass
        else: raise AssertionError("negative case accepted")
        o[k]=old
    print("synthetic only: matched + five corruptions rejected")

if __name__=="__main__":
    if sys.argv[1:]==["--selftest"]: synthetic()
    else:
        need(len(set(Path(x).resolve() for x in sys.argv[1:]))==3,"three distinct directories required")
        for row in check([load(x) for x in sys.argv[1:]]): print(row)
