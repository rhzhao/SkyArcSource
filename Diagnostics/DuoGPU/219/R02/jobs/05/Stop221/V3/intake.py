"""Read-only closed-case intake for 221c. Exit 1 = V stopped, 2 = invalid archive.
No launch, device, timeline measurement, image transformation or approval route.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
PIN = "804b5faf129a06acbb61fae14427e492d30968ed1bddac660efa818ffff56ffd"
IM = "images/b221/"
RUN = "frames/b221/images/"
POSE = "t x y z speed mach bank yaw pitch".split()
SETTING = "period quality rt fx w h out_w out_h mist_test full_mirror weather".split()
SHOTS = (211, 325, 490, 565, 610)
CASES = (("fixed01","A","photos"), ("vsFixed","VS","photos"),
         ("vFixed","V","photos"), ("voProof","VO","nora-stages"),
         ("VS01","VS","nora-photos"))


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def sha(path):
    require(path.is_file() and not path.is_symlink(), str(path))
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def document(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def picture_result(a, v, changed, *, vo_zero):
    """Only an observed A/V pair can describe this particular output.
    VO is an independent observation, deliberately absent from image logic.
    """
    del vo_zero
    if not a or not v or changed is None:
        return "MISSING_A_V_PAIR"
    require(all(isinstance(d,str) and len(d)==64 and all(c in "0123456789abcdef" for c in d)
                for d in (a,v)), "invalid image digest")
    require(type(changed) is int and 0<=changed<=2853*2007, "invalid pixel count")
    if changed:
        require(a != v, "reported change against identical image bytes")
        return "CHANGED"
    return "EXACT_THIS_PAIR_ONLY" if a == v else "UNRESOLVED_BYTES"


def bind(root):
    pin = Path(__file__).with_name("inputs.json")
    require(sha(pin)==PIN, "changed input inventory")
    hashes = document(pin)
    for k, expected in hashes.items():
        require(sha(root/k)==expected, k)
    installed = document(root/"device/build-221/receipt.json")
    pkg = document(root/"packages/dev221c/proof/valid.json")
    ev = document(root/IM/"evV1/verify.json")
    lock = installed["attest"]
    require(installed["verified"] is True and installed["tag"]=="dev221c" and
            installed["build"]==pkg["build"]==ev["build"]==221 and
            installed["source"]==pkg["source"]==ev["source"] and
            lock==hashes["packages/dev221c/proof/valid.json"]==ev["lock"], "221c identity")
    require(all(ev["evidence"][k]==hashes[IM+k+".csv"] for k in ("vsFixed","VS01")), "VS references")
    require(ev["stats"]==hashes[IM+"evV1/stats.csv"] and ev["V"]=="not eligible for timing"
            and ev["VO"]=="no winning samples among proposed edges", "receipt scope")
    permits=[]
    for period in (0,1):
        auth=document(root/f"device/v-allowed-221-{period}-1.json")
        require((auth["period"],auth["q"],auth["build"],auth["lock"])==(period,1,221,lock)
                and auth["for_photos_only"] is True, "photo-only boundary")
        for k,digest in auth["evidence"].items():
            if k in hashes:
                require(hashes[k]==digest,k)
        permits.append(auth)
    return lock,ev,permits


def run(root,folder,period,arm,mode,lock,ev,auth):
    base=root/RUN/folder
    plan=document(base/"plan.json")
    done=document(base/"finished.json")["runs"]
    require(plan["sha"]==lock and len(plan["cases"])==len(done)==2,folder)
    ix,=[i for i,c in enumerate(plan["cases"]) if c["period"]==period]
    c=plan["cases"][ix]
    require((c["mode"],c["q"],c["arm"])==(mode,1,arm),folder)
    path=base/f"{ix+1:02}-{arm}-d{period}q1"
    rel=str(path.relative_to(root))
    require(sha(path/"complete.json")==done[ix],rel)
    if arm!="V":
        require(auth["evidence"][rel+"/complete.json"]==done[ix],rel)
    if folder in ("voProof","VS01"):
        require(ev["evidence"][folder+"/"+path.name]==done[ix],rel)
    receipt=document(path/"complete.json")
    hashes=receipt["hashes"]
    for k,value in hashes.items():
        obj=path/k
        require(obj.resolve()==obj and path in obj.parents and sha(obj)==value,rel+"/"+k)
    meta=document(path/"run.json")
    require({"run.json","data/flight.csv","data/route218.csv"}<=set(hashes),rel)
    require((meta["arm"],meta["mode"],meta["run"],meta["period"],meta["quality"],meta["weather"],
             meta["model"],meta["build"],meta["lock"])==
            (arm,mode,receipt["run"],period,1,0,"Arc07",221,lock),rel)
    require(("--v3-proof" in meta["args"])==(arm=="VO") and "--v3-hiz" not in meta["args"],rel)
    flight=rows(path/"data/flight.csv")
    route=rows(path/"data/route218.csv")
    require(len(flight)==len(route)==(14 if mode=="photos" else 690),rel)
    for i,(f,r) in enumerate(zip(flight,route),1):
        require(r["serial"]==str(i) and r["requested"]==r["actual"]==r["arm"]==arm and
                r["library_origin"]=="A" and 0<=int(r["candidates"])<=int(r["batches"]) and
                f["status"]=="4" and f["interrupted"]=="0" and
                [int(f[k]) for k in SETTING]==[period,1,1,1,1536,1081,2853,2007,0,0,0],
                (rel,i))
    return path, meta["run"], hashes, flight, route


def vo_receipt(root,obs,auth):
    path,name,h,flight,route=obs
    key=str((path/"vo-verdict.json").relative_to(root))
    require(sha(path/"vo-verdict.json")==auth["evidence"][key], key)
    verdict=document(path/"vo-verdict.json")
    require({"data/"+n for n in ("v3.rows.csv","v3.pages.csv","v3.frames.csv","v3.groups.csv",
                "v3.seal","v1.frames.csv","nora.csv","nora219.json")}<=set(h), name)
    require(not any(k.endswith(".png") for k in h),name)
    require((path/"data/v3.seal").read_text()==f"VO,690,{name}\n",name)
    app=document(path/"data/nora219.json")
    require(app["run"]==name and app["rows"]==690 and app["interrupted"] is False and
            app["lab"]["content"] in auth["content"] and auth["callback_audit"][name]["count"]==690,name)
    empty=[i for i,r in enumerate(route,1) if int(r["batches"])==0]
    require(verdict["frames"]==690 and verdict["slots"]==sum(int(r["batches"]) for r in route)
            and verdict["va_candidates"]==sum(int(r["candidates"]) for r in route)
            and empty==verdict["independent_empty_frames"]==list(range(652,691))
            and verdict["vb_candidates"] is None,name)
    return {"run":name,"frames":690,"slots":verdict["slots"],"proposals":verdict["va_candidates"],
            "empty":"652-690","recorded_proposal_winners":0,"color_pairs":0}


def receive(root=ROOT):
    lock,ev,permits=bind(root)
    fixed=rows(root/IM/"vFixed.csv")
    delta={r["image"]:r for r in rows(root/IM/"edgeDiag1/coverage.csv")}
    require(len(fixed)==56 and len(delta)==28,"incomplete fixed targets")
    registered=set()
    evidence=[]
    targets=[]
    for period in (0,1):
        auth=permits[period]
        a,vs,v,vo,nvs=[run(root,k,period,arm,mode,lock,ev,auth) for k,arm,mode in CASES]
        registered.update((vo[0],v[0]))
        evidence.append(vo_receipt(root,vo,auth))
        require(not any(k.startswith(("data/v3.","data/v1.")) for k in v[2]),"V receipt changed")
        vo_xyz={tuple(f[k] for k in ("x","y","z")) for f in vo[3]}
        for i,f in enumerate(v[3]):
            image=f"{period*14+i+1:02}"
            file=image+".png"
            key="data/"+file
            require(f["id"]==image and all(all(f[k]==pair[3][i][k] for k in POSE+SETTING+["id","scene"])
                    for pair in (a,vs)),image)
            require(tuple(f[k] for k in ("x","y","z")) not in vo_xyz,"unexpected shared position "+image)
            r=v[4][i]
            require(all(r[k]==pair[4][i][k] for pair in (a,vs) for k in
                        ("library_sha256","resources","library","planar","hidden_sea")),image)
            require(a[2][key]==vs[2][key],image)
            d=delta[image]
            x,=[x for x in fixed if x["image"]==file and x["arm"]=="V"]
            require(x["run"]==v[1] and x["reference"]==a[1] and x["base_sha"]==a[2][key]==d["original"]
                    and x["sha256"]==v[2][key]==d["candidate"] and int(x["period"])==int(d["period"])==period
                    and all(x[k]==d[k] for k in ("changed","peak","over8"))
                    and r["candidates"]==d["rejected"] and r["candidate_tris"]==d["candidate_tris"],image)
            outcome=picture_result(a[2][key],v[2][key],int(x["changed"]),vo_zero=True)
            same_t="|".join(str(j) for j,z in enumerate(vo[3],1) if z["t"]==f["t"])
            targets.append(dict(period=period,target=file,serial=i+1,scene=f["scene"],t=f["t"],
                xyz=" ".join(f[k] for k in ("x","y","z")),same_t_nora_serial=same_t,
                same_view_vo="absent",actual_v=v[1],v_candidates=r["candidates"],v_candidate_tris=r["candidate_tris"],
                changed=int(x["changed"]),peak=int(x["peak"]),over8=int(x["over8"]),image_evidence=outcome))
        shots=[int(t["serial"]) for t in rows(nvs[0]/"data/nora.csv") if t["shot"]=="1"]
        require(tuple(shots)==SHOTS,"Nora markers")
        for j,serial in enumerate(shots,1):
            f=vo[3][serial-1]
            file=f"Nora-{j:02}.png"
            require("data/"+file in nvs[2] and all(f[k]==nvs[3][serial-1][k] for k in POSE+SETTING),file)
            targets.append(dict(period=period,target=file,serial=serial,scene=f["scene"],t=f["t"],
                xyz=" ".join(f[k] for k in ("x","y","z")),same_view_vo=vo[1],
                image_evidence=picture_result(None,None,None,vo_zero=True)))
    observed={p.parent for p in (root/"frames/b221").rglob("run.json")
              if document(p).get("arm") in ("VO","V")}
    require(observed==registered,"changed V/VO run inventory")
    targets.sort(key=lambda x: (x["target"].startswith("Nora"),x["period"],x["serial"]))
    changed=[t["target"] for t in targets if t["image_evidence"]=="CHANGED"]
    require(len(targets)==38 and bool(changed),"archive no longer matches stop event")
    return {"decision":"STOP_V_221","image_equivalence":False,"timing_allowed":False,"default":"A",
            "vo_archived_only":evidence,"fixed_missing_matching_vo":28,"fixed_changed":changed,
            "changed_pixels":sum(t.get("changed",0) for t in targets),
            "over8":sum(t.get("over8",0) for t in targets),"nora_v_photos_missing":10,
            "nora_v_frame_ranges_missing":{"0":"1-690","1":"1-690"}}, targets


def main():
    try:
        require(sys.argv[1:] in ([],["--targets"]), "use no argument or --targets")
        decision,targets=receive()
        if sys.argv[1:]:
            writer=csv.DictWriter(sys.stdout,fieldnames=list(targets[0]),lineterminator="\n")
            writer.writeheader()
            writer.writerows(targets)
        else:
            print(json.dumps(decision,ensure_ascii=False,indent=2))
        return 1
    except (ValueError,KeyError,TypeError,OSError,IndexError,AttributeError,csv.Error) as e:
        print(json.dumps({"decision":"REJECT_INCOMPLETE","error":str(e)},ensure_ascii=False),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
