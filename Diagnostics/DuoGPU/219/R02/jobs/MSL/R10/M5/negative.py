#!/usr/bin/env python3
"""Small standalone CPU negative controls. Uses tiny grids and keeps fixtures under tmp/."""
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch
import numpy as np
import gp, locate, prepare, selftest as test, verify as v
from copy import deepcopy


def refuse(label, call):
    try:
        call()
    except ValueError as e:
        print("BLOCK",label,str(e).split(":")[-1][:80])
        return
    raise AssertionError("false acceptance "+label)


def main():
    scratch=Path(__file__).resolve().parent/"tmp"
    scratch.mkdir(exist_ok=True)
    test.D=Path(mkdtemp(dir=scratch,prefix="neg-"))
    with patch.object(gp,"SIZES",test.SIZES):
        for name in ("missing","bothmissing","missing_record","partial","extra","dirty","zero"):
            test.case(name,"full",name,2)
        test.case("combined","gp+full","",2)
        test.case("candidate","gp+full","candidate",2)
        test.case("candidate_alias","gp+full","candidate_alias",1)
        report=test.D/"candidate_alias/out/report.json"
        for source in ("gp","full"):
            hit=locate.find(report,"21","B01",xy=[2,1],source=source)
            v.check(hit["hit"]["primitive"]==36,"wrong plane")
        refuse("24-bit",lambda:locate.find(report,"21","B01",primitive=1<<24,winner=5,source="gp"))
        reg=v.read_json(report)["plan"]["gp_registry"]
        import registry
        for k,val in (("m1_sha","0"*64),("target_arm","F"),("candidate_gp_sha",reg["baseline_gp_sha"])):
            refuse(k,lambda:registry.validate(dict(reg,**{k:val})))
        for period,sid,lib in ((2,32,2),(2,35,3),(3,46,2),(3,49,5),(3,46,1),(3,49,4),(2,32,1)):
            p=test.D/f"{sid}-{lib}.gp219"
            hdr=f"GP219v1 3 2 1 {sid} {period} 0 {lib} {test.HASHES[str(lib)]['M5-ID']} 1111111111111111 0 0 CPU\n"
            a=np.zeros((2,3,2),"<u4")
            a[...,0]=0xe0000000
            p.write_bytes(hdr.encode()+test.wire(a))
            rec=dict(common=dict(weather=0,visibility=0,nocturnal_loaded=True,quality=1,period=period,input=[3,2],
                          resources="1"*16),frames={str(sid):dict(library=lib,serial=1,camera=dict(t=0))},
                     arm="GP",run="CPU",library_sha256=test.HASHES[str(lib)]["M5-ID"])
            refuse("absent weather",lambda:gp.load_gp(p,str(sid),None))
            if lib==(1 if period==2 else 4):
                gp.load_gp(p,str(sid),rec)
            else:
                refuse(p.name,lambda:gp.load_gp(p,str(sid),rec))
        v.check(gp.library_for(1,1,1)==2 and all(gp.library_for(i,2,0)==1 for i in range(4)),"q2/weather")
        test.east_fixture()
        root=test.D/"east"
        control=v.read_json(root/"plan.json")
        for key in ("library","camera","published","missing"):
            plan=deepcopy(control)
            frames=plan["B"][0]["record"]["frames"]
            f=frames["GP-East/frame-0570"]
            if key=="library": f[key]=2
            if key=="camera": f[key]["x"]+=1
            if key=="published": f[key]["as"]="stale"
            if key=="missing": del frames["GP-East/frame-0570"]
            refuse("east "+key,lambda:v.inventory(plan,root))
        plain=prepare.entry(root/"A01","nora",v.NORA,"color")
        v.check(len(plain["pinned"])==5,"unrequested GP-East")
        print("OK wrong routes, registration, east drift, missing records/files, identical RGB with ID 35→36")


if __name__=="__main__":
    main()
