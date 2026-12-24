#!/usr/bin/env python3
"""Sprint 217 Arc07 offline stage triage. Never starts the harness or rates a release.
Run inside jobs/FX06 with python3 -B report.py --out <new child directory>.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import re
from collections import defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from statistics import median

HOME = Path(__file__).resolve().parent
STOCK = HOME.parents[1] / "stock"
RUN = STOCK / "run"
POSE = ("id", "ms", "weather", "vis", "lib", "quality")
CONTROL = (*POSE, "binary", "baseline", "ref_sha", "ref_sea", "ref_skip")
CASE = (*CONTROL, "probe", "probe_sha", "probe_sea", "probe_skip")
STAGES = {"Survey and flight": "main", "Planar reflection": "mirror",
          "Condensation": "mist", "Cloud volume": "cloud", "Edge AA and grade": "edge"}
PRIORITY = ["27", "20", "21", "28", "09", "10", "23", "24"]
PIN_B = "f5e8354e147647c4874cdb1325f52a67e3660409a91940034ed9836710b740df"


def check(test, message):
    if not test:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def columns(d, keys):
    return tuple(d[k] for k in keys)


def ratio(x, y):
    return 100 * abs(x-y) / min(x, y)


def write(out, name, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with (out / (name+".csv")).open("x", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for row in rows:
            w.writerow({k:round(v, 7) if isinstance(v, float) else v for k,v in row.items()})


@lru_cache(maxsize=None)
def validate_program(name, lib, expected):
    folder = {"AA":"AA", "BB":"M03stable", "Checked":"M03stable", "SEA":"AA"}.get(name, name)
    src = STOCK / "proof" / folder
    key = lib+".metal"
    actual = sha((src/key).read_bytes())
    check(actual == expected, f"{name}/{key} source digest")
    if folder in ("AA", "M03stable"):
        sums = (STOCK/"A1.sha256" if folder == "AA" else src/"SHA256SUMS").read_bytes()
        if folder == "M03stable":
            check(sha(sums) == PIN_B, "B SHA256SUMS pin")
        check(f"{actual}  {key}" in sums.decode().splitlines(), f"{name} pin")
    if name.startswith("MixPH"):
        author = json.loads((src/"source.json").read_text())
        check(author["diagnostic"] and not author["release"] and author["pin"] == PIN_B and
              "Mix"+author["key"].replace(":", "") == name, f"{name} probe identity")
    return actual


def measure(rows, direction):
    # Actual harness order is always ABBA. Reverse jobs put the probe outside.
    ref, test = ((1,2),(0,3)) if direction == "R" else ((0,3),(1,2))
    out = {}
    for metric in ("main_f","gpu","main_v","mirror_f","mirror_v","mist_f","cloud_f","edge_v","edge_f","cpu"):
        samples = [r.get(metric) for r in rows]
        if None in samples:
            continue  # A missing pass has no observed duration.
        groups = [sorted(samples[i:i+4]) for i in range(0,16,4)]
        s = [median(g) for g in groups]
        a,b = [median(s[i] for i in pair) for pair in (ref,test)]
        out[metric+"_delta"] = a-b
        if metric not in ("main_f","gpu"):
            continue
        out[metric+"_ref"], out[metric+"_probe"] = a,b
        for idx,t in enumerate(s):
            out[metric+"_slot"+str(idx)] = t
        x,y = [ratio(s[i],s[j]) for i,j in (ref,test)]
        out[metric+"_ref_pct"],out[metric+"_probe_pct"] = x,y
        out[metric+"_drift_pct"] = max(x,y)
        ar,br = [[t for i in pair for t in groups[i]] for pair in (ref,test)]
        out[metric+"_pooled"] = median(ar)-median(br)  # stage_table.py, sign normalized
        # Removing one of four frames gives a median between x(2) and x(3).
        out[metric+"_loo_min"] = median(groups[i][1] for i in ref)-median(groups[i][2] for i in test)
        out[metric+"_loo_max"] = median(groups[i][2] for i in ref)-median(groups[i][1] for i in test)
        out[metric+"_slot_gap"] = min(s[i] for i in ref)-max(s[i] for i in test)
        out[metric+"_widest_middle"] = max(g[2]-g[1] for g in groups)
    # Track overlap without subtracting concurrent GPU intervals or discarding frames.
    for label,pair in (("ref",ref),("probe",test)):
        rec = [r for r in rows if int(r["slot"]) in pair]
        concurrent = []
        for r in rec:
            if "edge_v" not in r:
                continue
            overlap = min(r["main_f_start"]+r["main_f"],r["edge_v_start"]+r["edge_v"])-max(
                r["main_f_start"],r["edge_v_start"])
            concurrent.append(max(0,overlap))
        if len(concurrent)==8:
            out["edge_overlap_max_"+label] = max(concurrent)
            out["edge_overlap_ge1ms_"+label] = sum(v>=1 for v in concurrent)
    return out


def read_job(p, seq, info):
    name, mode, quality, ids, *tags = info["spec"].split(":")
    want = [f"{int(i):02d}" for i in ids.split(",")]
    check(mode == "stages" and info["aircraft"] == "Arc07" and quality in ("1","2"), "ledger")
    check(len(set(want)) == len(want) and all(1<=int(i)<=56 for i in want), "ids")
    check(re.fullmatch("[a-zA-Z0-9_]+",name) and p.name == "-".join([name,mode,quality]+tags), "job name")
    left,right = name.split("XvsX") if "XvsX" in name else ("AA",name)
    check(info["base"] == left and re.fullmatch("[0-9a-f]{64}",info["binary"]), "baseline or binary")
    for side,flag in [(left,"left_sea"),(right,"right_sea")]:
        check(info[flag] == int(side in ("BB","Checked","SEA") or side.startswith("Mix")), "sea flags")
    alias = lambda n: {"AA":"A", "BB":"B", "Checked":"B"}.get(n,n)
    a,b = map(alias, (left,right))
    if a == b:
        kind,direction = "control","C"
    elif "A" in (a,b) or "B" in (a,b):
        direction = "F" if a=="A" or (a=="B" and b!="A") else "R"
        kind = "diagnostic" if any(k.startswith("MixPH") for k in (a,b)) else "other"
    else:
        kind,direction = "other","F"
    ref,probe = ((1,0) if direction=="R" else (0,1))
    log = (p/"log").read_text()
    dims = {"2":"2853x2007","1":"1536x1081"}[quality]
    check("Apple M5 Pro "+dims in log and "Metal hardware RT • 5038538 triangles" in log, "device/RT/budget")
    files = {f:(p/f).read_bytes() for f in ("raw.csv","stages.csv","inputs.json","ok","log")}
    check(json.loads(files["inputs.json"]) == info, "inputs changed")
    def load(f):
        reader = csv.DictReader(io.StringIO(files[f].decode()))
        check(len(reader.fieldnames)==len(set(reader.fieldnames)), "duplicate CSV column")
        return list(reader)
    raw = load("raw.csv")
    check(len(raw)==16*len(want), "row count")
    for index,r in enumerate(raw):
        slot,idx = divmod(index%16,4)
        check((r["id"],r["quality"],r["serial"],r["rep"],r["slot"],r["frame"],r["arm"]) ==
              (want[index//16],quality,str(index+1),"0",str(slot),str(idx+3),"ABBA"[slot]), "id/serial/slot/arm")
        check(r["pending"]=="false" and r["heat"] in ("0","1","2","3") and
              r["sea"]==str(info["left_sea" if r["arm"]=="A" else "right_sea"]) and
              r["skip"] in ("0","1") and r["skip"]<=r["sea"],"pending/heat/sea")
        for k,f in [("gpu","gpu_ms"),("cpu","encode_ms")]:
            r[k] = float(r[f])
            check(math.isfinite(r[k]) and r[k]>0,k)
    for x in load("stages.csv"):
        n = int(x["repeat"])
        check(1<=n<=len(raw) and x["id"]==raw[n-1]["id"],"repeat/id mismatch")
        r = raw[n-1]
        if x["stage"] in STAGES:
            for axis in ("v","f"):
                key = STAGES[x["stage"]]+"_"+axis
                value = float(x[axis+"_ms"])
                check(key not in r and math.isfinite(value) and value>=0,"duplicate/invalid stage")
                r[key] = value
                start = float(x[axis+"_start_ms"])
                check(math.isfinite(start) and start>=0,"stage timestamp")
                r[key+"_start"] = start
    results = []
    for pos,i in enumerate(want):
        rr = raw[16*pos:16*pos+16]
        first = rr[0]
        lib = first["lib"]
        expected = ("daylight","clear_dusk" if first["weather"]==first["vis"]=="0" else "daylight",
                    "hardware","nocturnal")[(int(i)-1)//14]
        check(lib==("hardware" if quality=="2" else expected), "wrong library")
        # In the fixed 217 fly-through, leg 8 is at 2620 m. Both q1 and q2
        # use MIRROR_WITH_RAYS ending at 1050 m. skip is ONLY sea_hidden.
        # An absent pass is not a timing of 0 ms, nor a gain for SEA.
        high_ridge=(i in ("09","23","37","51") and first["ms"]=="2500")
        if high_ridge:
            check(all(x["skip"]=="0" for x in rr), "unexpected SEA proof at altitude")
        check(all(columns(x,POSE)==columns(first,POSE) and x.get("main_f",0)>0 and
                  ("mirror_f" in x)==(not high_ridge and x["skip"]=="0") for x in rr), "pose or stage mismatch")
        pins = [validate_program(side,lib,info[key][lib+".metal"]) for side,key in
                ((left,"control"),(right,"sources"))]
        check((pins[0]==pins[1] and info["left_sea"]==info["right_sea"]) == (kind=="control"),"no-op/name")
        skip = ["+".join(sorted({r["skip"] for r in rr if r["arm"]==arm})) for arm in "AB"]
        sea = (info["left_sea"],info["right_sea"])
        heat = "+".join(sorted({r["heat"] for r in rr}))
        row = dict(seq=seq, job=p.name, tag="-".join(tags), kind=kind, order=direction,
                   baseline=(a,b)[ref], probe=(a,b)[probe], heat=heat, position=pos+1,
                   **{k:first[k] for k in POSE}, binary=info["binary"], ref_sha=pins[ref],
                   probe_sha=pins[probe],ref_sea=sea[ref],probe_sea=sea[probe],
                   ref_skip=skip[ref],probe_skip=skip[probe],**measure(rr,direction))
        flags = []
        if "+" in heat:
            flags.append("mixed-heat")
        if any("+" in s for s in skip) or (skip[0]!=skip[1] and kind!="other"):
            flags.append("mirror-skip")
        for key in ("main_f","gpu"):
            if row[key+"_drift_pct"] >= 10-1e-10:
                flags.append(key+"-drift")
        row.update(valid=int(not flags), exclude="|".join(flags))
        results.append(row)
    return results,{f.replace(".","_")+"_sha":sha(data) for f,data in files.items()}


def controls(rows):
    noise = defaultdict(list)
    key = lambda x: columns(x,CONTROL)+(x["heat"],)
    for r in rows:
        if r["kind"]=="control" and r["valid"]:
            noise[key(r)].append(r)
    for r in rows:
        cc = noise[key(r)]
        r.update(control_n=len(cc), control_seqs="|".join(str(c["seq"]) for c in cc))
        for k in ("main_f","gpu"):
            if cc:
                peak = max(abs(c[k+"_delta"]) for c in cc)
                r[k+"_noise"] = peak
                r[k+"_threshold"] = max(peak,.5,.03*r[k+"_ref"])


def pair_rows(rows, jobs):
    # Do not use completion order. Emit heat changes for inspection, never pool them.
    buckets = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["kind"] == "diagnostic":
            buckets[columns(r,CASE)][r["tag"]].append(r)
    groups = []
    for by_tag in buckets.values():
        singles = [part[0] for part in by_tag.values() if len(part)==1]
        groups.extend(part for part in by_tag.values() if len(part)>1)
        if len(singles)==2 and {s["order"] for s in singles}=={"F","R"}:
            groups.append(singles)  # Unique unmatched F and R for this exact probe/config.
        else:
            groups.extend([s] for s in singles)
    for group in groups:
        fs,rs = ([r for r in group if r["order"]==d] for d in ("F","R"))
        check(len(fs)<=1 and len(rs)<=1,"ambiguous pair")
        h = group[0]
        item = {k:h[k] for k in (*CASE,"tag")}
        issues = []
        if len({r["tag"] for r in group})>1:
            item["tag"] = fs[0]["tag"]+"/"+rs[0]["tag"]
            issues.append("cross-tag")
        for d,part in (("F",fs),("R",rs)):
            if not part:
                issues.append("missing-"+d)
                continue
            r = part[0]
            for k in ("job","seq","heat","valid","control_n","main_f_ref","main_f_probe","main_f_delta",
                      "main_f_pooled","main_f_drift_pct","main_f_loo_min","main_f_loo_max","gpu_delta",
                      "gpu_drift_pct","main_v_delta","mirror_f_delta","edge_v_delta","main_f_threshold"):
                item[d+"_"+k] = r.get(k)
            if r["exclude"]:
                issues.extend(d+"-"+s for s in r["exclude"].split("|"))
            if not r["control_n"]:
                issues.append(d+"-missing-control")
        if fs and rs:
            f,r = fs[0],rs[0]
            lo,hi = sorted([f["seq"],r["seq"]])
            middle = jobs[lo:hi-1]
            item.update(first_order="F" if f["seq"]<r["seq"] else "R",
                        gap_seconds=jobs[hi-1]["started"]-jobs[lo-1]["end"],
                        intervening=len(middle), other_modes="|".join(j["job"] for j in middle if j["mode"]!="stages"),
                        swing_ms=f["main_f_delta"]-r["main_f_delta"])
            if f["heat"]!=r["heat"]:
                issues.append("heat-change")
            if f["position"]!=r["position"]:
                issues.append("pose-order")
            for name in ("main_f_ref","main_f_probe","gpu_ref","gpu_probe"):
                item[name+"_between_pct"] = ratio(f[name],r[name])
            if f["main_f_delta"]*r["main_f_delta"]<=0:
                issues.append("order-sign")
            if not issues:
                item["weak_order_ms"] = min(f["main_f_delta"],r["main_f_delta"])
                item["weak_loo_ms"] = min(f["main_f_loo_min"],r["main_f_loo_min"])
                if max(item[n+"_between_pct"] for n in ("main_f_ref","main_f_probe","gpu_ref","gpu_probe"))>=10:
                    issues.append("between-drift")
                if any(x["main_f_delta"]<=x["main_f_threshold"] or x["gpu_delta"]<=x["gpu_threshold"] for x in group):
                    issues.append("weak")
                if any(x["main_f_loo_min"]<=x["main_f_threshold"] for x in group):
                    issues.append("sensitive")
        item["triage"] = "|".join(issues) if issues else "repeat-priority"
        yield item


def baseline_spans(rows):
    # Same B inside different probe runs measures sensitivity to job history.
    groups = defaultdict(list)
    keys = (*CONTROL,"heat","position")
    for row in rows:
        if row["kind"]=="diagnostic" and "+" not in row["heat"]:
            groups[columns(row,keys)].append(row)
    for group in groups.values():
        accepted = [r for r in group if r["valid"]]
        item = {k:group[0][k] for k in keys}
        item.update(n=len(group), valid=len(accepted))
        for mode,part in (("all",group),("valid",accepted)):
            if not part:
                continue
            for col in ("main_f_ref","gpu_ref"):
                low = min(part,key=lambda x:x[col])
                high = max(part,key=lambda x:x[col])
                name = mode+"_"+col
                item[name+"_min"] = low[col]
                item[name+"_max"] = high[col]
                item[name+"_span_pct"] = ratio(low[col],high[col])
                item[name+"_min_seq"] = low["seq"]
                item[name+"_max_seq"] = high["seq"]
            item[mode+"_overlap_ge1ms_frames"] = sum(r.get("edge_overlap_ge1ms_ref",0) for r in part)
            item[mode+"_overlap_measured_frames"] = 8*sum("edge_overlap_ge1ms_ref" in r for r in part)
        yield item


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        if r["kind"]=="diagnostic":
            groups[columns(r,CASE)+(r["heat"],r["position"])].append(r)
    for group in groups.values():
        h = group[0]
        item = {k:h[k] for k in (*CASE,"heat","position","control_n","control_seqs")}
        valid = [r for r in group if r["valid"]]
        item.update(total=len(group), valid=len(valid), jobs="|".join(r["job"] for r in group))
        why = []
        if not h["control_n"]:
            why.append("no-control")
        if h["control_n"]<3:
            why.append("control-n<3")
        if len(valid)<3:
            why.append("n<3")
        for d in "FR":
            good = [r for r in valid if r["order"]==d]
            item[d+"_valid"] = len(good)
            if not good:
                why.append("missing-valid-"+d)
            else:
                for k in ("main_f_delta","main_f_pooled","gpu_delta"):
                    item[d+"_"+k] = median(r[k] for r in good)
        if valid:
            for k in ("main_f","gpu"):
                delta = [r[k+"_delta"] for r in valid]
                a = median(r[k+"_ref"] for r in valid)
                item[k+"_ref"] = a
                item[k+"_delta"] = median(delta)
                item[k+"_min"] = min(delta)
                item[k+"_loo_min"] = min(r[k+"_loo_min"] for r in valid)
                if h["control_n"]:
                    floor = max(.5,.03*a,h[k+"_noise"])
                    item[k+"_threshold"] = floor
                    if min(delta)<=0 or median(delta)<=floor:
                        why.append(k+"-weak")
        item["flags"] = "|".join(why) if why else "repeat-signal-only"
        yield item


def sortkey(x):
    return (PRIORITY.index(x["id"]) if x["id"] in PRIORITY else 100+int(x["id"]),
            -int(x["quality"]),x["probe"],x.get("tag",""),x.get("heat",""))


def markdown(jobs, rows, pairs, groups, bad, unfinished):
    def num(v): return "—" if v is None else f"{v:.2f}"
    probe = [r for r in rows if r["kind"]=="diagnostic"]
    out = ["# FX06 · 217 Arc07 主片元诊断快照","",
           f"截至 {datetime.now().astimezone().isoformat(timespec='seconds')}。已读 {len({r['seq'] for r in rows})} 份阶段记录，"
           f"拒收 {len(bad)} 份，快照时无 ok 的阶段目录 {len(unfinished)} 个。"
           f"诊断区块 {len(probe)} 个，热级与槽漂移检查后留 {sum(r['valid'] for r in probe)} 个。",
           "正值表示替代着色后测得耗时较低。仅定位复测对象，不能相加、换算帧率或认定等画质收益。"
           "F 和 R 均计算完整臂减诊断臂。每槽预热 3 帧，测 4 帧，每次运行每机位只算 1 块。"
           "热级来自 thermalState，未采频率。","",
           "## 同臂对照","",
           "|序|基线|机位|q|热|主片元差 ms|整帧差 ms|主片元漂移 %|整帧漂移 %|剔除原因|",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["kind"]=="control":
            out.append(f"|{r['seq']}|{r['baseline']}|{r['id']}|{r['quality']}|{r['heat']}|"
                       f"{num(r['main_f_delta'])}|{num(r['gpu_delta'])}|{num(r['main_f_drift_pct'])}|"
                       f"{num(r['gpu_drift_pct'])}|{r['exclude'].replace('|',',')}|")
    out += ["","## 值得补测的正反向对子","",
            "按原机位列出同标签、同热、双向有效且跨批和留一检查均过的对子。"
            "同机位按两向中较小的主片元差值降序，仅供安排下一轮。",""]
    picks = [r for r in pairs if r["triage"]=="repeat-priority"]
    for r in sorted(picks,key=lambda v:(sortkey(v)[:2],-v["weak_order_ms"])):
        out.append(f"- {r['id']} q{r['quality']} 热 {r['F_heat']} {r['probe']} / {r['tag']}，"
                   f"两向较小主片元差 {r['weak_order_ms']:.2f} ms，两向留一最小差 {r['weak_loo_ms']:.2f} ms。")
    if not picks:
        out.append("尚无满足这组复测优先条件的对子。")
    out += ["","## 按臂名和批次标签配对","",
            "主片元、整帧均列 F / R 差值，单位 ms。热级变动和缺同热对照保留显示。"
            "repeat-priority 只表示这一对值得追加复测，完整重复数和阈值见 by_heat.csv。","",
            "|机位|q|臂|标签|序 F/R|热 F/R|主片元 F/R|整帧 F/R|诊断|",
            "|---|---|---|---|---|---|---|---|---|"]
    for r in pairs:
        def pair(k, format_fn=str):
            return " / ".join(format_fn(r[d+"_"+k]) if d+"_"+k in r else "—" for d in "FR")
        out.append(f"|{r['id']}|{r['quality']}|{r['probe']}|{r['tag']}|{pair('seq')}|{pair('heat')}|"
                   f"{pair('main_f_delta',num)}|{pair('gpu_delta',num)}|{r['triage'].replace('|',', ')}|")
    out += ["","## 仍需复核","",
            f"同热、重复数和阈值均达到诊断筛选条件的分组 {sum(g['flags']=='repeat-signal-only' for g in groups)} / {len(groups)}。"
            "诊断臂故意改变画质，所有组都不具备采用资格。另查 blocks.csv 中两种统计口径、四槽、留一敏感性与非目标通道。"]
    out.extend("- "+x["job"]+" · "+x["error"] for x in bad)
    out.extend("- "+x+" 未收齐" for x in unfinished)
    return "\n".join(out)+"\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",required=True,type=Path)
    args = ap.parse_args()
    out = args.out.resolve()
    check(HOME in out.parents and not out.exists(),"output must be a new directory under jobs/FX06")
    check(RUN.is_dir() and HOME.name=="FX06","wrong workspace")
    jobs, rows, bad, seen = [],[],[],set()
    dirs = sorted(RUN.iterdir())
    completed = [p for p in dirs if (p/"ok").is_file()]
    unfinished = [p.name for p in dirs if "-stages-" in p.name and p not in completed]
    for p in completed:
        try:
            info = json.loads((p/"inputs.json").read_text())
            jobs.append(dict(job=p.name, started=float(info["started"]),end=float((p/"ok").read_text()),
                             mode=info["spec"].split(":")[1],spec=info["spec"],meta=info))
        except (ValueError,KeyError,TypeError,IndexError,OSError) as ex:
            bad.append(dict(job=p.name,error=str(ex)))
    # Nora shares serial.lock. Its independent captures identify insertions only.
    for ok in sorted((STOCK/"nora").glob("*/ok")):
        try:
            info = json.loads((ok.parent/"run.json").read_text())
            jobs.append(dict(job="nora/"+ok.parent.name,started=float(info["started"]),end=float(ok.read_text()),
                             mode="nora-"+info["spec"].split(":")[3],spec=info["spec"],meta=info))
        except (ValueError,KeyError,TypeError,IndexError,OSError) as ex:
            bad.append(dict(job="nora/"+ok.parent.name,error=str(ex)))
    jobs.sort(key=lambda j:(j["started"],j["job"]))
    for seq,j in enumerate(jobs,1):
        info = j.pop("meta")
        j.update(seq=seq, local=datetime.fromtimestamp(j["started"]).isoformat(timespec="milliseconds"),
                 duration=j["end"]-j["started"],previous=jobs[seq-2]["job"] if seq>1 else "")
        if seq>1:
            j["gap_before_s"] = j["started"]-jobs[seq-2]["end"]
        if j["mode"].startswith("nora-") or "-stages-" not in j["job"]:
            continue  # Other completed modes supply chronology only.
        try:
            results,hashes = read_job(RUN/j["job"],seq,info)
            check(hashes["raw_csv_sha"] not in seen,"duplicate raw.csv")
            seen.add(hashes["raw_csv_sha"])
            j.update(heat="|".join(x["heat"] for x in results),**hashes)
            rows.extend(results)
        except (ValueError,KeyError,TypeError,IndexError,OSError,csv.Error) as ex:
            bad.append(dict(job=j["job"],error=str(ex)))
    controls(rows)
    pairs = sorted(pair_rows(rows,jobs),key=sortkey)
    groups = sorted(summarize(rows),key=sortkey)
    out.mkdir(parents=True,exist_ok=False)
    for name,data in (("timeline",jobs),("blocks",rows),("pairs",pairs),("by_heat",groups),("spans",list(baseline_spans(rows))),("rejected",bad)):
        write(out,name,data)
    (out/"summary.md").write_text(markdown(jobs,rows,pairs,groups,bad,unfinished))
    print(f"{len(rows)} blocks, {len(pairs)} probe/order rows, {len(bad)} rejected. {out}")
    return 2 if bad or not rows else 0


if __name__=="__main__":
    raise SystemExit(main())
