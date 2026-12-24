#!/usr/bin/env python3
"""FX17. Offline fixed-camera time scoring, Build 217 stock Arc07 only."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

# A reviewer may run an independent copy in their own job directory.
HOME = Path(__file__).resolve().parent
ROOT = Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock/run")
BINARY = "10d0bdcc262f82c99ae29f86840a1d530f8e56be766ad0ed888a016a685d2fa8"
# SHA256(canonical JSON of all seven *.metal hashes), pinned from clean AA/Checked.
AA = "8f5d43c23fea7ab4a07bd8950d7f2bf2089d9186a606016ea982a692169e6e5c"
M03 = "e4bd4144a9e6eaa157fb1fa76fc6a5fa5331e908572d4246f68710760ff590ba"
ARMS = {"AA": (AA, 0), "BB": (M03, 1), "M03stable": (M03, 0), "SEA": (AA, 1)}
# Positive savings = ref - test. F places ref on the left and R on the right.
PAIRS = {"B": ("AA", "BB"), "M": ("AA", "M03stable"), "S": ("AA", "SEA"),
         "S_on_M": ("M03stable", "BB"), "M_on_S": ("SEA", "BB")}
NULLS = {"AA": ("AA", "AA"), "BB": ("BB", "BB")}
REQUESTS = {"B": ("Checked", "BBXvsXAA"), "M": ("M03stable", "M03stableXvsXAA"),
            "S": ("SEA", "SEAXvsXAA"), "S_on_M": ("M03stableXvsXBB", "BBXvsXM03stable"),
            "M_on_S": ("SEAXvsXBB", "BBXvsXSEA"), "AA": ("AA",), "BB": ("BBXvsXBB",)}
IDS = (27, 20, 21, 28, 23, 24, 13, 6, 7, 14, 9, 10)
PHOTO_MS = {13: 2500, 6: 2000, 7: 3600, 14: 7850, 9: 2500, 10: 2000}
PIXELS = {2: (2853, 2007), 1: (1536, 1081)}
ORDERS = ("ABBA", "BAAB")
HEADER = "id,ms,weather,vis,lib,quality,rep,slot,arm,frame,serial,heat,gpu_ms,encode_ms,allocated,pending,sea,skip"
MIN_PROCESSES = 2
MIN_REPS = 3
DRIFT_PCT = 10.0


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def shader_hash(data):
    return sha(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())


def decode(name):
    fields = name.split("XvsX") if "XvsX" in name else ["AA", name]
    require(len(fields) == 2, "unknown_pair")
    left, right = fields
    logical = tuple("BB" if a == "Checked" else a for a in fields)
    for pair, arms in {**PAIRS, **NULLS}.items():
        if arms == logical or arms == logical[::-1]:
            direction = "N" if pair in NULLS else "F" if arms == logical else "R"
            return left, right, pair, direction
    raise ValueError("unknown_pair")


def key_info(q, ident):
    leg = (ident - 1) % 14 + 1
    w, h = PIXELS[q]
    return dict(q=q, id=f"{ident:02}", period="dusk" if ident > 14 else "day",
                leg0=leg-1, day_id=f"{leg:02}", dusk_id=f"{leg+14:02}",
                ms=PHOTO_MS[leg], weather=0, vis=0, width=w, height=h, pixels=w*h,
                lib="hardware" if q == 2 else "clear_dusk" if ident > 14 else "daylight")


def validate(name, blobs, audit):
    """One runner invocation is one process. Verify its complete raw stream before use."""
    m = json.loads(blobs["inputs.json"])
    spec = m["spec"]
    variant, mode, quality, ids_text, *suffix = spec.split(":")
    audit.update(spec=spec, binary=m["binary"], aircraft=m["aircraft"])
    require(name == "-".join([variant, mode, quality] + suffix) and mode == "time"
            and quality in ("1", "2") and all(re.fullmatch(r"[A-Za-z0-9_]+", s)
                                               for s in [variant] + suffix), "spec_path")
    require(m["aircraft"] == "Arc07" and m["binary"] == BINARY, "not_stock_replay")
    left, right, pair, direction = decode(variant)
    q = int(quality)
    started, finished = float(m["started"]), float(blobs["ok"])
    require(0 < started < finished < math.inf, "bad_window")
    audit.update(started=started, finished=finished, q=q, pair=pair, direction=direction,
                 left=left, right=right, control_sha=shader_hash(m["control"]),
                 sources_sha=shader_hash(m["sources"]))
    require(m["base"] == left, "wrong_base")
    sea = {}
    for arm, k, source, flag in (("A", left, "control", "left_sea"),
                                ("B", right, "sources", "right_sea")):
        expected, sea[arm] = ARMS["BB" if k == "Checked" else k]
        require(audit[source + "_sha"] == expected, "wrong_" + source)
        require(m[flag] == sea[arm], "wrong_" + flag)
    ids = [int(x) for x in ids_text.split(",")]
    require(all(1 <= x <= 56 for x in ids) and len(ids) == len(set(ids)), "bad_ids")
    w, h = PIXELS[q]
    log = blobs["log"].decode()
    require(re.findall(r"^211 (.+?) init=", log, re.M) == [f"Apple M5 Pro {w}x{h}"],
            "device_pixels")
    require("SkyArc A1 Metal hardware RT" in log and "test result: ok. 1 passed; 0 failed" in log,
            "rt_or_status")
    require(re.findall(r"^211 (\d+) serial=(\d+) ", log, re.M) ==
            [(f"{x:02}", str((i+1)*128)) for i, x in enumerate(ids)], "log_serial")
    rows = csv.DictReader(io.StringIO(blobs["raw.csv"].decode()))
    require(rows.fieldnames == HEADER.split(","), "raw_header")
    selected = defaultdict(list)
    sea_log = []
    count = 0
    for count, row in enumerate(rows, 1):
        pos, idx = divmod(count-1, 128)
        rep, idx = divmod(idx, 32)
        slot, frame = divmod(idx, 8)
        arm = ORDERS[rep % 2][slot]
        require(pos < len(ids) and None not in row, "extra_data")
        ident = ids[pos]
        require((int(row["id"]), int(row["quality"]), int(row["rep"]), int(row["slot"]),
                 row["arm"], int(row["frame"]), int(row["serial"])) ==
                (ident, q, rep, slot, arm, frame+3, count), f"layout@{count}")
        require(row["pending"] == "false" and row["sea"] == str(sea[arm]) and
                row["skip"] in ("0", "1") and int(row["skip"]) <= sea[arm], f"state@{count}")
        heat = int(row["heat"])
        gpu, cpu = float(row["gpu_ms"]), float(row["encode_ms"])
        require(0 < gpu < math.inf and 0 <= cpu < math.inf and heat in range(4)
                and int(row["allocated"]) > 0, f"timing@{count}")
        if sea[arm] and frame == 0:
            value = "true" if row["skip"] == "1" else "false"
            sea_log.append(f"SEA {ident:02} {row['ms']} {arm} {slot} skip={value}")
        if ident not in IDS:
            continue
        info = key_info(q, ident)
        require((int(row["ms"]), row["weather"], row["vis"], row["lib"]) ==
                (info["ms"], "0", "0", info["lib"]), f"pose@{count}")
        selected[ident].append(dict(heat=heat, gpu=gpu, cpu=cpu, skip=int(row["skip"]),
                                    arm=arm, rep=rep, slot=slot, serial=count))
    require(count == 128*len(ids), "truncated")
    require(sea_log == [line for line in log.splitlines() if line.startswith("SEA ")], "skip_log")
    for lib in {key_info(q, ident)["lib"] for ident in selected}:
        require(f"211 loaded {lib} " in log and
                (f"211 reference override {lib}\n" in log) == (left != "AA"), "lib_override")
    require(selected, "out_of_scope")
    audit.update(width=w, height=h, frames=count, focus_ids=" ".join(f"{x:02}" for x in selected))
    return selected


FILES = ("ok", "inputs.json", "log", "raw.csv")
HASH_KEYS = tuple(file.split(".")[0] + "_sha256" for file in FILES)


def snapshot_hashes(data):
    """A prior runs.csv selects names, never alternate paths or stored timings."""
    expected = {}
    for row in csv.DictReader(io.StringIO(data.decode())):
        run = row["run"]
        require(run and run not in expected, "empty or repeated run in snapshot")
        hashes = tuple(row[k] for k in HASH_KEYS)
        require(all(re.fullmatch("[a-f0-9]{64}", h or "") for h in hashes),
                f"incomplete snapshot hashes: {run}")
        expected[run] = hashes
    require(expected, "empty snapshot")
    return expected


def collect(root, expected=None):
    audits, accepted = [], []
    # Only complete directories present at the start. No polling or unsuffixed files.
    markers = sorted(root.glob("*-time-*/ok"))
    if expected is not None:
        markers = [m for m in markers if m.parent.name in expected]
        require({m.parent.name for m in markers} == set(expected), "missing snapshot run or ok")
    for marker in markers:
        path = marker.parent
        audit = dict(run=path.name, status="rejected", reason="")
        audits.append(audit)
        try:
            require(not path.is_symlink() and path.parent == root, "unsafe_path")
            blobs = {}
            for file, key in zip(FILES, HASH_KEYS):
                f = path / file
                require(f.is_file() and not f.is_symlink(), "missing_or_link_" + file)
                blobs[file] = f.read_bytes()
                audit[key] = sha(blobs[file])
            selected = validate(path.name, blobs, audit)
            require(marker.read_bytes() == blobs["ok"], "marker_changed")
            accepted.append((audit, selected))
        except (ValueError, KeyError, OSError, TypeError, AttributeError, OverflowError, csv.Error) as exc:
            audit["reason"] = str(exc)
            if str(exc) in ("unknown_pair", "out_of_scope"):
                audit["status"] = "ignored"
        if expected is not None:
            require(tuple(audit.get(k) for k in HASH_KEYS) == expected[path.name]
                    and audit["reason"] != "marker_changed", f"snapshot input changed: {path.name}")
    return audits, independent(accepted)


def independent(accepted):
    accepted.sort(key=lambda x: (x[0]["started"], x[0]["run"]))
    unique, seen = [], set()
    for audit, selected in accepted:
        audit["status"] = "rejected"
        if audit["raw_sha256"] in seen:
            audit["reason"] = "duplicate_raw"
            continue
        seen.add(audit["raw_sha256"])
        unique.append((audit, selected))
    # run.py serializes all invocations. Two different traces claiming overlapping
    # process lifetimes cannot be used as independent controlled measurements.
    longest = None
    for audit, _ in unique:
        if longest and longest["finished"] > audit["started"]:
            longest["reason"] = audit["reason"] = "overlap"
        if not longest or audit["finished"] > longest["finished"]:
            longest = audit
    for audit, _ in unique:
        if not audit["reason"]:
            audit["status"] = "accepted"
    return [(a, rows) for a, rows in unique if a["status"] == "accepted"]


def quantile(xs, p):
    """Type 7, identical for both arms. These are GPU/encode times, not presents."""
    xs = sorted(xs)
    i = (len(xs)-1)*p
    a = int(i)
    return xs[a] + (i-a)*(xs[math.ceil(i)]-xs[a])


def spread(xs):
    """Conservative percent range relative to the smaller positive timing."""
    return 100*(max(xs)-min(xs))/min(xs)


def split_arms(frames, direction):
    ref = "B" if direction == "R" else "A"
    return [r for r in frames if r["arm"] == ref], [r for r in frames if r["arm"] != ref]


def block(meta, rep, rows):
    slot = [rows[i:i+8] for i in range(0, 32, 8)]
    order = ORDERS[rep % 2]
    reverse = meta["direction"] == "R"
    ref, test = split_arms(rows, meta["direction"])
    heat = sorted({r["heat"] for r in rows})
    skip = [sum(r["skip"] for r in arm) for arm in (ref, test)]
    state = "".join("0" if n == 0 else "1" if n == 16 else "x" for n in skip)
    b = dict(meta, rep=rep, order=order, logical_order=ORDERS[(rep % 2) ^ reverse],
             heat="+".join(map(str, heat)), skip=state,
             ref_skip=skip[0], test_skip=skip[1], n_arm=16)
    for metric in ("gpu", "cpu"):
        values = [median(x[metric] for x in s) for s in slot]
        for i, value in enumerate(values):
            b[f"{metric}{i}"] = value
        for side, arm in zip(("ref", "test"), (ref, test)):
            b[side+"_"+metric] = sum(v for v, a in zip(values, order) if a == arm[0]["arm"])/2
    b.update(drift03_pct=spread((b["gpu0"], b["gpu3"])),
             drift12_pct=spread((b["gpu1"], b["gpu2"])),
             gain=b["ref_gpu"]-b["test_gpu"], cpu_cost=b["test_cpu"]-b["ref_cpu"])
    reasons = []
    if len(heat) != 1:
        reasons.append("heat_change")
    if "x" in state:
        reasons.append("mixed_skip")
    if max(b["drift03_pct"], b["drift12_pct"]) >= DRIFT_PCT:
        reasons.append("drift")
    b.update(valid=int(not reasons), reason="|".join(reasons))
    return b


def grouped(rows, *keys):
    result = defaultdict(list)
    for row in rows:
        result[tuple(row[k] for k in keys)].append(row)
    return result


def med(rows, key):
    values = [r[key] for r in rows if r.get(key) is not None]
    return median(values) if values else None


def maxabs(rows, key):
    return max((abs(r[key]) for r in rows if r.get(key) is not None), default=None)


def process(meta, blocks, frames):
    """One vote per launch and stratum, always 50% per logical order."""
    require(all(b["valid"] and b["run"] == meta["run"] and
                b["heat"] == blocks[0]["heat"] and b["skip"] == blocks[0]["skip"]
                for b in blocks), "inconsistent process stratum")
    p = dict(meta, heat=blocks[0]["heat"], skip=blocks[0]["skip"],
             reps=" ".join(str(b["rep"]) for b in blocks), n_blocks=len(blocks),
             min_gain=min(b["gain"] for b in blocks), max_gain=max(b["gain"] for b in blocks),
             max_slot_drift_pct=max(max(b["drift03_pct"], b["drift12_pct"]) for b in blocks))
    metrics = ("ref_gpu", "test_gpu", "gain", "ref_cpu", "test_cpu", "cpu_cost")
    p["legacy_gain"] = med(blocks, "gain")  # FX15 only, never used for selection
    drifts = []
    for order in ORDERS:
        part = [b for b in blocks if b["logical_order"] == order]
        p[order+"_n"] = len(part)
        for key in metrics:
            p[order+"_"+key] = med(part, key)
        if len(part) > 1:
            for key in ("ref_gpu", "test_gpu"):
                drifts.append(spread([b[key] for b in part]))
    p["dual"] = int(all(p[o+"_n"] for o in ORDERS))
    p["repeat_drift_pct"] = max(drifts, default=None)
    p["order_status"] = "dual" if p["dual"] else "single_order"
    # Paired differences are reduced directly, independently of either arm.
    for key in metrics:
        p[key] = (p["ABBA_"+key] + p["BAAB_"+key])/2 if p["dual"] else None
    p["order_balanced"] = p["gain"]
    p["order_gap_ms"] = abs(p["ABBA_gain"]-p["BAAB_gain"]) if p["dual"] else None
    p["delta_legacy_ms"] = p["gain"]-p["legacy_gain"] if p["dual"] else None
    p["pct"] = p["gain"]*100/p["ref_gpu"] if p["dual"] else None
    p["physical_lr"] = (-1 if p["direction"] == "R" else 1)*p["gain"] if p["dual"] else None
    # Tails retain the original per-arm valid-frame type-7 diagnostic.
    arms = split_arms(frames, p["direction"])
    p["n_arm"] = len(arms[0])
    for side, arm in zip(("ref", "test"), arms):
        p[side+"_skip"] = sum(x["skip"] for x in arm)
    for key, frac in (("p95", .95), ("p99", .99), ("max", 1)):
        a, b = (quantile([x["gpu"] for x in arm], frac) for arm in arms)
        p["ref_"+key], p["test_"+key], p[key+"_cost"] = a, b, b-a
    return p


def analyze(accepted):
    blocks, processes, profiles = [], [], []
    for audit, selected in accepted:
        for ident, rows in selected.items():
            position = (rows[0]["serial"]-1)//128
            meta = dict(key_info(audit["q"], ident), run=audit["run"], pair=audit["pair"],
                        direction=audit["direction"], source_position=1+position,
                        spec_id=audit["spec"].split(":")[3].split(",")[position],
                        focus_position=1+IDS.index(ident))
            bs = [block(meta, i, rows[32*i:32*(i+1)]) for i in range(4)]
            blocks.extend(bs)
            valid = [b for b in bs if b["valid"]]
            for bucket in grouped(valid, "heat", "skip").values():
                reps = {b["rep"] for b in bucket}
                processes.append(process(meta, bucket, [r for r in rows if r["rep"] in reps]))
            # Retain a diagnostic profile of even rejected rows, never feeding it back.
            for scope, sample in (("all", rows), ("valid", [r for r in rows if bs[r["rep"]]["valid"]])):
                for side, arm in zip(("ref", "test"), split_arms(sample, audit["direction"])):
                    for (heat, skip), part in grouped(arm, "heat", "skip").items():
                        variants = (PAIRS if meta["pair"] in PAIRS else NULLS)[meta["pair"]]
                        profile = dict(meta, scope=scope, side=side, variant=variants[int(side=="test")],
                                       physical=part[0]["arm"],
                                       heat=heat, skip=skip, n=len(part))
                        for name in ("cpu", "gpu"):
                            times = [r[name] for r in part]
                            profile[name+"_median"] = median(times)
                            profile[name+"_p95"] = quantile(times, .95)
                            profile[name+"_p99"] = quantile(times, .99)
                            profile[name+"_max"] = max(times)
                        profiles.append(profile)
    return blocks, processes, profiles


def direction(meta, ps, bs):
    """Never replace a missing order with reps from a different process."""
    dual = [p for p in ps if p["dual"]]
    d = dict(meta, n_seen=len({b["run"] for b in bs}), n_valid=len(ps), n_proc=len(dual),
             n_valid_blocks=sum(p["n_blocks"] for p in ps),
             n_dual_blocks=sum(p["n_blocks"] for p in dual),
             n_rejected=sum(1 for b in bs if not b["valid"]),
             sign_min=min((p["min_gain"] for p in ps), default=None),
             process_min=min((p["gain"] for p in dual), default=None),
             process_max=max((p["gain"] for p in dual), default=None),
             process_min_pct=min((p["pct"] for p in dual), default=None),
             observed_gain=med(ps, "legacy_gain"), legacy_gain=med(dual, "legacy_gain"),
             max_abs_block=maxabs([b for b in bs if b["valid"]], "gain"),
             max_abs_process=maxabs(dual, "gain"), max_order_gap_ms=maxabs(dual, "order_gap_ms"),
             n_single_order=len(ps)-len(dual), runs=" ".join(p["run"] for p in dual))
    for key in ("ref_gpu", "test_gpu", "gain", "pct", "order_balanced", "physical_lr", "ref_cpu",
                "test_cpu", "cpu_cost", "p95_cost", "p99_cost", "max_cost",
                "ref_p95", "test_p95", "ref_p99", "test_p99"):
        d[key] = med(dual, key)
    for key in ("cpu_cost", "p95_cost", "p99_cost"):
        d["max_abs_"+key] = maxabs(dual, key)
    for side in ("ref", "test"):
        d[side+"_skip"] = sum(p[side+"_skip"] for p in dual)
    d["n_arm"] = sum(p["n_arm"] for p in dual)
    d["n_negative_orders"] = sum(p[o+"_gain"] < 0 for p in dual for o in ORDERS)
    d["n_orders"] = len(ORDERS)*len(dual)
    d["repeat_drift_pct"] = maxabs(ps, "repeat_drift_pct")
    # Within one camera, compare only equal logical order and physical orientation.
    # Keep both the between-process arm time ranges and the paired-gain ranges.
    drifts, ranges = [], []
    for order in ORDERS:
        group = [p for p in ps if p[order+"_n"]]
        d[order+"_n_proc"] = len(group)
        for k in ("gain", "cpu_cost", "ref_gpu", "test_gpu"):
            d[order+"_"+k] = med(dual, order+"_"+k)
        d[order+"_max_abs_block"] = maxabs([b for b in bs if b["valid"] and
                                             b["logical_order"] == order], "gain")
        for k in ("ref_gpu", "test_gpu", "gain"):
            values = [p[order+"_"+k] for p in group]
            if len(values) >= 2:
                delta = max(values)-min(values)
                d[order+"_"+k+"_range"] = delta
                if k != "gain":
                    d[order+"_"+k+"_drift_pct"] = spread(values)
                    drifts.append(spread(values))
                    ranges.append(delta)
    d["same_order_drift_pct"] = max(drifts, default=None)
    d["same_order_range_ms"] = max(ranges, default=None)
    d["count_ok"] = int(len(dual) >= MIN_PROCESSES and d["n_dual_blocks"] >= MIN_REPS)
    d["drift_ok"] = int(all((d[k] or 0) < DRIFT_PCT for k in
                            ("repeat_drift_pct", "same_order_drift_pct")))
    return d


def present_max(values):
    return max((x for x in values if x is not None), default=None)


def combined(meta, f, r, aa, bb, unstable):
    """The two directions have equal weight, irrespective of process imbalance."""
    s = dict(meta, quality_status="unverified",
             skip_hold=int(bool(meta["skip"]) and (meta["skip"] != "00" or unstable)))
    issues = []
    for label, d in (("F", f), ("R", r), ("AA", aa), ("BB", bb)):
        for key in ("n_proc", "n_single_order", "n_dual_blocks", "n_arm", "ref_skip", "test_skip"):
            s[label+"_"+key] = d.get(key, 0)
        for key in ("gain", "ABBA_gain", "BAAB_gain", "ABBA_max_abs_block", "BAAB_max_abs_block",
                    "cpu_cost", "p95_cost", "p99_cost", "same_order_drift_pct",
                    "same_order_range_ms", "max_abs_block", "max_abs_process",
                    "legacy_gain", "max_order_gap_ms", "runs", "count_ok", "drift_ok"):
            s[label+"_"+key] = d.get(key)
        if not d.get("count_ok"):
            issues.append(label+"_need_processes")
        if d and not d["drift_ok"]:
            issues.append(label+"_same_order_drift")
    aa_max = aa.get("max_abs_block")
    bb_max = bb.get("max_abs_block")
    for label, d in (("F", f), ("R", r)):
        # For a removal on the left the proper 3% denominator is still the
        # reference without that component, now physically on the right.
        base = d.get("ref_gpu")
        s[label+"_ref_gpu"] = base
        s[label+"_pct"] = d.get("pct")
        s[label+"_3pct_ms"] = .03*base if base is not None else None
        s[label+"_floor"] = max(.5, .03*base, aa_max) if base and aa_max is not None else None
        s[label+"_over_floor"] = (int(d["gain"] > s[label+"_floor"])
                                  if s[label+"_floor"] is not None else None)
        if d.get("sign_min") is not None and d["sign_min"] <= 0:
            issues.append(label+"_inconsistent_sign")
        if d.get("process_min_pct") is not None and d["process_min_pct"] <= 3.0:
            issues.append(label+"_process_below_3pct")
        if s[label+"_over_floor"] == 0:
            issues.append(label+"_below_floor")
    for key in ("ref_gpu", "gain", "cpu_cost", "p95_cost", "p99_cost", "max_cost",
                "ABBA_gain", "BAAB_gain", "order_balanced", "legacy_gain"):
        x, y = f.get(key), r.get(key)
        s[key] = (x+y)/2 if x is not None and y is not None else None
    s["pct"] = 100*s["gain"]/s["ref_gpu"] if s["ref_gpu"] else None
    s["half_F_minus_R"] = (f["gain"]-r["gain"])/2 if s["gain"] is not None else None
    s["paired"] = int(s["gain"] is not None)
    s["legacy_half_F_minus_R"] = ((f["legacy_gain"]-r["legacy_gain"])/2
                                  if s["legacy_gain"] is not None else None)
    s["delta_legacy_ms"] = s["gain"]-s["legacy_gain"] if s["paired"] else None
    swap_drifts = []
    for order in ORDERS:
        if s[order+"_gain"] is None:
            continue
        s[order+"_half_F_minus_R"] = (f[order+"_gain"]-r[order+"_gain"])/2
        for k in ("ref_gpu", "test_gpu"):
            delta = spread([f[order+"_"+k], r[order+"_"+k]])
            s[order+"_"+k+"_swap_drift_pct"] = delta
            swap_drifts.append(delta)
    s["swap_drift_pct"] = max(swap_drifts, default=None)
    if swap_drifts and max(swap_drifts) >= DRIFT_PCT:
        issues.append("swap_same_order_drift")
    s["null_lr"] = ((aa["gain"]+bb["gain"])/2 if aa.get("gain") is not None and
                    bb.get("gain") is not None else None)
    s["residual_bias"] = (s["half_F_minus_R"]-s["null_lr"] if s["null_lr"] is not None and
                          s["gain"] is not None else None)
    s["floor"] = (max(.5, .03*s["ref_gpu"], aa_max) if aa_max is not None and
                  s["ref_gpu"] else None)
    # Keep the protocol floor distinct from a conservative sensitivity test
    # using B/B noise and same-order between-launch null timing ranges.
    s["strict_floor"] = (present_max([s["F_floor"], s["R_floor"], bb_max,
                                     aa.get("same_order_range_ms"), bb.get("same_order_range_ms")])
                         if s["floor"] is not None and bb_max is not None else None)
    if s["strict_floor"] is not None:
        if min(f["process_min"], r["process_min"], f["ABBA_gain"], f["BAAB_gain"],
               r["ABBA_gain"], r["BAAB_gain"]) <= s["strict_floor"]:
            issues.append("process_or_order_below_strict_floor")
    if s["floor"] is not None and max(abs(s[k]) for k in
            ("half_F_minus_R", "ABBA_half_F_minus_R", "BAAB_half_F_minus_R")) > s["floor"]:
        issues.append("arm_asymmetry")
    # ON7: flag sensitivity even when a median over launches would mask it.
    warnings = [label+"_order_gap_ge_0.5ms" for label in ("F", "R", "AA", "BB")
                if (s[label+"_max_order_gap_ms"] or 0) >= .5]
    for key in ("cpu_cost", "p95_cost", "p99_cost"):
        noise = present_max([aa.get("max_abs_"+key), bb.get("max_abs_"+key)])
        s[key+"_null_abs"] = noise
        worst = present_max([f.get(key), r.get(key)])
        if worst is not None and worst > 0:
            warnings.append(key + ("_above_null" if noise is not None and worst > noise else "_positive"))
    if unstable:
        issues.append("skip_state_changed")
    if meta.get("bb_mismatch"):
        issues.append("BB_skip_mismatch")
    if s["skip_hold"]:
        issues.append("mirror_hold")
    s["status"] = ("mirror_hold" if s["skip_hold"] else "no_data" if not (f or r)
                   else "hold" if issues else "timing_signal_only")
    s["issues"], s["warnings"] = "|".join(issues), "|".join(warnings)
    return s


def summarize(blocks, processes):
    directions, scores, gaps = [], [], []
    keys = ("q", "id", "heat", "pair", "direction", "skip")
    proc_groups = grouped(processes, *keys)
    block_groups = grouped(blocks, *keys)
    by_camera = grouped(blocks, "q", "id", "heat", "pair", "direction")
    # Heat 0 and 1 form the baseline coverage grid. Other observed levels get
    # their own grid. A heat transition inside a rep appears in blocks.csv only.
    heats = sorted({"0", "1"} | {h for b in blocks for h in b["heat"].split("+")})
    mixed_skip = {(b["q"], b["id"], h, b["pair"]) for b in blocks
                  if "+" in b["heat"] and b["skip"] != "00" for h in b["heat"].split("+")}
    for q in PIXELS:
        for ident in IDS:
            for heat in heats:
                meta = dict(key_info(q, ident), heat=heat)
                cell = (q, meta["id"], heat)
                local = {}
                for pair, names in REQUESTS.items():
                    for ori, spec in zip(("N",) if pair in NULLS else ("F", "R"), names):
                        k = cell + (pair, ori)
                        states = sorted({b["skip"] for b in by_camera[k]})
                        for state in states:
                            data = direction(dict(meta, pair=pair, direction=ori, skip=state),
                                             proc_groups[k+(state,)], block_groups[k+(state,)])
                            directions.append(data)
                            local[pair, ori, state] = data
                        counts = [local[pair, ori, st]["n_proc"] for st in states]
                        n = max(counts, default=0)
                        missing = max(0, MIN_PROCESSES-n)
                        drift = any(not local[pair, ori, st]["drift_ok"] for st in states)
                        if missing or drift or len(states) != 1 or any("x" in st for st in states):
                            gaps.append(dict(meta, pair=pair, direction=ori, spec_name=spec,
                                             n_valid_dual_best_state=n, need_at_least=missing,
                                             observed_states=" ".join(states),
                                             reason="mixed_skip" if len(states) > 1 or
                                             any("x" in st for st in states) else
                                             "no_run" if not states else
                                             "need_dual_processes" if missing else "same_order_drift"))
                aa = local.get(("AA", "N", "00"), {})
                bb_states = [st for p, _, st in local if p == "BB"]
                for pair, (ref, test) in PAIRS.items():
                    states = sorted({st for p, _, st in local if p == pair})
                    for state in states or [""]:
                        f = local.get((pair, "F", state), {})
                        r = local.get((pair, "R", state), {})
                        bb_state = state[1]*2 if state else ""
                        # A B/B control that skipped a reflection cannot set the
                        # no-skip noise for the M-only timing or its tail.
                        bb = local.get(("BB", "N", bb_state), {})
                        unstable = cell+(pair,) in mixed_skip or len(states) > 1
                        mismatch = bool(state and bb_states and bb_states != [bb_state])
                        s = combined(dict(meta, pair=pair, ref=ref, test=test, skip=state,
                                          bb_skip=bb_state, bb_mismatch=int(mismatch),
                                          bb_observed=" ".join(bb_states)), f, r, aa, bb, unstable)
                        scores.append(s)
    return directions, scores, gaps


def mirror_details(processes):
    """All eligible F/R combinations for inspection, never independent votes."""
    keys = ("q", "id", "heat", "pair", "skip")
    rows = []
    for cell, group in grouped((p for p in processes if p["dual"] and p["pair"] in PAIRS),
                               *keys).items():
        by_direction = grouped(group, "direction")
        for f in by_direction[("F",)]:
            for r in by_direction[("R",)]:
                row = dict(zip(keys, cell))
                row.update(F_run=f["run"], R_run=r["run"], diagnostic_only=1,
                           F_gain=f["gain"], R_gain=r["gain"],
                           half_F_minus_R=(f["gain"]-r["gain"])/2)
                for key in ("gain", "ABBA_gain", "BAAB_gain", "ref_gpu", "legacy_gain", "cpu_cost"):
                    row[key] = (f[key]+r[key])/2
                row["delta_legacy_ms"] = row["gain"]-row["legacy_gain"]
                rows.append(row)
    return rows


def requests(gaps):
    """Minimal per-stratum collection templates. Do not schedule or run them."""
    rows = []
    for (q, heat, name), group in grouped(gaps, "q", "heat", "spec_name").items():
        count = max(g["need_at_least"] for g in group)
        for i in range(1, count+1):
            ids = ",".join(g["id"] for g in group if g["need_at_least"] >= i)
            rows.append(dict(q=q, target_heat=heat, spec_name=name, increment=i, ids=ids,
                             template=f"{name}:time:{q}:{ids}:UNIQUE"))
    return rows


def fmt(x):
    return "—" if x is None else f"{x:.3f}"


def summary(audits, blocks, processes, directions, scores, gaps):
    statuses = Counter(r["status"] for r in audits)
    issues = Counter(reason for b in blocks for reason in b["reason"].split("|") if reason)
    observed = [s for s in scores if s["status"] != "no_data"]
    measured = {(s["q"], s["id"]) for s in observed}
    lines = [
        "# FX17 · Build 217 Arc07 离屏定点",
        "",
        f"已完成目录 {len(audits)}，纳入 {statuses['accepted']} 个进程，范围外 {statuses['ignored']}，"
        f"拒收 {statuses['rejected']}。{sum(b['valid'] for b in blocks)}/{len(blocks)} 个 rep 可描述，"
        f"其中双序进程分层记录 {sum(p['dual'] for p in processes)} 条。同进程跨机位不能相加。",
        f"剔除原因按项计 {dict(issues)}。满足保守计时筛选 {sum(s['status']=='timing_signal_only' for s in scores)} 格。"
        "所有格均未验画质、连续飞行和上屏。跳镜格只供诊断。",
        "",
        "## 每机位初证",
        "",
        "单位 ms。正向 F、反向 R 均按参照减候选。CPU 与尾部按候选减参照。"
        "n 为各方向有双序的进程数。门为 max(0.5, 参照的 3%, 同热同机位 A/A 有效 rep 绝对最大值)。"
        "同一进程、热级与跳镜状态内，分别取逻辑 ABBA、BAAB 的配对差中位数，再各占一半。"
        "单序不计方向值。每方向取双序进程中位，F/R 等权，缺向留空。单向过门只供安排复测。"
        "跳镜码按参照、候选排列，1 为跳镜。— 表示缺测。",
        "",
        "|q|热|ID|对照|跳镜|n F/R/AA/BB|F|R|均值|半差|AA 最大|F 门|R 门|CPU F/R|P95 F/R|P99 F/R|状态|",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in observed:
        ns = "/".join(str(s[k+"_n_proc"] or 0) for k in ("F", "R", "AA", "BB"))
        vals = [fmt(s[k]) for k in ("F_gain", "R_gain", "gain", "half_F_minus_R",
                                    "AA_max_abs_block", "F_floor", "R_floor")]
        for k in ("cpu_cost", "p95_cost", "p99_cost"):
            vals.append("/".join(fmt(s[o+"_"+k]) for o in ("F", "R")))
        lines.append("|" + "|".join([str(s["q"]), s["heat"], s["id"], s["pair"], s["skip"],
                                      ns] + vals + [s["status"]]) + "|")
    lines.extend(["", "## 已完成的 x 系列", "",
                  "热级按实测拆分，x 后缀不作为配对依据。机位以原编号列出。", "",
                  "|进程|状态或拒因|热|有效块/总块|双序机位|仅单序机位|",
                  "|---|---|---|---|---|---|"])
    for audit in audits:
        run = audit["run"]
        if not re.search(r"-x[0-9]+(?:-|$)", run):
            continue
        own = [b for b in blocks if b["run"] == run]
        if not own:
            lines.append(f"|{run}|{audit['status']} {audit['reason']}|—|—|—|—|")
        for (heat,), group in grouped(own, "heat").items():
            ps = [p for p in processes if p["run"] == run and p["heat"] == heat]
            counts = [" ".join(p["id"] for p in ps if p["dual"] == dual) or "—" for dual in (1, 0)]
            lines.append(f"|{run}|{audit['status']}|{heat}|{sum(b['valid'] for b in group)}/{len(group)}|"
                         + "|".join(counts) + "|")
    lines.extend(["", "## 同进程两序差至少 0.5 ms 的记录", "",
                  "只作预警。旧值为 FX15 有效 rep 混合中位。R 已换为逻辑顺序。"
                  "逐进程换臂组合见 mirrors.csv，组合共享进程，禁止累计计数。", "",
                  "|进程|热|ID|跳镜|ABBA/BAAB 块数|ABBA|BAAB|绝对差|旧值|等权值|",
                  "|---|---|---|---|---|---|---|---|---|---|"])
    for p in processes:
        if p["dual"] and p["order_gap_ms"] >= .5:
            vals = [fmt(p[k]) for k in ("ABBA_gain", "BAAB_gain", "order_gap_ms", "legacy_gain", "gain")]
            lines.append(f"|{p['run']}|{p['heat']}|{p['id']}|{p['skip']}|{p['ABBA_n']}/{p['BAAB_n']}|"
                         + "|".join(vals) + "|")
    lines.extend(["", "## 同臂校准", "",
                  "负数表示物理右臂较慢。计数按每进程、机位、顺序的中位数描述偏向，不能当独立试次。"
                  "绝对最大值来自所有有效 rep，含仅余单序的进程。", "",
                  "|q|热|ID|校准|跳镜|双序进程|负数/顺序数|左减右 ms|最大绝对差 ms|同序跨进程最大漂移 %|",
                  "|---|---|---|---|---|---|---|---|---|---|"])
    for d in directions:
        if d["pair"] in NULLS:
            lines.append(f"|{d['q']}|{d['heat']}|{d['id']}|{d['pair']}|{d['skip']}|{d['n_proc']}|"
                         f"{d['n_negative_orders']}/{d['n_orders']}|{fmt(d['gain'])}|"
                         f"{fmt(d['max_abs_block'])}|{fmt(d['same_order_drift_pct'])}|")
    lines.extend(["", "## 缺项与复测接口", "",
                  f"按档、热级、机位、方向列出 {len(gaps)} 个待补、漂移或需拆分的格子，详见 `gaps.csv`。"
                  "同一进程可覆盖多个机位。热级由实测决定，不能按目录后缀分配。"
                  "requests.csv 按数量缺口给出模板，UNIQUE 须替换为独有后缀。漂移和跳镜另查，不能靠增加次数自动消除。"])
    for q in PIXELS:
        missing = [f"{i:02}" for i in IDS if (q, f"{i:02}") not in measured]
        lines.append(f"- q{q} 暂无非校准对照的机位为 " + ("、".join(missing) or "无"))
    lines.extend(["", "|对照|F 或校准|R|", "|---|---|---|"])
    for pair, names in REQUESTS.items():
        lines.append(f"|{pair}|{names[0]}|{names[1] if len(names)>1 else '—'}|")
    lines.extend(["", "B 为整组，M 为 M03stable，S 为 SEA，S_on_M 与 M_on_S 为分别在另一项已开时的边际变化。"
                  "单项和边际量不可相加。后续 runner spec 形如 "
                  "`Checked:time:2:27,20,21,28,23,24,13,06,07,14,09,10:next01`，后缀改用唯一 ASCII 字母数字或下划线。"
                  "由主线程安排，FX17 不启动回放。", "",
                  "计时筛选的附加条件、未验项与职责见上一级 report.md。"
                  "详细拒收见 runs.csv，双序和漂移详见 blocks.csv、processes.csv、directions.csv。"
                  "profile.csv 的 all 与 valid 两层有重叠，禁止叠加。scores.csv 逐格给出阻断项和尾部预警。"])
    return "\n".join(lines) + "\n"


def write_csv(path, rows, minimum):
    columns = list(dict.fromkeys(list(minimum) + [k for row in rows for k in row]))
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (round(v, 9) if isinstance(v, float) else v) for k, v in row.items()})


def output_directory(label):
    require(re.fullmatch(r"[\w-][\w.-]{0,79}", label) and label not in (".", ".."),
            "use one label of 1–80 letters, numbers, underscores, dots or dashes")
    path = HOME / label
    path.mkdir(exist_ok=False)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="new label beside this script, never overwrites")
    parser.add_argument("--snapshot", type=Path, help="pin run names and input hashes to a prior runs.csv")
    args = parser.parse_args()
    try:
        require(ROOT.resolve() == ROOT and ROOT.is_dir(), "stock/run unavailable")
        expected = snapshot_hashes(args.snapshot.read_bytes()) if args.snapshot else None
        audits, accepted = collect(ROOT, expected)
        out = output_directory(args.out)
    except (ValueError, OSError, KeyError, csv.Error) as exc:
        parser.error(str(exc))
    blocks, processes, profiles = analyze(accepted)
    directions, scores, gaps = summarize(blocks, processes)
    tables = {"runs": (audits, ["run", "status", "reason"]),
              "blocks": (blocks, ["q", "id", "run", "heat", "pair", "direction", "rep", "valid", "reason"]),
              "processes": (processes, ["q", "id", "run", "heat", "pair", "direction", "skip", "dual", "gain"]),
              "profile": (profiles, ["q", "id", "run", "heat", "pair", "direction", "scope", "side", "skip", "n"]),
              "directions": (directions, ["q", "id", "heat", "pair", "direction", "skip", "n_proc", "gain"]),
              "mirrors": (mirror_details(processes), ["q", "id", "heat", "pair", "skip", "F_run", "R_run", "gain"]),
              "scores": (scores, ["q", "id", "heat", "pair", "skip", "status", "issues", "warnings"]),
              "requests": (requests(gaps), ["q", "target_heat", "spec_name", "increment", "ids", "template"]),
              "gaps": (gaps, ["q", "id", "heat", "pair", "direction", "spec_name", "need_at_least"])}
    for name, (rows, keys) in tables.items():
        write_csv(out / (name+".csv"), rows, keys)
    (out / "summary.md").write_text(summary(audits, blocks, processes, directions, scores, gaps),
                                    encoding="utf-8")
    manifest = dict(build=217, aircraft="Arc07", runner="stock/replay", root=str(ROOT), binary=BINARY,
                    arms=ARMS, pairs=PAIRS, requests=REQUESTS, ids=IDS, pixels=PIXELS,
                    min_processes_per_direction=MIN_PROCESSES, min_reps=MIN_REPS,
                    drift_limit_exclusive_pct=DRIFT_PCT, percentile="type 7", quality="unverified",
                    process_estimator="mean of logical ABBA and BAAB medians within run, q, id, heat, pair, direction, skip",
                    mirror_estimator="equal mean of F and R medians of dual-order processes",
                    noise="max abs valid block per AA/BB stratum, including single-order processes",
                    mirrors_csv="diagnostic combinations only, never independent replicates",
                    score_sha256=sha(Path(__file__).read_bytes()),
                    table_rows={name: len(rows) for name, (rows, _) in tables.items()},
                    output_sha256={p.name: sha(p.read_bytes()) for p in sorted(out.iterdir())})
    # Written last. Consumers should ignore an incomplete directory.
    with (out / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    print(f"{out}   processes={len(accepted)}   rejected={sum(a['status']=='rejected' for a in audits)}"
          f"   timing_signals={sum(s['status']=='timing_signal_only' for s in scores)}   quality=unverified")


if __name__ == "__main__":
    main()
