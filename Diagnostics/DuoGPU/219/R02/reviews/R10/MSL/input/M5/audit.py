"""Full-run evidence. No inferred physical generation or package identity."""
import math
import re
import zlib
from pathlib import Path
from verify import check, digest, read_json, EFFECTS, NORA, EAST
from gp import SIZES, TICKS
from gi_protocol import fingerprint, seal, POST, RASTER, ALL_LIBS

MOTION = "id period scene city t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather".split()
POSE = "cx cy cz agl gear shot aircraft throttle planar".split()
RUN_FIELDS = ["launch.run","launch.library_summary","export_hashes","device.app","device.pin","build","quality","rt","fx","resolution","period",
              "weather","visibility","flight.status","low_power","interrupted","flight.pose","route.arm","route.serial",
              "route.resources","route.library","route.library_sha256","route.planar","trajectory_equal"]
CAPTURE_FIELDS = ["GP219v1","payload_crc32","same_command_receipt","command.seal","actual_selection",
                  "town_sha256","inputs_sha256_equal","globals","camera","world","land","city","active",
                  "aircraft","traffic","trace.generation","trace.city","trace.terrain","trace.vehicle",
                  "EC_consistency","winner","primitive","distance_f32","material_f32"]
MISSING = ["scene_trace_publication","independent_package_identity","committed_snapshot","shader_epoch","fallback_reason","callback_epoch",
           "cross_launch_physical_snapshot","primary_draw_hit","transparent_result","production_equivalence",
           "all_lights_versions","cache_rebuild_comparison"]+["published."+k for k in EFFECTS]


def launch_summary(path):
    check(path.is_file() and not path.is_symlink(),"missing original launch.log")
    text=path.read_text(errors="replace")
    prefix="Duo219 requested="
    check("Duo219 stale" not in text and text.count(prefix)==1,"stale or ambiguous C03 startup")
    line=next(x for x in text.splitlines() if prefix in x)
    check(line.startswith(prefix) and " rt=[" in line and line.endswith("]"),"malformed C03 summary")
    return line.split(" rt=[",1)[0]


def devices(root,meta,receipt):
    values=[]
    for name in ("before.json","after.json"):
        path=root/name
        check(path.is_file() and not path.is_symlink() and receipt["hashes"][name]==digest(path),
              "unsealed "+name)
        v=read_json(path)
        check(v["matched"] is True and v["app"]["bundleIdentifier"]=="org.skyarc.flightlab" and
              str(v["app"]["bundleVersion"])==str(meta["build"]) and
              re.fullmatch("[0-9a-f]{64}",v["devicePin"]),"wrong bundle, device or build")
        values.append({k:v[k] for k in ("devicePin","product","osBuild","os","app")})
    check(values[0]==values[1],"app or device changed during capture")
    return values[0]


def nora_status(meta,app,history_only=False):
    lab=app["lab"]
    if history_only:
        check(str(meta["build"])=="219" and set(("interrupted","end_low_power")).isdisjoint(app)
              and set(("partial","seal","seal_version","content")).isdisjoint(lab),
              "only unsealed lab01 history can use the location reader")
    else:
        check(app["interrupted"] is False and app["end_low_power"]==0 and lab["partial"]==""
              and lab["seal"]==seal(lab) and (str(meta["build"])!="221" or lab.get("seal_version")==2),
              "invalid Nora state, seal, post or recovery")
    check(meta["recovery"] is False and app["recovery"] is False and app["schema"]==lab["schema"]==1
          and type(app["selectors"]) is int and app["selectors"] in (0,1)
          and (meta["arm"]=="A" or app["selectors"]==1)
          and all(k+"=true" in lab["rt"].split() for k in ("apple9","rt","rt_render","requested","active"))
          and 'name="'+app["gpu"]+'"' in lab["rt"]
          and lab["post"]==POST and lab["libs"]["apple"]["sha256"]==RASTER
          and app["rows"]==690 and meta["model"]=="Arc07"
          and type(meta.get("weather")) is int and meta["weather"] in (0,1,2)
          and (meta["mode"]=="nora-stages" or meta["weather"]==0)
          and ("weather" not in app or (type(app["weather"]) is int and app["weather"]==meta["weather"]))
          and all(str(meta[k])==str(app[k]) for k in ("period","quality","build","run","mode")),
          "invalid Nora state, seal, post or recovery")


def nora_crc(d,app):
    expected=set(["flight.csv","nora.csv","route218.csv"]+[k+".png" for k in NORA])
    crc=app["files_crc32"]
    check(expected<=set(crc),"missing Nora CRC")
    for name in expected:
        check(crc[name]==f"{zlib.crc32((d/name).read_bytes()):08x}","stale Nora CRC "+name)


def ordered_tables(tables,q,p,arm,origin,lib,h,res,shots,weather,stage=False,*,visibility=None,full=None):
    import selection
    flight,route,trace=tables
    count=690 if trace else len(shots)
    check(len(flight)==len(route)==count and (not trace or len(trace)==690),"partial export")
    check(type(weather) is int and weather in range(3) and type(q) is int and q in (1,2) and type(p) is int and p in range(4) and
          (not trace or (p<2 and shots==NORA)),"invalid quality, period or Nora series")
    recorded=selection.visibility_sources(None,None,flight,route,trace)
    check(recorded in (None,visibility),"visibility conflict")
    out=[]
    for i,(f,r) in enumerate(zip(flight,route),1):
        why=f"row {i}"
        climates=[f,r]+([trace[i-1]] if trace else [])
        if selection.visibility(*climates,csv=True) not in (None,visibility):
            raise ValueError(why+" visibility conflict")
        for observation in climates[1:]:
            check(observation.get("weather",str(weather))==str(weather),why+" route or Nora weather conflict")
        selection.observe(r["library"],p,q,weather,full,visibility,why)
        check(r["hidden_sea"]=="0" and f["streaming"] in ("0","1") and
              all(int(v)>=0 for v in (r["uploads"],r["charged"],f["skips"])),why+" invalid stream/sea state")
        check(r["serial"]==str(i) and r["requested"]==r["actual"]==r["arm"]==arm and
              r["library_origin"]==origin and r["resources"]==res and r["library"]==str(lib)
              and r["library_sha256"]==h and r["planar"] in ("0","1"),why+" route drift")
        check((f["status"],f["rt"],f["fx"],f["period"],f["quality"],f["weather"])==
              ("4","1",str(int(q==1)),str(p),str(q),str(weather)) and
              all(f[k]=="0" for k in ("interrupted","mist_test","full_mirror","low_power")) and
              tuple(int(f[k]) for k in ("w","h","out_w","out_h"))==SIZES[q]+SIZES[2],
              why+" settings drift")
        pose={k:f[k] for k in MOTION}
        pose["planar"]=r["planar"]
        if trace:
            t=trace[i-1]
            tick=i-61
            sid=1+sum(2*tick>=u+v for u,v in zip(TICKS,TICKS[1:]))
            check(t["serial"]==str(i) and t["id"]==f["id"]==f"{sid:02}" and t["t"]==f["t"]
                  and t["shot"]==str(int(not stage and tick in TICKS)) and t["aircraft"]=="Arc07" and
                  abs(float(f["t"])-tick/30)<.00001 and t["planar"]==r["planar"] and
                  t["uploads"]==r["uploads"] and t["charged_bytes"]==r["charged"],
                  why+" Nora index, pose or upload drift")
            pose.update({k:t[k] for k in POSE})
        else:
            check(f["id"]==shots[i-1] and 1<=int(f["id"])<=56 and (int(f["id"])-1)//14==p
                  and f["streaming"]=="0",why+" unsettled or wrong fixed pose")
        check(all(math.isfinite(float(v)) for k,v in pose.items() if k not in ("scene","aircraft")),
              why+" nonfinite pose")
        if "serial" in f:
            check(f["serial"]==str(i),why+" flight serial drift")
        out.append(dict(serial=i,pose_sha256=fingerprint(pose),resources=res,
                        streaming=int(f["streaming"]),uploads=int(r["uploads"]),charged=int(r["charged"]),
                        skips=int(f["skips"])))
    return out


def g1_path(tables):
    flight,_,trace=tables
    if not trace:
        return None
    return fingerprint([[r[k] for k in "id period t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather".split()]+
        [t[k] for k in "cx cy cz gear shot throttle planar".split()]+[r["scene"],t["aircraft"]]
        for r,t in zip(flight,trace)])


def timeline(runs):
    paths=[r["trajectory"] for r in runs]
    check(len({len(x) for x in paths})==1,"trajectory length")
    out=[]
    for i,rows in enumerate(zip(*paths),1):
        check(all(row["pose_sha256"]==rows[0]["pose_sha256"] and row["resources"]==rows[0]["resources"]
                  for row in rows),f"row {i} cross-run trajectory or resources")
        diff={k:[r[k] for r in rows] for k in ("streaming","uploads","charged","skips")
              if len({r[k] for r in rows})!=1}
        out.append(dict(serial=i,pose_sha256=rows[0]["pose_sha256"],dispatch_differences=diff,
                        proved=RUN_FIELDS+(["nora.pose","nora.shot","nora.aircraft"] if runs[0]["nora"] else []),
                        missing=MISSING+CAPTURE_FIELDS+["shadow","mirror","foliage","output_rgba","inputs.sources","C03.content","receipt.epoch","receipt.cb_epoch","installed_objects","encoded_bindings","producer_bindings","fine_water_draws","glass_coverage","positive_glass_hit"],
                        status="TELEMETRY_ONLY"))
    return out


def check_pair(directory,result):
    """Compare an independent raw replay with archived G1 pair receipts and previous M5 sums."""
    names=["pair-fixed.json"]
    if result["variant"]=="GI" or (directory/"report.json").exists():
        names.append("report.json")
    if any(k.startswith("GP-East/") for k in result["frames"]):
        names.append("pair-east.json")
    # A locked 221 failure deliberately contains zero bytes for pair-fixed.
    # Verify the original failure receipt, keep the failed scope and check east independently.
    omitted=set()
    if result["variant"]=="GC3" and (directory/"pair-fixed.json").stat().st_size==0:
        pins={0:"1202df6d57f933d074b8678fb47825432e58d92220ca2e3a688bac0a5b741e14",
              1:"a9e99dec6f635e000b1c228287b5acf7f9890a6a607aac0b5c43a7c3260f2f57"}
        check(digest(directory/"result.json")==pins[result["runs"][0]["identity"]["period"]],
              "wrong frozen 221 failure receipt")
        receipt=read_json(directory/"result.json")
        files=receipt["files"]
        check(receipt["pass_authorized"] is False and
              set(files)=={"fixed.log","east.log","m5.log","m5/report.json","pair-fixed.json","pair-east.json"}
              and all(digest(directory/k)==h for k,h in files.items())
              and read_json(directory/"m5/report.json")["status"]=="INVALID" and "pair-east.json" in names,
              "unverified locked archive failure")
        omitted=set(NORA)-{"Nora-04"}
        result["invalid"].append("locked fixed pair unavailable")
        result["locked_rejection"]=dict(files=files,receipt_sha256=digest(directory/"result.json"),
                                         fixed_error=(directory/"fixed.log").read_text().strip())
        for k in omitted:
            result["frames"][k]["missing"].append("archive_pair_agrees")
    prior=None
    if "report.json" in names:
        prior=read_json(directory/"report.json")
        check(prior["variant"]==result["variant"] and prior["build"]==result["build"]
              and prior["registry"]==result["registry"] and prior["release_approved"] is False
              and set(prior["frames"])==set(result["frames"]),"archive coverage or family mismatch")
        check(len(prior["runs"])==len(result["runs"]) and all(
              all(a[k]==b[k] for k in ("files","plane","run"))
              for a,b in zip(prior["runs"],result["runs"])),"archive export hashes differ")
    found=set()
    for name in names:
        if name=="report.json" or (omitted and name=="pair-fixed.json"):
            continue
        items=read_json(directory/name)
        expected=([f"frame-{i:04}" if i!=565 else "Nora-04" for i in range(550,580)]
                  if name=="pair-east.json" else [s for s in result["frames"] if "/" not in s])
        check([v["shot"] for v in items]==expected,"wrong pair order, missing or duplicate "+name)
        for item in items:
            key=("GP-East/" if name=="pair-east.json" and item["shot"]!="Nora-04" else "")+item["shot"]
            check((key not in found or key=="Nora-04") and key in result["frames"],"unmatched pair "+key)
            found.add(key)
            row=result["frames"][key]
            head=row["headers"]["A-E"]
            if prior:
                old=prior["frames"][key]
                check(all(old.get(k)==row.get(k) for k in ("histogram","fields","pixels","bbox_xyxy","rgba"))
                      and all(all(old["headers"][plane][k]==v[k] for k in
                              ("run","serial","inputs_sha256","library_sha256","town_sha256","payload_crc32"))
                              for plane,v in row["headers"].items()),"prior frame mismatch "+key)
            if result["variant"]=="GC3":
                ident=result["runs"][0]["identity"]
                check(item["build"]==221 and item["install_serial"]==head["installed_serial"]
                      and item["content"]==head["content"] and item["path_sha256"]==result["runs"][0]["path_sha256"]
                      and all(item[k]==head[k] for k in ("period","quality","resources","library","town","trace_generation"))
                      and item["device"]==([ident[k] for k in ("gpu","model","os")] if head["nora"] else [])
                      and item["planes"]==[{k:h[k] for k in ("plane","library_sha256","town_sha256","seal","payload_crc32")}
                                            for h in row["headers"].values()]
                      and item["winners"]==sum(row["histogram"]["A"][2:]),"GC3 archive mismatch "+key)
            check(item["variant"]==result["variant"] and item["serial"]==head["serial"] and
                  item["inputs_sha256"]==head["inputs_sha256"] and item["status"]==row["observation"]
                  and item["pixels"]==dict(zip(result["kinds"],row["histogram"]["A"])) and
                  item["runs"]==[r["run"] for r in result["runs"]],"G1 pair mismatch "+key)
            if "archive_pair_agrees" not in row["proved"]:
                row["proved"].append("archive_pair_agrees")
    check(found==set(result["frames"])-omitted,"incomplete G1 pair")
    result["archive"]={str(directory/k):digest(directory/k) for k in names}


def mark(result,row,shot):
    header=row["headers"]["A-E"]
    frame=result["timeline"][header["serial"]-1]
    check("shot" not in frame,"duplicate capture serial")
    proved=frame["proved"]+CAPTURE_FIELDS
    missing=MISSING.copy()
    (proved if header.get("content") else missing).append("C03.content")
    observed=header["recorded_epoch"]
    (proved if observed else missing).append("receipt.epoch")
    (proved if observed and observed[2] is not None else missing).append("receipt.cb_epoch")
    (proved if header.get("scene_snapshot_id") else missing).append("receipt.scene_trace_snapshot")
    if header["sources_sha256"]:
        proved.extend(["sources.installed","sources.bindings","sources.images_grid","sources.packed",
                       "trace.pages_proxy","shadow_ray_gate","producer_bindings","fine_water_draws"])
    else:
        missing.extend(["inputs.sources","installed_objects","encoded_bindings","producer_bindings","fine_water_draws"])
    if header["period"]<2:
        proved.extend(["shadow.globals_generation","foliage.key_casters"])
    else:
        proved.append("shadow_foliage_absent_as_expected")
    proved.append("mirror.VP_eye_generation" if header["planar"]=="1" else "mirror_absent_as_expected")
    (proved if "rgba" in row else missing).append("output_rgba")
    rays={arm:sum(hist[1:]) for arm,hist in row["histogram"].items()}
    winners={arm:sum(hist[2:]) for arm,hist in row["histogram"].items()}
    row["observation"]="DIAGNOSTIC_ONLY"
    if min(winners.values())==0:
        row["observation"]="NO_WINNER"
        missing.append("positive_glass_hit")
        result["review"].append(shot+" missing glass winners")
    else:
        proved.append("positive_glass_hit")
    mismatch=bool(row["pixels"] or any(t["pixels"] for t in row.get("rgba",[])))
    no_rays=any(n==0 for n in rays.values())
    if not mismatch and max(winners.values())==0 and (
            shot in ("07","21","Nora-04") or shot in EAST):
        result.setdefault("invalid",[]).append(shot+" empty eastern glass observation")
    if not mismatch and header["period"]==3 and max(winners.values())==0:
        if result.get("allow_empty_night") and shot in ("46","49") and max(rays.values())==0:
            row["observation"]="NIGHT_NEGATIVE_ONLY"
        else:
            result.setdefault("invalid",[]).append(shot+" unapproved or nonempty night negative")
    if no_rays:
        missing.append("glass_coverage")
        result["review"].append(shot+" no glass rays")
    else:
        proved.append("glass_coverage")
    if header["town"]==5 or any(m["fallback_note"] for m in row["headers"].values()):
        result["review"].append(shot+" night PSO fallback")
    if frame["dispatch_differences"]:
        result["review"].append(shot+" different dispatch telemetry")
    if not row["pixels"]:
        proved.append("identical_observed_hit_words")
    if "rgba" in row and not any(t["pixels"] for t in row["rgba"]):
        proved.append("identical_observed_rgba")
    detail=dict(serial=header["serial"],shot=shot,winners=winners,proved=proved,missing=missing,rays=rays,
                status="ROLLBACK_A" if mismatch else "REVIEW_REQUIRED",inputs_sha256=header["inputs_sha256"],
                library=header["library"],town=header["town"],trace_generation=header["trace_generation"])
    if not mismatch and any(v.startswith(shot+" ") for v in result.get("invalid",[])):
        detail["status"]="INVALID"
    detail["evidence_grade"]="DIAGNOSTIC_ONLY" if detail["status"]!="INVALID" else "INCOMPLETE"
    row.update(detail)
    frame.update(detail)


def ledger(path,result):
    import csv
    with path.open("x") as f:
        w=csv.writer(f)
        w.writerow(["build","variant","period","quality","serial","shot","status","A_rays","G_rays",
                    "changed_hit_pixels","proved","missing","dispatch_differences","inputs_sha256","pose_sha256","evidence_grade","conflicts"])
        for entry in result["timeline"]:
            key=entry.get("shot","")
            ident=result["runs"][0]["identity"]
            w.writerow([result["build"],result["variant"],ident["period"],ident["quality"],entry["serial"],
                        key,entry["status"],*[entry.get("rays",{}).get(k,"") for k in ("A",result["variant"])],
                        result["frames"].get(key,{}).get("pixels",""),"|".join(entry["proved"]),
                        "|".join(entry["missing"]),"|".join(entry["dispatch_differences"]),
                        entry.get("inputs_sha256",""),entry["pose_sha256"],entry.get("evidence_grade","TELEMETRY_ONLY"),"|".join(entry.get("conflicts",[]))])
