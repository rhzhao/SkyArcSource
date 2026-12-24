"""R9 isolated leave-out experiment on hash-locked GP219-R2 exports. No score, seal or replay."""
import csv,io,math,struct,zlib
from collections import Counter
from itertools import combinations
from pathlib import Path
import sys

import build_index as bi
from frozen_inputs import D,Archive,parse,sha
import gi_protocol as wire
from night_sources import startup,constraints,lab_loads
from selection import visibility
from verify import check,save,unique


def predict(bits,w,h,fx):
    # Deliberately no period, weather, library, selection, timestamp or lab argument.
    check(wire.numbers(bits,192),"missing or malformed Globals")
    g=struct.unpack("<192f",struct.pack("<192I",*bits))
    check(all(math.isfinite(v) for v in g) and g[112:114]==(w,h) and g[103]<=.5 and
          g[150]>=-5. and g[119]==g[182]==0,"nonfinite, size or camera mode")
    check(tuple(bits[88:92]) in wire.SUN_BITS,"unknown sun encoding")
    p=wire.SUN_BITS.index(tuple(bits[88:92]))
    check(bits[168]==bits[87]==0 and bits[172]==bits[173]==0x3f800000 and
          bits[177]==(0x3f800000 if p==2 else 0) and bits[183]==(0x41b80000 if p==2 else 0),
          "unsupported climate or sun flags")
    vis=wire.observed_visibility(bits)
    qs=[q for q,size in wire.SIZES.items() if size==(w,h) and fx==str(int(q==1))]
    check(len(qs)==1,"ambiguous size or FX")
    q=qs[0]
    result=dict(period=p,quality=q,weather=0,visibility=vis)
    if not (p==3 and q==1):
        day=q==1 and p in (0,1)
        clear=day and p==1 and vis==0
        main=3 if clear else 2 if day else 1
        result.update(library=main,town=main,selection=[day,clear,False,False])
    return result


def header(blob,cmd):
    i=blob.index(b"\n",0,512)
    tag,w,h,serial,sid,p,t,lib,hsh,res,nora,cold,run=blob[:i].decode("ascii").split()
    w,h=int(w),int(h)
    payload=memoryview(blob)[i+1:-4]
    check(tag=="GP219v1" and (w,h) in wire.SIZES.values() and len(payload)==w*h*8
          and nora in ("0","1") and math.isfinite(float(t)),"wire shape")
    crc=zlib.crc32(payload)
    check(type(cmd["payload_crc32"]) is int and crc==cmd["payload_crc32"] and
          blob[-4:]==struct.pack("<I",crc),"payload CRC")
    check(cold=="0" and cmd["cold"] is False,"cold")
    check(cmd["schema"]=="GP219-R2" and cmd["same_command"] is True,"same command missing")
    return dict(w=w,h=h,serial=int(serial),shot=int(sid),period=int(p),t=t,library=int(lib),
                library_sha256=hsh,resources=res,nora=int(nora),run=run)


def tab(raw):
    reader=csv.DictReader(io.StringIO(raw.decode("utf8")))
    check(len(reader.fieldnames)==len(set(reader.fieldnames)),"duplicate CSV column")
    rows=list(reader)
    check(all(None not in r and None not in r.values() for r in rows),"short CSV")
    return rows


def observations(values,derived):
    pairs=[]
    for field,sources in values.items():
        items=list(sources.items())
        if field in derived:
            items.append(("conditional",derived[field]))
        for (a,x),(b,y) in combinations(items,2):
            if x is not None and y is not None and (type(x)!=type(y) or x!=y):
                pairs.append([field,a,b])
    return pairs


def inspect(b,package,r):
    root=D/f"frames/b{b}/images"/r["label"]
    check(root.resolve()==root and root.is_relative_to(D/f"frames/b{b}/images"),"unsafe root")
    meta=parse(bi.read(root/"run.json",r["run_sha256"]))
    check(meta["build"]==b and meta["lock"]==package["manifest"] and
          all(meta[k]==r[k] for k in ("arm","mode","run","quality","period")),"wrong package or run")
    seal=parse(bi.read(root/"complete.json",r["complete_sha256"]))
    pins=seal["hashes"]
    check(seal["run"]==r["run"] and pins["run.json"]==r["run_sha256"],"wrong seal")
    def get(k):
        return bi.read(root/k,pins[k])
    plane=meta["plane"]
    variant=bi.BUILDS[b][1]
    slots=package["planes"][plane]
    table=wire.family(variant=variant)[0]
    log=get("launch.log").decode()
    nora=r["mode"]=="nora-photos"
    app=parse(get("data/nora219.json")) if nora else None
    if nora:
        check(app["run"]==meta["run"] and int(app["build"])==b and app["mode"]==meta["mode"]
              and app["interrupted"] is False and app["recovery"] is False,"wrong app identity")
    def rows(name):
        raw=get("data/"+name)
        if app:
            check(app["files_crc32"][name]==f"{zlib.crc32(raw):08x}","app CSV CRC")
        return tab(raw)
    flight=rows("flight.csv")
    route=rows("route218.csv")
    trace=rows("nora.csv") if nora else []
    resources=route[0]["resources"]
    check(all(a["resources"]==resources for a in route) and meta.get("resources",resources)==resources,
          "route resources conflict")
    start=startup(log,slots,"GP",resources)
    check(len(flight)==len(route)==(690 if nora else len(meta["ids"])) and
          (not nora or len(trace)==690) and all(a["serial"]==str(i) for i,a in enumerate(route,1)),
          "duplicate, missing or unordered route")
    check(all(f["interrupted"]=="0" and f["rt"]=="1" and f["status"]=="4"
              for f in flight),"invalid flight")
    if nora:
        plan={tick+61:(i,f"Nora-{i:02}") for i,tick in enumerate(wire.SHOTS,1)}
        plan.update({i:(4,f"GP-East/frame-{i:04}") for i in range(550,580) if i!=565})
    else:
        plan={i:(int(s),s) for i,s in enumerate(meta["ids"],1)}
    want={"data/"+name+s for _,name in plan.values() for s in (".gp219",".gp219.json")}
    actual={key for key in pins if key.endswith((".gp219",".gp219.json"))}
    excluded=[]
    if not nora:
        for _,name in plan.values():
            cold="data/warmup/"+name+".gp219"
            if {cold,cold+".json"} & actual:
                check({cold,cold+".json"}<=actual,"incomplete warmup pair")
                cmd=parse(get(cold+".json"))
                check(cmd["cold"] is True and cmd["run"]==r["run"] and cmd["plane"]==plane
                      and cmd["shot"]==int(name),"mixed warmup")
                excluded.append(dict(file=cold,wire_sha256=pins[cold],command_sha256=pins[cold+".json"],
                                     reason="cold receipt, excluded without predicting or reading cold payload"))
                actual.difference_update((cold,cold+".json"))
    check(not (actual-want),"unexpected GP pair or warmup")
    frames=[]
    for serial,(shot,name) in sorted(plan.items()):
        key="data/"+name+".gp219"
        row=dict(serial=serial,shot=shot,file=key,command_sha256=pins.get(key+".json"),
                 wire_sha256=pins.get(key),missing=["runtime_binding","external_consumption"],
                 status="UNAVAILABLE",conflicts=[])
        frames.append(row)
        if not nora:
            row["missing"].append("photo_app")
        row["missing"].extend("run."+k for k in ("resources","library_sha256") if k not in meta)
        try:
            check(key in actual and key+".json" in actual,"missing GP pair")
            cmd=parse(get(key+".json"))
            hdr=header(get(key),cmd)
            state=cmd["inputs"]
            f,a=flight[serial-1],route[serial-1]
            check(wire.numbers([cmd["serial"],cmd["shot"]],2) and
                  (hdr["serial"],hdr["shot"],hdr["nora"])==(serial,shot,int(nora))
                  and cmd["variant"]==variant and cmd["plane"]==plane
                  and all(cmd[k]==hdr[k] for k in ("serial","shot","run","resources","library_sha256"))
                  and hdr["run"]==meta["run"] and hdr["resources"]==resources
                  and hdr["library_sha256"]==meta.get("library_sha256",meta["plane_sha"])
                  and hdr["library_sha256"]==meta["plane_sha"]==table[plane][str(hdr["library"])]
                  and a["resources"]==resources and all(a[k]=="GP" for k in
                      ("arm","requested","actual","library_origin")),"identity or plane conflict")
            check(int(f["id"])==shot and hdr["t"]==f["t"] and (f["w"],f["h"])==
                  (str(hdr["w"]),str(hdr["h"])) and (f["out_w"],f["out_h"])==tuple(map(str,wire.SIZES[2]))
                  and f["status"]=="4" and f["rt"]=="1" and all(f[k]=="0" for k in
                  ("interrupted","low_power","mist_test","full_mirror")),"flight stamp or eligibility")
            if nora:
                tr=trace[serial-1]
                check(tr["serial"]==str(serial) and tr["t"]==hdr["t"] and tr["id"]==f["id"]
                      and tr["shot"]==str(int(name.startswith("Nora"))) and tr["aircraft"]=="Arc07"
                      and abs(float(hdr["t"])-(serial-61)/30.)<.00001,"Nora stamp")
            else:
                check(f["id"]==name and serial==1 and 1<=shot<=56 and
                      (shot-1)//14==hdr["period"],"fixed capture identity")
            wire.epoch(cmd,state)
            wire.globals_check(state,hdr["w"],hdr["h"])
            derived=predict(state["globals"],hdr["w"],hdr["h"],f["fx"])
            values={k:dict(run=meta.get(k),app=(app or {}).get(k),
                    flight=int(f[k]) if k in f else None,command=state.get(k))
                    for k in ("period","quality","weather","visibility")}
            values["visibility"]={s:visibility(obj,csv=s in ("flight","route","trace"))
                for s,obj in (("app",app),("run",meta),("command",state),("flight",f),
                              ("route",a),("trace",tr if nora else None))}
            check(wire.numbers([state[k] for k in ("period","quality","library","town")],4)
                  and type(state["selection"]) is list and len(state["selection"])==4
                  and all(type(v) is bool for v in state["selection"]),"invalid command declarations")
            values["period"]["header"]=hdr["period"]
            values["library"]=dict(header=hdr["library"],route=int(a["library"]),command=state["library"])
            values["town"]=dict(command=state["town"])
            values["selection"]=dict(command=state["selection"])
            values["library_sha256"]=dict(header=hdr["library_sha256"],route=a["library_sha256"])
            values["town_sha256"]=dict(command=cmd["town_sha256"],plane=table[plane].get(str(state["town"])))
            row.update(globals_sha256=sha(struct.pack("<192I",*state["globals"])),
                       sun_bits=state["globals"][88:92],visibility_bits=state["globals"][176],
                       observed=values,conditional=derived,conflicts=observations(values,derived),
                       payload_crc32=cmd["payload_crc32"],lab_seal=cmd["seal"])
            row["missing"].extend(src+"."+k for k,v in values.items() for src,x in v.items() if x is None)
            row["source_loads"]=dict(startup=start,
                  app=lab_loads((app or {}).get("lab"),slots,"GP",resources),
                  command=lab_loads(cmd["lab"],slots,"GP",resources))
            if derived["period"]==3 and derived["quality"]==1:
                row["night"]=constraints(int(a["library"]),state["town"],cmd["town_sha256"],
                     row["source_loads"],slots,qualified=True)
                check(not row["night"]["conflict"] and "mixed" not in row["night"]["possible"],
                      "night conflict or unsupported mixed GPv1")
            wire.check_lab(cmd,dict(plane=plane,resources=resources),hdr["library"],state["town"],table)
            if variant=="GC3":
                wire.installed_content(state,cmd["lab"])
            check(app is None or wire.fingerprint(app["lab"])==wire.fingerprint(cmd["lab"]),"app lab conflict")
            check(len(start)==5 and wire.summary(cmd["lab"])==next(l for l in log.splitlines() if l.startswith("Duo219 requested=")).split(" rt=[")[0],
                  "launch or lab conflict")
            row["status"]="CONFLICT" if row["conflicts"] else "CONDITIONAL_ONLY"
        except (ValueError,TypeError,KeyError,IndexError,OSError,OverflowError) as exc:
            row["error"]=str(exc)
            if "night" in row:
                row["night"]["real_failure"]=str(exc)
            row.pop("conditional",None)
    return dict(plane=plane,variant=variant,manifest=meta["lock"],resources=dict(route=resources,run=meta.get("resources")),
                five_slots=slots,excluded=excluded,launch_slots=start,extra=sorted(actual-want),absent=sorted(want-actual),
                first_problem=next((x["serial"] for x in frames if x["status"]!="CONDITIONAL_ONLY"),None),
                gp_frames=frames)


def report():
    archive=Archive("R5")
    out=[]
    for b in (220,221):
        pkg=bi.package(b)
        for r in archive.read(f"M5/evidence/strata/{b}.json")["inventory"]:
            record=dict(build=b,package=pkg["package"],**r)
            out.append(record)
            if r["arm"]!="GP" or "complete_sha256" not in r:
                record["unavailable"]="no GP command" if r["arm"]!="GP" else "no complete.json"
                continue
            try:
                record.update(inspect(b,pkg,r))
            except (KeyError,ValueError,IndexError,TypeError,OSError) as exc:
                record["unavailable"]=str(exc)
    frames=[x for r in out for x in r.get("gp_frames",[])]
    check(len(unique(((r["build"],r["run"]),r) for r in out))==186,"run inventory")
    return dict(runs=out,counts=Counter(x["status"] for x in frames),
                unavailable=Counter(r["unavailable"] for r in out if "unavailable" in r),
                night=sum("night" in x for x in frames),admitted=0,observations_imputed=0)


if __name__=="__main__":
    doc=report()
    save(Path(sys.argv[1]),doc)
    print(doc["counts"],doc["unavailable"],doc["night"])
    for r in doc["runs"]:
        if r.get("first_problem"):
            print(r["label"],r["first_problem"],next(f.get("error",f["conflicts"]) for f in r["gp_frames"]
                                                    if f["serial"]==r["first_problem"]))
    check(doc["unavailable"]=={"no GP command":167,"no complete.json":1}
          and doc["counts"]=={"CONDITIONAL_ONLY":546} and doc["night"]==0,
          "unexpected sealed archive inventory or conflict, keep report and stop")
