#!/usr/bin/env python3
"""Tiny local CPU fixtures. Keep each test batch; no device, builds or clock."""
import json
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch as mock
import patch
import registry
import hashlib
import struct
import zlib
import sys

import numpy as np
from PIL import Image

import gp
import locate
import prepare
import verify as v

HERE = Path(__file__).resolve().parent
HASHES = v.read_json(HERE/"fingerprints.json")
SIZES = {1:(3,2), 2:(6,4)}
D = None


def require(ok, why):
    if not ok:
        raise ValueError(why)


def wire(words):
    raw = words.tobytes()
    return raw + struct.pack("<I",zlib.crc32(raw))


def fixture(name, mode, change="", raw=False):
    # Allocate the survey shot and run IDs before writing any synthetic arrays.
    shot, run_ids = "21", ["A01","A02","A03","A04","A05","B01"]
    root = D/name
    root.mkdir()
    plan = dict(series="selected", shots=[shot], plane=mode, action="cross", A=[], B=[])
    for label in run_ids:
        d = root/label
        d.mkdir()
        b = label[0]=="B"
        pixels_rgba = np.full((4,6,4), [10,20,30,255], np.uint8)
        if label=="A05" and change in ("noise","new","tuple"):
            pixels_rgba[3,5,:2] = (250,50)
        if b and change == "new":
            pixels_rgba[3,5,2] += 1
        if b and change == "tuple":
            pixels_rgba[3,5,0] = 250
        if b and change == "alpha":
            pixels_rgba[0,5,3] = 0
        if b and change == "size":
            pixels_rgba = pixels_rgba[:2]
        if not (change=="missing" and b or change=="bothmissing"):
            Image.fromarray(pixels_rgba).save(d/(shot+".png"))
        arm = "GP" if "gp" in mode else ("G" if b else "A")
        sha = "a"*64 if not b else "b"*64
        if change in ("candidate","candidate_alias"):
            source,row=next((k,r) for k,r in patch.frozen("sources.json")["variants"].items()
                            if r["arm"]=="G" and r["library"]==3)
            from r4_controls import toy_receipt
            from grade_pin import LIBS
            hashes={LIBS[v["library"]-1]:v["M5-ID"] for v in patch.frozen("sources.json")["variants"].values()
                    if v["arm"]=="G"}
            text=json.dumps(toy_receipt(hashes))
            plan["gp_registry"]=dict(library=3,target_arm="G",payload="M5-ID",source_sha=source,
                baseline_gp_sha=HASHES["3"]["M5-ID"],candidate_gp_sha=row["M5-ID"],m1_sha=hashlib.sha256(text.encode()).hexdigest(),m1_text=text,
                baseline_package="1"*64,candidate_package="2"*64)
        if "gp" in mode and not (change=="gp_missing" and b):
            kind = "G1" if change in ("classic", "event") else "M5-ID"
            sha = plan["gp_registry"]["candidate_gp_sha"] if b and "gp_registry" in plan else HASHES["3"][kind]
            header = f"GP219v1 3 2 1 21 1 16.80000 3 {sha} 1111111111111111 0 0 {label}\n"
            words = np.zeros((2,3,2), "<u4")
            if kind == "G1":
                words[...,0] = 0xd0000000
                if b and change == "event":
                    words[1,2,0] |= 49 | (1<<8)
            else:
                words[...,0] = 0xe5000023
                words[...,1] = 0x40c00000
                if b and change in ("alias","candidate_alias"):
                    words[1,2,0] += 1
                if b and change == "overflow":
                    words[1,2,0] = 0xe7000000
                if b and change == "nan":
                    words[1,2,1] = 0x7fc00000
                if b and change == "badsha":
                    header = header.replace(sha,"0"*64)
                if b and change == "wrong_id":
                    header = header.replace(" 21 ", " 22 ")
            data = header.encode()+wire(words)
            if b and change=="crc":
                data=data[:-1]+bytes([data[-1]^1])
            (d/(shot+".gp219")).write_bytes(data[:-1] if b and change=="truncated" else data)
        if "full" in mode:
            a = np.zeros((2,3,9), "<u4")
            a[...,0:6] = [0xb5000000,5,22,35,37,0x40c00000]
            a[...,7] = 0x3f800000
            if b and change in v.FULL:
                a[1,2,v.FULL.index(change)] += 1
            if b and change=="candidate_alias":
                a[1,2,3]+=1
            if b and change=="dirty":
                a[1,2,1]=0
            if b and change=="zero":
                a[1,2,7]=0
            if b and change == "blank":
                a.fill(0)
            if label=="A02" and change=="aa_hit":
                a[1,2,3] += 1
            np.save(d/(shot+".hit.npy"),a)
        common = dict(build=219, package="1"*64, device="CPU-fixture",os="synthetic",
                      quality=1,scene="synthetic",weather=0,visibility=0,rt=1,fx=1,aircraft="Arc07",
                      replay="cpu-test",resources="1"*16,input=[3,2],output=[6,4],period=1)
        frame = dict(frame=504,camera="fixed",snapshot="rev7",published=dict.fromkeys(v.EFFECTS,"rev7"))
        if "gp" not in mode:
            frame.update(library=3,serial=1,library_sha256=sha,resources=common["resources"],
                         camera=dict(x=1,y=2,z=3,yaw=1,pitch=2,bank=3,t=16.8))
        if "gp" in mode:
            frame.update(library=3,serial=1,library_sha256=sha,resources=common["resources"],
                         camera=dict(x=1,y=2,z=3,yaw=1,pitch=2,bank=3,t=16.8))
            if b and "gp_registry" in plan:
                common["package"]="2"*64
        if b and change=="extra":
            frame["published"]["indirect"]="rev5"
        if b and change=="partial":
            del frame["published"]
        if b and change in v.EFFECTS:
            frame["published"][change]="rev6"
        if b and change == "period":
            common["period"]=0
        if b and change == "camera":
            frame["camera"]="moved"
        if b and change == "newer":
            frame.update(snapshot="rev8", published=dict.fromkeys(v.EFFECTS,"rev8"))
        if label=="A04" and change=="mixed":
            sha = "4"*64
        record = dict(run=label, arm=arm, requested=arm, library_sha256=sha, common=common,
                      frames={shot:frame}, files={f.name:v.digest(f) for f in d.iterdir()})
        row = {"dir":label}
        if not raw and not (b and change=="missing_record"):
            row["record"]=record
            v.save(d/"m5.json",record)
        plan[label[0]].append(row)
    if change=="duplicate":
        plan["A"][4]=plan["A"][0]
    if change=="four":
        plan["A"].pop()
    if change=="no_b":
        plan["B"]=[]
    if change=="nora_subset":
        plan.update(series="nora",shots=["Nora-01"])
    if change=="floor":
        plan.update(action="floor",B=[])
    v.save(root/"plan.json", plan)
    return root


def case(name, mode, change, target, raw=False):
    d = fixture(name, mode, change, raw)
    code = v.main([str(d/"plan.json"), str(d/"out")])
    r = v.read_json(d/"out/report.json")
    require((code,r["status"]) == (target, {0:"EXACT_LISTED_PLANES",1:"ROLLBACK_A",2:"REVIEW_REQUIRED",3:"INVALID"}[
        3 if target==2 and name not in ("noise","classic","raw","id_only","color_only","combined","candidate","exact","floor") else target]),
        (name,code,r.get("error"),r.get("review")))
    if r["status"]=="INVALID":
        return
    s = r["shots"]["21"]
    require(len(s["floor"]["pairs"])==10,"incomplete floor")
    if change=="floor":
        require(not s["cross"],"floor contaminated")
        return
    c = s["cross"][0]
    require(len(c["pairs"])==5,"incomplete A/B")
    if change in ("new","tuple","noise"):
        require(s["floor"]["peak"]==240 and s["floor"]["pixels"]==1,"noise missing")
    if change=="new":
        require(c["outside"]["peak"]==1 and c["outside"]["channel"]=="B"
                and c["first_novel"]==[5,3],"cross-channel threshold leak")
    if change=="tuple":
        require(c["outside"]["pixels"]==0 and c["novel"]==1,"unseen tuple")
    if change=="alpha":
        require(c["outside"]["peak"]==255 and c["first_novel"]==[5,0],"alpha ignored")
    if change in ("alias","candidate_alias"):
        row=s[".gp219"]["pairs"][10]
        require(c["changed_any"]==0 and row["pixels"]==1 and row["x"]==2 and row["y"]==1
                and row["left_hit"]["primitive"]==35 and row["right_hit"]["primitive"]==36
                and row["approx_output_center"]==[5,3],"same RGB alias not localized")
    if change in v.FULL:
        row=s[".hit.npy"]["pairs"][10]
        require(row["fields"]=={change:1} and c["changed_any"]==0,"lost field")


def east_fixture():
    root = D/"east"
    root.mkdir()
    plan = dict(series="nora-east",shots=v.NORA,plane="gp",action="cross",A=[],B=[])
    sha = HASHES["3"]["M5-ID"]
    for label in ("A01","A02","A03","A04","A05","B01"):
        d = root/label
        (d/"GP-East").mkdir(parents=True)
        tags = np.zeros((2,3,2),"<u4")
        tags[...,0] = 0xe0000000
        frames = {}
        def sidecar(shot, tick, sid):
            frames[shot]=dict(frame=tick,serial=tick+61,library=3,library_sha256=sha,resources="1"*16,
                camera=dict(t=tick/30,x=1,y=2,z=3,yaw=4,pitch=5,bank=6,cx=7,cy=8,cz=9,gear=0,planar=1),
                snapshot="rev"+str(tick),published=dict.fromkeys(v.EFFECTS,"rev"+str(tick)))
            serial = tick+61
            a = tags.copy()
            if label=="B01" and serial==579:
                a[1,1,0]=0xe5000001
                a[1,1,1]=0x40c00001
            h = f"GP219v1 3 2 {serial} {sid} 1 {tick/30:.5f} 3 {sha} 1111111111111111 1 0 {label}\n"
            (d/(shot+".gp219")).write_bytes(h.encode()+wire(a))
        for i,shot in enumerate(v.NORA):
            Image.fromarray(np.full((4,6,4),255,np.uint8)).save(d/(shot+".png"))
            sidecar(shot,gp.TICKS[i],i+1)
        for name in v.EAST:
            sidecar(name,int(name[-4:])-61,4)
        common = dict(build=219,package="1"*64,device="CPU",os="fixture",quality=1,scene="Nora",
            weather=0,visibility=0,rt=1,fx=1,aircraft="Arc07",replay="fixture",resources="1"*16,input=[3,2],output=[6,4],period=1)
        record = dict(run=label,arm="GP",requested="GP",library_sha256=sha,common=common,
            frames=frames,files={str(p.relative_to(d)):v.digest(p) for p in d.rglob("*") if p.is_file()})
        plan[label[0]].append(dict(dir=label,record=record))
    v.save(root/"plan.json",plan)
    require(v.main([str(root/"plan.json"),str(root/"out")])==1, "missed east window")
    report = v.read_json(root/"out/report.json")
    require(report["reject"]==["GP-East/frame-0579 hit/visibility changed"]
            and len(report["east_raw_only"])==29, "east wrong frame")
    # All six runs missing the *same* optional directory must fail when explicitly requested.
    missing = D/"east-bothmissing"
    missing.mkdir()
    for label in ("A01","A02","A03","A04","A05","B01"):
        (missing/label).mkdir()
    v.save(missing/"plan.json",plan)
    require(v.main([str(missing/"plan.json"),str(missing/"out")])==2 and
            "missing GP-East" in v.read_json(missing/"out/report.json")["error"],
            "missing east window accepted")


def main():
    global D
    (HERE/"tmp").mkdir(exist_ok=True)
    D = Path(mkdtemp(prefix="cpu-",dir=HERE/"tmp"))
    print("Synthetic fixtures", D)
    require(len(v.EAST)==29 and "GP-East/frame-0565" not in v.EAST,"wrong east count")
    with mock.object(gp,"SIZES",SIZES):
        east_fixture()
        case("exact","full","",2)
        case("floor","full","floor",2)
        case("raw","color","",2,True)
        case("color_only","color","",2)
        case("noise","full","noise",2)
        for key in ("tuple","new","alpha","aa_hit",*v.FULL):
            case("diff_"+key,"full",key,1)
        for key in ("missing","bothmissing","size","mixed","period","camera","newer","duplicate",
                    "four","no_b","blank","nora_subset",*v.EFFECTS):
            case("invalid_"+key,"full",key,2)
        case("combined","gp+full","",2)
        case("candidate","gp+full","candidate",2)
        case("candidate_alias","gp+full","candidate_alias",1)
        for key in ("dirty","zero","extra","partial","missing_record"):
            case(key,"full",key,2)
        case("contradictory","gp+full","classic",2)
        case("classic","gp","classic",2)
        case("id_only","gp","",2)
        case("event","gp","event",1)
        case("alias","gp","alias",1)
        match=locate.find(D/"alias/out/report.json","21","B01",primitive=36,winner=5)
        require(match["pixels"]==1 and match["bbox_xyxy"]==[2,1,2,1],"GP reverse lookup")
        require(locate.find(D/"alias/out/report.json","21","A01",xy=[2,1])["hit"]["primitive"]==35,
                "GP coordinate query")
        try:
            locate.find(D/"classic/out/report.json","21","A01",primitive=36,winner=5)
        except ValueError as e:
            require("no primitive" in str(e),"wrong missing-ID guard")
        else:
            raise ValueError("using G1 classification as primitive ID")
        for key in ("crc","truncated","overflow","badsha","nan","wrong_id","gp_missing"):
            case("invalid_"+key,"gp",key,2)
        d=D/"exact"
        with mock.object(sys, "argv",["prepare.py","--shots","21","--plane","full","--a",
                *(str(d/f"A{i:02d}") for i in range(1,6)),"--b",str(d/"B01"),"--out",str(d/"prepared.json")]):
            prepare.main()
        require(v.main([str(d/"prepared.json"),str(d/"prepared")])==2,"CLI preparation mismatch")
    print("OK", len(list(D.glob("*/plan.json"))), "cases plus prepare/verify CLI")


if __name__=="__main__":
    main()
