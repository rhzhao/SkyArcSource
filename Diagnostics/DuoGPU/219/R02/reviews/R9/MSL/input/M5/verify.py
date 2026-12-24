#!/usr/bin/env python3
"""Offline, fail-closed M5 verifier. See api.md. No renderer imports or device access."""
import argparse
from hashlib import sha256
from io import BytesIO
from itertools import combinations, product
import json
import math
import registry
from gp import TICKS, library_for
from pathlib import Path
import re
import sys

import numpy as np
from PIL import Image

from pixels import floor, cross, hits

NORA = [f"Nora-{i:02d}" for i in range(1, 6)]
SURVEY = [f"{i:02d}" for i in [*range(1, 29), 32, 35, 46, 49]]
EAST = [f"GP-East/frame-{i:04d}" for i in range(550,580) if i != 565]
PLANES = {"color": [], "gp": [".gp219"], "full": [".hit.npy"],
          "gp+full": [".gp219", ".hit.npy"]}
FULL = ("path", "winner", "instance", "primitive", "material",
        "distance_f32", "normal_x_f32", "normal_y_f32", "normal_z_f32")
EFFECTS = ("main", "shadow", "mirror", "foliage", "as", "hit", "geometry", "materials", "lights")
ARMS = ("A", "VS", "VO", "V", "G", "GS", "FS", "F", "F2", "GP")


def check(ok, why):
    if not ok:
        raise ValueError(why)


def unique(pairs):
    d = {}
    for k, v in pairs:
        check(k not in d, f"duplicate JSON key {k!r}")
        d[k] = v
    return d


def read_json(p):
    return json.loads(p.read_bytes(), object_pairs_hook=unique,
                      parse_constant=lambda v: check(False, f"non-finite {v}"))


def save(p, obj):
    with p.open('x') as f:
        json.dump(obj, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")


def digest(p):
    with p.open("rb") as f:
        h = sha256()
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()


def dimensions(value):
    check(type(value) is list and len(value) == 2 and
          all(type(n) is int and 0 < n <= 16384 for n in value), f"bad size {value}")
    return tuple(value)


def manifest(plan):
    check(set(plan)-{"gp_registry","production"} == {"series","shots","plane","action","A","B"}, "unknown/missing plan keys")
    shots = plan["shots"]
    check(plan["series"] in ("nora","nora-east","survey","selected"), "unknown series")
    check(isinstance(shots, list) and shots and len(set(shots)) == len(shots), "empty/duplicate shots")
    if plan["series"] == "selected":
        check(all(re.fullmatch(r"(?:[0-9]{2}|E[0-9]{3})", s) for s in shots),
              "expected preallocated 2-digit or E### IDs")
    else:
        check(shots == (NORA if plan["series"].startswith("nora") else SURVEY), "shot list/order mismatch")
    check(plan["plane"] in PLANES, "unknown plane")
    check(isinstance(plan["A"], list) and len(plan["A"]) == 5, "need exactly five A runs")
    check(isinstance(plan["B"], list) and ((plan["action"] == "floor" and not plan["B"]) or
          (plan["action"] == "cross" and plan["B"])), "cross needs B, floor forbids B")
    if "production" in plan:
        check(plan["production"] in ("GI","GC3") and plan["plane"]=="color",
              "production comparison is A/GI or A/GC3 color only, use gi220.py for four planes")
    if "gp_registry" in plan:
        check("gp" in plan["plane"] and plan["action"]=="cross","registry requires cross GP")
        registry.validate(plan["gp_registry"])
    return shots, [".png"] + PLANES[plan["plane"]]


def validate_record(r, shots, plane, role, reg=None, production=None):
    """Compare committed snapshot IDs, not the individual resources' last edit times."""
    common = r["common"]
    for k in ("build","device","os","quality","scene","weather","rt","fx",
              "aircraft","replay","resources","input","output","period"):
        check(k in common and common[k] is not None and str(common[k]).strip(), "missing "+k)
    check(all(type(common[k]) is int for k in ("quality","period","rt","fx","weather")), "invalid settings")
    check(common["rt"] == 1 and common["period"] in (0,1,2,3), "RT disabled or unknown period")
    check(common["quality"] in (1,2) and common["fx"] == int(common["quality"]==1),
          "quality/FX mismatch")
    dimensions(common["input"])
    dimensions(common["output"])
    check(r["arm"] in ARMS and r["requested"] == r["arm"], "arm mismatch/fallback")
    if "gp" in plane:
        check(r["arm"] == "GP", "GP attachments require GP capture")
    elif r["arm"]=="GP":
        check(plane=="color","dedicated GP files needed for hit evidence")
    if role == "A":
        check(r["arm"] in ("A", "GP"), "baseline must be A or dedicated GP")
    check(re.fullmatch("[0-9a-f]{64}", r["library_sha256"]), "invalid library hash")
    check(isinstance(r["run"],str) and r["run"].strip(), "missing run identity")
    check(set(r["frames"]) == set(shots), "missing or unexpected frame")
    is_gi = production in ("GI","GC3")
    check(str(common["build"])=={None:"219","GI":"220","GC3":"221"}[production],
          "build and source family mismatch")
    if is_gi:
        from gi_protocol import family
        production_sha=family(variant=production)[2]
        check(r["arm"]==("A" if role=="A" else "G"),"expected A vs G in selected production family")
    check(type(common.get("visibility")) is int and common["visibility"] in range(4),"missing or invalid visibility")
    signature = dict(common)
    if reg:
        prefix = "baseline" if role=="A" else "candidate"
        check(common["package"]==reg[prefix+"_package"] and
              r["library_sha256"]==reg[prefix+"_gp_sha"], "wrong diagnostic package or shader")
        signature.pop("package")
    normalized = {}
    for s, f in r["frames"].items():
        check(type(f["frame"]) is int and f["frame"] >= 0 and f["camera"], s+" invalid frame")
        frame = dict(f)
        normalized[s] = frame
        check(all(k in f for k in ("library","library_sha256","serial","resources")),s+" incomplete route")
        if re.fullmatch("[0-9]{2}",s):
            check(1<=int(s)<=56 and (int(s)-1)//14==common["period"],s+" period mismatch")
        cam = f["camera"]
        check(isinstance(cam,dict) and
              all(math.isfinite(float(cam[k])) for k in ("x","y","z","yaw","pitch","bank","t")),
              s+" invalid pose")
        lib = library_for(common["period"],common["quality"],common["weather"],common.get("nocturnal_loaded"),common.get("visibility"),route=f.get("selection"))
        check(not (common["period"]==3 and common["quality"]==1 and lib==1),
              "formal comparison lacks town fallback evidence")
        check(f["library"]==lib and f["library_sha256"]==r["library_sha256"] and
              f["resources"]==common["resources"] and type(f["serial"]) is int and f["serial"]>0,
              s+" wrong frame route")
        if "selection" in f:
            check(f["selection"]["library"]==lib,s+" inconsistent selection")
        if is_gi:
            target="A" if role=="A" else production
            check(r["library_sha256"]==production_sha[target][str(lib)],
                  "wrong production shader, old G/GS and GIS are ineligible")
        elif "lock" in common and r["arm"]!="GP":
            from patch import frozen
            src = frozen("sources.json")["variants"].get(r["library_sha256"])
            origin = "A" if r["arm"] in ("A","VS","VO","V") else r["arm"]
            check(src and src["arm"]==origin and src["library"]==lib,
                  s+" not a registered lab01 source")
        frame.pop("library_sha256")
        if s in NORA or s in EAST:
            tick = TICKS[NORA.index(s)] if s in NORA else int(s[-4:])-61
            check(common["period"] in (0,1) and common["weather"]==0 and
                  f["frame"]==tick and f["serial"]==tick+61 and
                  abs(float(cam["t"])-tick/30)<.00001 and
                  all(math.isfinite(float(cam[k])) for k in ("cx","cy","cz","gear","planar")),
                  s+" Nora tick/pose mismatch")
        check(("snapshot" in f)==("published" in f), s+" incomplete publication")
        if "snapshot" in f:
            token, effects = f["snapshot"], f["published"]
            check(isinstance(token,str) and token.strip() and isinstance(effects,dict) and
                  set(effects)>=set(EFFECTS) and all(v==token for v in effects.values()),
                  s+" stale/missing effect")
    check(len({"snapshot" in f for f in normalized.values()})==1,"mixed frame publication coverage")
    return signature, normalized


def inventory(plan, base):
    shots, suffixes = manifest(plan)
    expected = {s+e for s in shots for e in suffixes}
    seen, dirs, ids, runs, notes, codes = set(), set(), set(), [], [], {}
    match = None
    east = plan["series"] == "nora-east"
    records = {r.get("record") is not None for r in plan["A"]+plan["B"]}
    check(len(records)==1,"mixed records")
    reg = plan.get("gp_registry")
    check("production" not in plan or records=={True},"production needs build and source evidence")
    check(not east or records=={True},"east needs per-frame route and camera records")
    check(not reg or records=={True}, "GP registry requires capture records")
    if not reg and "gp" in plan["plane"] and plan["action"]=="cross":
        notes.append("control_same_gp_library: no approved candidate GP pair")
    if east:
        check(plan["series"].startswith("nora") and "gp" in plan["plane"], "unexpected GP-East")
        expected.update(s+".gp219" for s in EAST)
    for role in ("A","B"):
        for i, item in enumerate(plan[role], 1):
            label = f"{role}{i:02d}"
            check(set(item) <= {"dir","record","pinned"}, "unexpected run keys")
            d = (base / item["dir"]).resolve(strict=True)
            check(d.is_dir() and d not in dirs, f"{label} repeated run {d}")
            dirs.add(d)
            actual = {p.name for p in d.iterdir()
                      if p.name.lower().endswith(tuple(suffixes))}
            if east:
                check((d/"GP-East").is_dir() and not (d/"GP-East").is_symlink(), "missing GP-East")
                actual.update("GP-East/"+p.name for p in (d/"GP-East").iterdir()
                              if p.name.lower().endswith(".gp219"))
            check(actual == expected, f"{label} {d}: missing={sorted(expected-actual)}, "
                  f"unexpected={sorted(actual-expected)}")
            hashes = {}
            for name in sorted(expected):
                p = d/name
                check(p.is_file() and not p.is_symlink(), f"not an original file {p}")
                st = p.stat()
                inode = st.st_dev, st.st_ino
                check(inode not in seen, f"reused source (hard link) {p}")
                seen.add(inode)
                hashes[name] = digest(p)
            if "pinned" in item:
                check(item["pinned"] == hashes, label+" changed after plan freeze")
            record = item.get("record")
            if record is None:
                notes.append(label+" lacks signed-off capture inputs/snapshot")
            else:
                if isinstance(record, str):
                    record = read_json(base/record)
                from prepare import observed_record
                observed=observed_record(d,hashes,plan["series"],record)
                if observed is None:
                    notes.append(label+" manual data only, no original export receipt")
                else:
                    record=observed
                if "production" in plan:
                    check(observed is not None,"production requires original exports")
                signature = validate_record(record, shots+(EAST if east else []), plan["plane"], role, reg, plan.get("production"))
                if not re.fullmatch(r"[0-9a-f]{64}", str(record["common"].get("package", ""))):
                    notes.append(label+" missing package SHA256")
                if any("snapshot" not in f for f in record["frames"].values()):
                    notes.append(label+" missing same-generation publication evidence")
                check(record["run"] not in ids, label+" duplicate capture ID")
                ids.add(record["run"])
                check(record["files"] == hashes, label+" file identity/hash mismatch")
                code = record["arm"], record["library_sha256"]
                check(codes.setdefault(role,code) == code, label+" not same code")
                if match is None:
                    match = signature
                check(match == signature, label+" settings/frame/snapshot mismatch")
            runs.append(dict(label=label, dir=str(d), files=hashes, record=record, registry=reg))
    if "B" in codes:
        check((codes["A"][0]=="GP")== (codes["B"][0]=="GP"), "GP controls cannot replace production captures")
    if codes.get("B") and codes.get("A") and codes["B"][0] in ("G","GS","F","FS","F2"):
        check(codes["A"][1] != codes["B"][1], "candidate used baseline library")
    if codes.get("B") and codes.get("A") and codes["B"][0] in ("A","VS","VO","V"):
        check(codes["A"][1] == codes["B"][1], "A/V control changed shader")
    return runs, notes, match


def source(run, name):
    p = Path(run["dir"])/name
    check(digest(p) == run["files"][name], f"changed during validation {p}")
    return p


def png(run, shot, expected):
    p = source(run, shot+".png")
    data = p.read_bytes()
    check(data[24:29] == bytes([8,6,0,0,0]) and
          data.endswith(bytes.fromhex("0000000049454e44ae426082")), f"need complete RGBA8 PNG {p}")
    with Image.open(BytesIO(data)) as im:
        check(im.format == "PNG" and im.mode == "RGBA" and not im.is_animated
              and (expected is None or im.size == expected), f"wrong PNG size/type {p}")
        im.verify()
    with Image.open(BytesIO(data)) as im:
        return np.asarray(im)


def colors(shot, runs, out, expected, summary=False):
    refs = []
    for r in runs[:5]:
        a = png(r, shot, expected)
        expected = a.shape[1::-1]
        refs.append(a)
    labels = [r["label"] for r in runs[:5]]
    lo, hi, aa = floor(refs, labels)
    if not summary:
        np.savez_compressed(out/(shot+".floor.npz"), low=lo, high=hi, noise=hi-lo)
    result = dict(output=list(expected), floor=aa, cross=[])
    for r in runs[5:]:
        name = r["label"]
        row, arrays = cross(refs, labels, lo, hi, png(r, shot, expected), name)
        result["cross"].append(row)
        if row["changed_any"]:
            np.savez_compressed(out/(shot+"."+name+".rgba.npz"), **arrays)
    return result


def full_plane(p):
    a = np.load(p, mmap_mode="r", allow_pickle=False)
    check(a.ndim == 3 and a.shape[2] == len(FULL) and a.dtype == np.dtype("<u4")
          and a.flags.c_contiguous and a.offset+a.nbytes == p.stat().st_size,
          f"invalid hit layout {p}")
    check((a[...,0] >> 24 == 0xb5).all() and (a[...,1] <= 6).all(),
          f"missing or invalid hit validity stamp {p}")
    check(np.isfinite(a[...,5:].view("<f4")).all() and
          (a[...,5].view("<f4") >= 0).all(), f"bad distance/normal {p}")
    check(not ((a[...,1] >= 2) & (a[...,5].view("<f4") <= 0)).any(),
          f"nonpositive distance on hit {p}")
    miss = a[...,1] < 2
    check(not ((a[...,2:] != 0).any(axis=2) & miss).any(), f"dirty miss/no-ray {p}")
    check(not ((a[...,6:].view("<f4")==0).all(axis=2) & ~miss).any(), f"zero normal {p}")
    return a, FULL, None


def compare_hits(shot, runs, suffix, out, expected, output):
    arrays, result, layout = [], [], None
    headers, codes, names = {}, {}, set()
    for r in runs:
        p = source(r, shot+suffix)
        if suffix == ".gp219":
            from gp import load_gp
            a, fields, meta = load_gp(p, shot, r["record"], r["registry"], r["label"][0])
            from gp import SIZES
            check(tuple(output) == SIZES[2], f"GP requires full-size PNG {p}")
            headers[r["label"]] = dict(meta)
            name = meta.pop("run")
            check(name not in names, f"reused GP capture {name}")
            names.add(name)
            code = meta.pop("library_sha256")
            check(codes.setdefault(r["label"][0], code) == code, f"mixed GP libraries {p}")
        else:
            a, fields, meta = full_plane(p)
        shape = dimensions(list(a.shape[1::-1]))
        check(expected in (None, shape), f"internal resolution changed {p}")
        expected = shape
        check(layout in (None, (fields,meta)), f"hit metadata changed {p}")
        layout = fields, meta
        arrays.append(a)
    # Compare A/A and every A/B even when all PNG files are identical.
    pairs = list(combinations(range(5),2)) + list(product(range(5), range(5,len(runs))))
    for i, j in pairs:
        ai, bi = runs[i]["label"], runs[j]["label"]
        row, flags = hits(arrays[i], arrays[j], fields, ai, bi, output)
        if row["pixels"]:
            if suffix == ".gp219":
                from gp import unpack
                for side in ("left", "right"):
                    row[side+"_hit"] = unpack(row[side+"_words"], meta["payload"])
            dest = f"{shot.replace('/', '-')}.{ai}-{bi}{suffix}.diff.npz"
            np.savez_compressed(out/dest, fields=flags)
            row["file"] = dest
        result.append(row)
    return dict(input=list(expected), fields=fields, meta=meta, headers=headers, pairs=result)


def verify(plan, base, out, summary=False):
    runs, notes, match = inventory(plan, base)
    report = dict(plan=plan, runs=runs, floor_arrays=not summary, review=notes, reject=[], shots={},
                  release_approved=False)
    output = dimensions(match[0]["output"]) if match else None
    internal = dimensions(match[0]["input"]) if match else None
    conditioned=bool(plan.get("production") and plan["series"]=="nora")
    if conditioned:
        from strata import differences,key,compare
        report["dispatch_differences"]=differences([r["record"] for r in runs])
        report["dispatch_columns"]=["streaming","uploads","charged","skips","cumulative_uploads","cumulative_charged"]
    gp_runs = {}
    for s in plan["shots"]:
        item = colors(s, runs, out, output, summary)
        output = tuple(item["output"])
        if item["floor"]["pixels"]:
            notes.append(s+" nonzero A/A; check repeat and hit evidence")
        if conditioned:
            entries=[(r["label"],key(r["record"],s),r) for r in runs]
            item["strata"]=compare(entries[:5],entries[5:],lambda r:png(r,s,output))
            for name in item["strata"]["reject"]:
                report["reject"].append(s+" "+name+" changed at matching stream state")
            if item["strata"]["missing"]:
                notes.append(s+" incomplete stream strata")
            item["cross_scope"]="unconditioned observation only"
        for row in item["cross"]:
            if conditioned:
                continue
            if row["outside"]["pixels"] or row["novel"]:
                report["reject"].append(s+" "+row["run"]+" new RGBA")
        for suffix in PLANES[plan["plane"]]:
            comp = compare_hits(s, runs, suffix, out, internal, output)
            internal = tuple(comp["input"])
            item[suffix] = comp
            if suffix == ".gp219":
                for label, header in comp["headers"].items():
                    identity = (header["run"], header["resources"], header["payload"])
                    check(gp_runs.setdefault(label,identity) == identity, f"mixed GP runs {s}")
                if comp["meta"]["payload"] == "G1" and plan["plane"] == "gp":
                    notes.append(s+" G1 GP lacks primitive IDs and distances")
                if comp["meta"]["payload"] == "M5-ID" and plan["plane"] == "gp":
                    notes.append(s+" M5-ID excludes normals and material; use full evidence")
            if any(row["pixels"] for row in comp["pairs"]):
                report["reject"].append(s+" "+suffix+" hit/visibility changed")
        if plan["plane"] == "gp+full":
            # Both files must describe the same opaque reflection at each coordinate.
            for r in runs:
                from gp import load_gp
                g, _, md = load_gp(source(r,s+".gp219"), s, r["record"], r["registry"], r["label"][0])
                a, _, _ = full_plane(source(r,s+".hit.npy"))
                v = g[...,0]
                if md["payload"] == "G1":
                    winner = np.take(np.array([0,0,1,1,1,2,3],dtype=np.uint32),a[...,1])
                    check(np.array_equal(winner,(v >> 19) & 3) and
                          np.array_equal((a[...,1] != 0), (v & (1<<10)) != 0),
                          s+" contradictory G1 and full evidence")
                else:
                    check(np.array_equal((v >> 24) & 7,a[...,1]) and
                          np.array_equal(v & 0xffffff,a[...,3]) and
                          np.array_equal(g[...,1],a[...,5]) and
                          np.array_equal((v >> 27) & 1, a[...,0] & 1),
                          s+" contradictory M5-ID and full evidence")
        if plan.get("production"):
            item["proved"]=["launch.library_summary","launch.args","export_hashes","device_pin","build","quality","weather","visibility","camera","serial",
                            "period","route_library_sha256","route_resources","independent_run_ids",
                            "same_code_A_five","output_rgba","observed_floor"]
            if plan["series"]=="nora":
                item["proved"]+=["nora_690_trajectory_equal","C03.seal","nora.crc"]
            if item["cross"]:
                item["proved"].append("observed_cross_rgba")
            item["evidence_grade"]="COLOR_CROSS_ONLY" if item["cross"] else "COLOR_FLOOR_ONLY"
            item["missing"]=["independent_package_identity","glass_hit_words","committed_snapshot",
                             "shader_epoch","physical_generation"]+["published."+k for k in EFFECTS]
            (item["proved"] if match[0].get("content") else item["missing"]).append("C03.content")
            if not item["cross"]:
                item["missing"].append("observed_cross_rgba")
            item["status"]="ROLLBACK_A" if any(
                x["outside"]["pixels"] or x["novel"] for x in item["cross"]) else "REVIEW_REQUIRED"
        if conditioned:
            item["evidence_grade"]=item["strata"]["status"]
            item["status"]="ROLLBACK_A" if item["strata"]["reject"] else (
                "INCOMPLETE" if item["strata"]["missing"] else "REVIEW_REQUIRED")
            if item["strata"]["missing"]:
                item["missing"].append("complete_same_state_references")
        report["shots"][s] = item
    if EAST[0]+".gp219" in runs[0]["files"]:
        report["east_raw_only"] = {}
        anchor = report["shots"]["Nora-04"][".gp219"]["headers"]
        for shot in EAST:
            comp = compare_hits(shot, runs, ".gp219", out, internal, output)
            for label, header in comp["headers"].items():
                check(all(anchor[label][k] == v for k,v in header.items() if k not in ("serial","t")),
                      f"wrong GP-East run/header {shot}")
            report["east_raw_only"][shot] = comp
            if any(row["pixels"] for row in comp["pairs"]):
                report["reject"].append(shot+" hit/visibility changed")
        notes.append("GP-East: 29 auxiliary frames have no paired color capture")
    if plan["plane"] == "color":
        notes.append("no hit evidence; color-only diagnostic")
    if match is None:
        report["observed_only"], report["reject"] = report["reject"], []
    code = 1 if report["reject"] else (2 if notes else 0)
    report["status"] = {0:"EXACT_LISTED_PLANES",1:"ROLLBACK_A",2:"REVIEW_REQUIRED"}[code]
    return report, code


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    if "--variant" in argv or any(v.startswith("--variant=") for v in argv):
        from gi220 import main as gi_main
        return gi_main(argv)
    ap = argparse.ArgumentParser(description=__doc__,epilog="Build 220 four-plane GI: verify.py --variant GI --help")
    ap.add_argument("plan", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--summary",action="store_true",help="omit only the floor NPZ arrays")
    args = ap.parse_args(argv)
    try:
        args.out.mkdir(exist_ok=False)
    except OSError as e:
        print(e, file=sys.stderr)
        return 2
    try:
        report, code = verify(read_json(args.plan), args.plan.resolve().parent, args.out, args.summary)
    except Exception as e:
        code = 2
        report = dict(status="INVALID", error=f"{type(e).__name__}: {e}", release_approved=False)
    save(args.out/"report.json", report)
    print(report["status"], report.get("error",""), args.out/"report.json")
    return code


if __name__ == "__main__":
    sys.exit(main())
