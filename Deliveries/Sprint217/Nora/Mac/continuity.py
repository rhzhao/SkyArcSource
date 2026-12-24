#!/usr/bin/env python3
"""Offline Nora217 Arc07 A/B/A' strip audit. No rendering. Run full audit under owner's serial.lock."""
import argparse
import ast
import csv
from datetime import datetime
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import sys

HOME = Path(__file__).resolve().parent
os.environ["TMPDIR"] = str(HOME)
for key in ("OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"
import numpy as np
from PIL import Image

STOCK = HOME.parents[1] / "stock"
ROUTE = STOCK / "frozen/graphics/src/apple/route/nora.rs"
ROUTE_HASH = "4d89f16a4a1a1ba93cc52c95e61ebf5ff981c0d90458a77728bbc0f2d0bb601e"
DEFAULTS = [STOCK / "nora" / p for p in
            ("A-1-1-strip-check", "B-1-1-strip-check", "A-1-1-strip-control")]
ARM = ("A", "B", "A2")
SHOTS = {150: "01", 264: "02", 429: "03", 504: "04"}
FIELDS = "serial id frame t x y z cx cy cz speed agl bank throttle gear lib quality period".split()
FLAGS = "proof skip planar pending".split()
STREAM = "uploads upload_charged_bytes evicted active charged_bytes stale rejected upload_failed jobs_in_flight".split()
ALL = range(-60, 630)
SMOKE = (466, 467)


def check(good, message):
    if not good:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def ranges(frames):
    out = []
    for f in sorted(frames):
        if out and out[-1][1] + 1 == f:
            out[-1][1] = f
        else:
            out.append([f, f])
    return out


def route_constants():
    data = ROUTE.read_bytes()
    check(sha(data) == ROUTE_HASH, "frozen Nora route changed; re-audit markers, path and camera")
    text = data.decode()
    return tuple(ast.literal_eval(text.split(key, 1)[1].split(";", 1)[0])
                 for key in ("const PATH: [Knot; 8] = ", "let pan = "))


def reference(f, path, pan):
    # Reconstruct the 120-Hz sample returned by fly(), including its f32 clock.
    t = float(np.float32((f + 60) / 30) - np.float32(2))
    i = next(k for k in range(len(path) - 1) if path[k+1][0] >= t)
    a, b = path[i], path[i+1]
    h = b[0] - a[0]
    u = (t - a[0]) / h
    p, v = [], []
    for j in range(3):
        c0, c1, c2 = a[1][j], h*a[2][j], 0.5*h*h*a[3][j]
        d = b[1][j] - c0 - c1 - c2
        e, g = h*b[2][j] - c1 - 2*c2, h*h*b[3][j] - 2*c2
        c3, c4, c5 = 10*d-4*e+0.5*g, -15*d+7*e-g, 6*d-3*e+0.5*g
        p.append(c0+u*(c1+u*(c2+u*(c3+u*(c4+u*c5)))))
        v.append((c1+u*(2*c2+u*(3*c3+u*(4*c4+u*5*c5)))) / h)
    smooth = u**3 * (10+u*(-15+6*u))
    bank = a[4] + smooth*(b[4]-a[4])
    pitch = math.radians(a[5] + smooth*(b[5]-a[5]))
    yaw = math.atan2(v[0], -v[2]) + math.radians(pan[i] + smooth*(pan[i+1]-pan[i]))
    r = 30.5*math.cos(pitch)
    eye = (p[0]-r*math.sin(yaw), p[1]+30.5*math.sin(pitch), p[2]+r*math.cos(yaw))
    return dict(zip(("x", "y", "z", "cx", "cy", "cz", "speed", "bank"),
                    (*p, *eye, math.hypot(*v), bank)))


def manifest(p, arm):
    meta = json.loads((p/"run.json").read_text())
    key, period, q, mode, tag = meta["spec"].split(":")
    check(mode == "strip" and period in ("0", "1") and q in ("1", "2")
          and re.fullmatch(r"\w+", key) and tag, f"{p}: unexpected spec")
    check((key == "A") == (arm != "B"), f"{p}: expected A, candidate, A in that order")
    check(meta["aircraft"] == "Arc07" and meta["route"] == ROUTE_HASH, f"{p}: non-stock route or aircraft")
    check(re.fullmatch(r"[0-9a-f]{64}", meta["exe"]), f"{p}: missing executable digest")
    check(float((p/"ok").read_text()) > meta["started"], f"{p}: incomplete run")
    log = (p/"log").read_text()
    size = (1536, 1081) if q == "1" else (2853, 2007)
    lib = "hardware" if q == "2" else ("clear_dusk" if period == "1" else "daylight")
    check("test result: ok. 1 passed; 0 failed" in log and "hardware RT • 5038538 triangles" in log
          and f" {lib} {size[0]}x{size[1]} ready=" in log, f"{p}: RT budget, size, program or test mismatch")
    source = STOCK / "proof" / {"A":"AA", "B":"M03stable", "SEA":"AA"}.get(key, key)
    libs = {item.name:sha(item.read_bytes()) for item in source.glob("*.metal")}
    check(meta["libs"] == libs and len(libs) == 7 and lib+".metal" in libs, f"{p}: library manifest mismatch vs {source}")
    meta.update(path=str(p), key=key, period=period, quality=q, lib=lib, size=size,
                expected_proof=int(key not in ("A", "M03stable", "Lake")),
                clear_lines=log.count("211 clear elided mirror"), source=str(source))
    return meta


def records(p, smoke):
    with p.open(newline="") as file:
        reader = csv.DictReader(file)
        rows = {}
        for ix, row in enumerate(reader):
            f = ix - 60
            if smoke and f not in SMOKE:
                continue
            check(f in ALL and None not in row and None not in row.values(), f"{p}: malformed row or extras at {ix}")
            rows[f] = row
            if smoke and f == SMOKE[-1]:
                break
    check(list(rows) == list(SMOKE if smoke else ALL), f"{p}: incomplete timeline")
    return rows


def timeline(paths, metas, smoke, wanted):
    path, pan = route_constants()
    raws = [records(p/"raw.csv", smoke) for p in paths]
    streams = [records(p/"stream.csv", smoke) if (p/"stream.csv").is_file() else None for p in paths]
    rows = {}
    for f, a in raws[0].items():
        marker = 1 + sum(f >= s for s in (207, 347, 467))
        check(a["id"] == f"{marker:02}" and int(a["frame"]) == f and int(a["serial"]) == f+61
              and abs(float(a["t"])-f/30) <= 0.00001, f"bad frame, marker or time at {f}")
        ref = reference(f, path, pan)
        for k, val in ref.items():
            check(abs(float(a[k])-val) < 0.001, f"frozen route drift f={f} {k}: {a[k]} vs {val}")
        check(float(a["gear"]) == 0 and math.isfinite(float(a["agl"])) and math.isfinite(float(a["throttle"]))
              and (f < 0 or abs(float(a["throttle"])-0.57) < 0.005), f"bad flight state f={f}")
        row = {k:a[k] for k in FIELDS}
        row.update(photo=SHOTS.get(f, ""), captured=int(f in wanted))
        for arm, raw, meta, probe in zip(ARM, raws, metas, streams):
            r = raw[f]
            for k in FIELDS:
                check(a[k] == r[k], f"mismatched {k} at f={f} {arm}: {r[k]} vs {a[k]}")
            for k in ("quality", "lib", "period"):
                check(r[k] == meta[k], f"{arm} f={f} {k} inconsistent with run")
            for k in FLAGS:
                check(r[k] in ("0", "1"), f"invalid {k} f={f} {arm}")
                row[arm+"_"+k] = int(r[k])
            proof, skip, planar = (int(r[k]) for k in FLAGS[:3])
            check(proof == meta["expected_proof"] and skip <= proof and planar+skip == int(a["planar"]),
                  f"SEA inconsistent with A f={f} {arm}")
            row[arm+"_allocated"] = int(r["allocated"])
            if probe is not None:
                s = probe[f]
                check(int(s["seq"]) == f+60 and s["pending"] == r["pending"] and s["settle"] == "0",
                      f"unaligned same-pass stream f={f} {arm}")
                for k in STREAM:
                    row[arm+"_"+k] = int(s[k])
        row["pending_AB_split"] = int(row["A_pending"] != row["B_pending"])
        row["pending_AA_split"] = int(row["A_pending"] != row["A2_pending"])
        row["skip_edge"] = row["B_skip"] - rows[f-1]["B_skip"] if f-1 in rows else ""
        rows[f] = row
    if not smoke:
        for arm, meta in zip(ARM, metas):
            count = sum(r[arm+"_skip"] for r in rows.values())
            check(count == meta["clear_lines"], f"{arm}: {count} skips vs {meta['clear_lines']} log clears")
    return rows


def inventory(paths, last):
    sets = [{p.name for p in folder.glob("*.png")} for folder in paths]
    if last is None:
        last = 629 if any(f"frame-{f:04}.png" in s for s in sets for f in range(560,630)) else 559
    wanted = [150, *range(252,277), *range(424,last+1)]
    files = {f"frame-{f:04}.png" for f in wanted} | {s+".png" for s in SHOTS.values()}
    for p, found in zip(paths, sets):
        check(files == found, f"{p}: missing {sorted(files-found)} extra {sorted(found-files)}")
    return wanted


def load(folder, f, size, arm, row):
    name = f"frame-{f:04}.png"
    path = folder/name
    data = path.read_bytes()
    row[arm+"_sha256"] = sha(data)
    if f in SHOTS:
        alias = folder/(SHOTS[f]+".png")
        check(alias.read_bytes() == data, f"{alias} differs from {name}")
    with Image.open(io.BytesIO(data)) as img:
        check(img.format == "PNG" and img.mode == "RGBA" and img.size == size
              and img.n_frames == 1, f"{path}: expected single RGBA PNG {size}")
        img.verify()
    with Image.open(io.BytesIO(data)) as img:
        return np.asarray(img)


def diff(x, y):
    return np.subtract(x, y, dtype=np.int16)


def metrics(delta, prefix, row):
    # Signed adjacent differences of residuals can reach +/-510; never subtract as uint8.
    ad = np.abs(delta)
    m = np.maximum(np.maximum(ad[:,:,0], ad[:,:,1]), ad[:,:,2])
    idx = int(m.argmax())
    peak = int(m.flat[idx])
    y, x = divmod(idx, m.shape[1])
    values = dict(px=int(np.count_nonzero(m)), gt2=int(np.count_nonzero(m>2)),
                  gt8=int(np.count_nonzero(m>8)), gt32=int(np.count_nonzero(m>32)),
                  peak=peak, x=x if peak else "", y=y if peak else "",
                  alpha=int(np.count_nonzero(ad[:,:,3])),
                  mae=round((int(ad.sum())-int(ad[:,:,3].sum()))/(m.size*3),9))
    row.update({prefix+"_"+k:v for k,v in values.items()})
    return m


def compare(ab, aa, prefix, row):
    b = metrics(ab, prefix+"AB", row)
    a = metrics(aa, prefix+"AA", row)
    alt = metrics(diff(ab, aa), prefix+"A2B", row)
    row[prefix+"B_only"] = int(np.count_nonzero((a==0) & (b>0)))
    row[prefix+"B_only_gt8"] = int(np.count_nonzero((a==0) & (b>8)))
    row[prefix+"B_vs_both_gt8"] = int(np.count_nonzero((b>8) & (alt>8)))
    row[prefix+"both_gt8"] = int(np.count_nonzero((a>8) & (b>8)))


def measure(paths, size, indices, rows):
    frames, pairs = [], []
    prev, prev_f = None, None
    for f in indices:
        row = dict(rows[f], file=f"frame-{f:04}.png")
        images = [load(p, f, size, arm, row) for p, arm in zip(paths, ARM)]
        a, b, c = images
        compare(diff(b,a), diff(c,a), "", row)
        frames.append(row)
        if prev_f == f-1:
            pair = dict(rows[f], prev_frame=prev_f, prev_id=rows[prev_f]["id"],
                        prev_B_skip=rows[prev_f]["B_skip"],
                        prev_pending_AB_split=rows[prev_f]["pending_AB_split"],
                        prev_pending_AA_split=rows[prev_f]["pending_AA_split"])
            motion = [diff(img, old) for img, old in zip(images, prev)]
            for arm, delta in zip(ARM, motion):
                metrics(delta, "motion_"+arm, pair)
            compare(diff(motion[1],motion[0]), diff(motion[2],motion[0]), "d", pair)
            pairs.append(pair)
        prev_f, prev = f, images
    return frames, pairs


def summarize(data, prefix):
    out = dict(n=len(data))
    if not data:
        return out
    for label in ("AA", "AB", "A2B"):
        key = prefix+label+"_"
        stats = {k:sum(r[key+k] for r in data) for k in ("px","gt2","gt8","gt32","alpha")}
        stats["nonzero_frames"] = sum(r[key+"px"] > 0 for r in data)
        worst = max(data,key=lambda r:r[key+"peak"])
        stats.update(peak=worst[key+"peak"], frame=int(worst["frame"]) if worst[key+"peak"] else None,
                     x=worst[key+"x"], y=worst[key+"y"])
        out[label] = stats
    for k in ("B_only", "B_only_gt8", "B_vs_both_gt8", "both_gt8"):
        out[k] = sum(r[prefix+k] for r in data)
    out["B_only_gt8_ranges"] = ranges(int(r["frame"]) for r in data if r[prefix+"B_only_gt8"])
    return out


def summarize_groups(data, prefix):
    groups = {"all":data}
    for i,j,label in ((150,150,"01"), (252,276,"02"), (424,466,"03"), (467,629,"04"),
                      (424,504,"03_to_04"), (504,549,"04_climb"), (550,629,"04_exit")):
        groups[label] = [r for r in data if i <= int(r["frame"]) <= j]
    for r in data:
        s = r["B_skip"]
        ab, aa = r["pending_AB_split"], r["pending_AA_split"]
        if prefix:
            s = f'{r["prev_B_skip"]}->{s}'
            ab |= r["prev_pending_AB_split"]
            aa |= r["prev_pending_AA_split"]
        groups.setdefault(f"SEA_{s}", []).append(r)
        groups.setdefault(f"pending_split_AB{ab}_AA{aa}", []).append(r)
        groups.setdefault(f"SEA_{s}_split_AB{ab}_AA{aa}", []).append(r)
    return {k:summarize(v,prefix) for k,v in groups.items()}


def table(path, rows):
    with path.open("x",newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dirs", metavar="DIR", type=Path, nargs="*", help="A candidate repeat-A, in that order")
    parser.add_argument("--end", type=int, choices=[559,629], help="require this final capture (default auto)")
    parser.add_argument("--tag", help="new subdirectory under FX12; default timestamp")
    parser.add_argument("--smoke", action="store_true", help="check only frames 466,467 x 3, skip full-run gates")
    args = parser.parse_args()
    if len(args.dirs) not in (0,3):
        parser.error("expected zero or three directories")
    paths = [p.resolve(strict=True) for p in (args.dirs or DEFAULTS)]
    check(len(set(paths)) == 3, "a repeat must be a separate directory")
    tag = args.tag or datetime.now().strftime("audit-%Y%m%d-%H%M%S-%f")
    check(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*",tag), "invalid tag")
    dst = HOME/tag
    check(not dst.exists(), f"{dst} already exists")
    metas = [manifest(p,arm) for p,arm in zip(paths,ARM)]
    for k in ("exe","period","quality","lib","size"):
        check(all(m[k] == metas[0][k] for m in metas), f"incompatible {k} across runs")
    check(metas[0]["started"] != metas[2]["started"], "duplicate A capture")
    indices = list(SMOKE) if args.smoke else inventory(paths,args.end)
    rows = timeline(paths,metas,args.smoke,set(indices))
    frames, pairs = measure(paths,metas[0]["size"],indices,rows)
    skip = [f for f,r in rows.items() if r["B_skip"]]
    summary = dict(scope="SMOKE_ONLY" if args.smoke else "STRIP_AUDIT", runs=dict(zip(ARM,metas)),
                   tool_sha256=sha(Path(__file__).read_bytes()),
                   captured=ranges(indices), pair_endpoints=ranges(int(r["frame"]) for r in pairs),
                   SEA_skip_raw=ranges(skip), SEA_skip_sampled=ranges(set(skip)&set(indices)),
                   SEA_skip_without_image=ranges(set(skip)-set(indices)),
                   SEA_clear_total_checked=not args.smoke,
                   SEA_edges=[f for f,r in rows.items() if r["skip_edge"]],
                   pending={arm:ranges(f for f,r in rows.items() if r[arm+"_pending"]) for arm in ARM},
                   same_pass_stream={arm:(p/"stream.csv").is_file() for arm,p in zip(ARM,paths)},
                   images=summarize_groups(frames,""), adjacent=summarize_groups(pairs,"d"))
    dst.mkdir()
    table(dst/"timeline.csv",list(rows.values()))
    table(dst/"frames.csv",frames)
    table(dst/"adjacent.csv",pairs)
    (dst/"summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False)+"\n")
    print(dst)
    print(json.dumps({k:summary[k] for k in ("scope","captured","SEA_skip_raw","SEA_skip_without_image","SEA_edges")}))
    print("images",summary["images"]["all"])
    print("adjacent",summary["adjacent"]["all"])


if __name__ == "__main__":
    try:
        run()
    except (ValueError, KeyError, OSError, SyntaxError, csv.Error) as exc:
        sys.exit(f"Audit aborted: {exc}")
