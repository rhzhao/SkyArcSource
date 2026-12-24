"""Offline 28-local pose index. Study GPU work per simulated second, never FPS."""
import argparse
import csv
import json
import math
import re
import statistics
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

HOME = Path(__file__).resolve().parent
LANE = "weather vis lib quality rep slot arm sea".split()
FOCUS = range(234, 274)  # replay.rs uses 234..=273
FULL = range(360)
METRICS = ("encode_ms", "stream.uploads", "stream.upload_us", "stream.upload_charged_bytes",
           "stream.wait_us", "stream.advance_us", "stage.Condensation.f_ms",
           "stage.Survey and flight.f_ms", "stage.Planar reflection.f_ms",
           "gpu_wait_ms", "condensation_coverage")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path, required):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rdr = csv.DictReader(f)
        keys = rdr.fieldnames or []
        require(len(keys) == len(set(keys)) and set(required.split()) <= set(keys),
                f"{path}: invalid header, need {required}")
        for row in rdr:
            require(None not in row and None not in row.values(), f"{path}:{rdr.line_num} malformed")
            yield row


def save(path, rows):
    if not rows:
        return
    with path.open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=dict.fromkeys(k for r in rows for k in r))
        writer.writeheader()
        writer.writerows(rows)


def flag(value):
    return {"true": 1, "false": 0, "1": 1, "0": 0}[str(value).lower()]


def attach(base, raw, sidecars, mode):
    # Validate before filtering by 28. Zero-based seq counts all Stream::advance calls.
    for name in dict.fromkeys(["stream.csv", "stages.csv", *sidecars]):
        path = base / name
        if not path.is_file():
            continue
        stream, stages = name == "stream.csv", name == "stages.csv"
        fields = "seq" if stream else "id repeat stage v_ms f_ms" if stages else "id serial"
        seen = set()
        for pos, extra in enumerate(read(path, fields)):
            serial = (int(extra["seq"]) + 1 if stream
                      else int(extra["repeat" if stages else "serial"]))
            require(1 <= serial <= len(raw), f"{path}: serial {serial} outside raw")
            row = raw[serial-1]
            if stream:
                require(serial == pos + 1, "stream.seq is not consecutive from zero")
                if "pending" in extra and "pending" in row:
                    require(flag(extra["pending"]) == flag(row["pending"]), f"stream.pending mismatch {serial}")
            for k in ("id", "serial", "ms", *LANE):
                if k in extra and k in row:
                    require(extra[k] == row[k], f"{path}: {k} mismatch {serial}")
            if "i" in extra:
                require(int(row["ms"]) == ms(int(extra["i"])), f"{path}: i mismatch {serial}")
            prefix = "stage." + extra["stage"] if stages else path.stem
            require((serial, prefix) not in seen, f"{path}: duplicate {serial} {prefix}")
            seen.add((serial, prefix))
            for k, value in extra.items():
                if k not in ("id", "serial", "repeat", "stage"):
                    row[f"{prefix}.{k}"] = value
        if stream:
            require(len(seen) == len(raw), "stream/raw row count mismatch")
    if mode == "flight" and "skip" not in raw[0] and (base / "log").is_file():
        # 211 raw didn't include SEA decisions. Reject incomplete/misaligned logs.
        matches = re.findall(r"^SEA (\d+) (-?\d+) (\w+) (\d+) skip=(true|false)$",
                             (base / "log").read_text(), re.M)
        if matches:
            require(len(matches) == len(raw), "SEA/raw row count mismatch")
            for row, (*identity, skip) in zip(raw, matches):
                require(identity == [row[k] for k in ("id","ms","arm","slot")], "SEA identity mismatch")
                row["skip"] = skip


def ms(i):
    return (1000 * i + 15) // 30


def get_run(path, sidecars):
    raw = list(read(path, "id ms serial arm gpu_ms"))
    for n, row in enumerate(raw, 1):
        require(int(row["serial"]) == n, f"expected raw.serial={n}")
    poses = [r for r in raw if int(r["id"]) == 28]
    if not poses:
        return [], {}
    require(int(poses[-1]["serial"]) - int(poses[0]["serial"]) + 1 == len(poses),
            "disjoint route 28 blocks")
    base = path.parent
    meta = {"source": str(path), "mode": "unknown", "order": "", "order_slot": ""}
    for directory in (base, base.parent):
        manifest = directory / "inputs.json"
        if not manifest.exists():
            continue
        info = json.loads(manifest.read_text())
        if "spec" in info:
            meta["mode"] = info["spec"].split(":")[1]
        if "order" in info:
            order = info["order"]
            meta.update(mode="flight", order=order)
            if re.fullmatch(r"\d+[A-Z]", base.name):
                slot = int(base.name[:-1])
                require(all(r["arm"] == order[slot] == base.name[-1] for r in poses),
                        "directory/manifest/arm mismatch")
                meta["order_slot"] = slot
        meta["ok_marker"] = int((directory / "ok").exists())
        break
    attach(base, raw, sidecars, meta["mode"])
    meta["probes"] = ",".join(n for n in ("stream.csv","stages.csv",*sidecars)
                               if (base / n).is_file())
    for row in poses:
        t = int(row["ms"])
        i = (30 * t + 500) // 1000
        row["pose_i"] = i if ms(i) == t else None
        if "i" in row:
            require(int(row["i"]) == row["pose_i"], "raw i mismatch")
        gpu = Decimal(row["gpu_ms"])
        require(gpu.is_finite() and gpu > 0, "invalid GPU duration")
    return poses, meta


def describe(rows, metrics):
    gpu = [Decimal(r["gpu_ms"]) for r in rows]
    ranked = sorted(gpu)
    peak = rows[gpu.index(max(gpu))]
    out = dict(n=len(rows), gpu_total_ms=sum(gpu), mean_ms=round(sum(gpu)/len(rows), 6),
               p50_ms=statistics.median(gpu), p95_ms=ranked[math.ceil(.95*len(gpu))-1],
               p99_ms=ranked[math.ceil(.99*len(gpu))-1], max_ms=max(gpu),
               max_i=peak["pose_i"], max_serial=peak["serial"],
               heat="/".join(sorted({r.get("heat", "") for r in rows})))
    for name in ("pending", "skip"):
        if all(name in r for r in rows):
            out[name + "_frames"] = sum(flag(r[name]) for r in rows)
    for name in metrics:
        vals = [Decimal(r[name]) for r in rows if r.get(name, "") != ""]
        if vals:
            require(all(v.is_finite() for v in vals), f"non-finite {name}")
            out[name + "_n"] = len(vals)
            out[name + "_mean"] = round(sum(vals)/len(vals), 6)
            out[name + "_max"] = max(vals)
            if name in ("stream.uploads", "stream.upload_charged_bytes"):
                out[name + "_total"] = sum(vals)
    return out


def analyze(poses, meta, metrics):
    lanes = defaultdict(list)
    for row in poses:
        lanes[tuple(row.get(k, "") for k in LANE)].append(row)
    indices, stats, windows, status = [], [], [], []
    for lane, rows in lanes.items():
        key = {**meta, **dict(zip(LANE, lane))}
        ticks = [r["pose_i"] for r in rows]
        serials = [int(r["serial"]) for r in rows]
        stride = len(lanes)
        note = ""
        if None in ticks:
            note = "off_grid" if all(i is None for i in ticks) else "mixed_grid"
        elif any(b != a+1 for a,b in zip(ticks, ticks[1:])):
            note = "gap_duplicate_or_reversal"
        elif any(b != a+stride for a,b in zip(serials, serials[1:])):
            note = "irregular_slot_stride"
        elif ticks[0] < -60 or ticks[-1] > 359:
            note = "outside_route"
        complete = not note and ticks[0] <= 0 and ticks[-1] == 359
        focus = not note and ticks[0] <= FOCUS.start and ticks[-1] >= FOCUS.stop-1
        key["diagnostic"] = int(not complete or meta["mode"] != "flight" or bool(meta["probes"])
                                or meta.get("ok_marker") != 1 or stride != 1 or ticks[0] != -60
                                or key["quality"] != "2" or key["lib"] != "hardware"
                                or len({r.get("heat") for r in rows}) != 1 or not rows[0].get("heat"))
        status.append(dict(**key, rows=len(rows), first_ms=rows[0]["ms"], last_ms=rows[-1]["ms"],
                           stride=stride, full=int(complete), focus=int(focus), reason=note or "ok"))
        peaks = {}
        if not note:
            observed = [r for r in rows if r["pose_i"] >= 0]
            phases = {}
            if ticks[0] < 0:
                phases["warmup"] = [r for r in rows if r["pose_i"] < 0]
            if observed and ticks != list(FOCUS):
                phases["measured" if complete else "observed_only"] = observed
            if focus:
                phases["focus"] = [r for r in rows if r["pose_i"] in FOCUS]
            if complete:
                phases.update(first200=observed[:6], next300=observed[6:15], steady=observed[15:])
            for phase, group in phases.items():
                scoped = dict(**key, phase=phase)
                summary = dict(**scoped, first_i=group[0]["pose_i"], last_i=group[-1]["pose_i"],
                               **describe(group, metrics))
                if phase in ("measured","observed_only","focus") and len(group) >= 30:
                    ranked = []
                    for start in range(len(group)-29):
                        block = group[start:start+30]
                        a, b = block[0], block[-1]
                        ranked.append(dict(**scoped, first_i=a["pose_i"], last_i=b["pose_i"],
                                           first_ms=a["ms"], last_ms=b["ms"],
                                           first_serial=a["serial"], last_serial=b["serial"],
                                           **describe(block, metrics)))
                    ranked.sort(key=lambda r: (r["gpu_total_ms"], r["first_i"]), reverse=True)
                    best = ranked[0]
                    summary.update(windows=len(ranked), max_gpu_30sum=best["gpu_total_ms"],
                                   window_i=best["first_i"], window_ms=best["first_ms"],
                                   last_window_i=best["last_i"])
                    peaks[phase] = range(best["first_i"], best["first_i"]+30)
                    windows.extend(dict(r, rank=n) for n,r in enumerate(ranked, 1))
                stats.append(summary)
        for r in rows:
            indices.append({**r, **key, "pose_s": "" if r["pose_i"] is None else f'{r["pose_i"]/30:.9f}',
                            "focus": int(r["pose_i"] in FOCUS), "reason": note or "ok",
                            **{"peak_" + k: int(r["pose_i"] in v) for k,v in peaks.items()}})
    return indices, stats, windows, status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path, help="raw.csv files or roots containing raw.csv")
    parser.add_argument("--out", required=True, help="new directory name under SC3")
    parser.add_argument("--attach", action="append", default=[], help="optional sibling CSV with id,serial")
    parser.add_argument("--metric", action="append", default=[], help="additional numeric column, e.g. probe.gpu_wait_ms")
    args = parser.parse_args()
    require(re.fullmatch(r"[A-Za-z0-9_-]+", args.out), "use a new simple output name")
    require(all(re.fullmatch(r"[A-Za-z0-9_-]+\.csv", p) and p != "raw.csv" for p in args.attach),
            "sidecars must be sibling files")
    paths = set()
    for p in args.inputs:
        require(p.exists(), f"missing input {p}")
        paths.update(q.resolve() for q in ([p] if p.is_file() else p.rglob("raw.csv")))
    require(paths, "no raw.csv")
    out = HOME / args.out
    out.mkdir()
    tables = {name: [] for name in ("index","stats","windows","status")}
    errors = 0
    for path in sorted(paths):
        try:
            poses, meta = get_run(path, args.attach)
            if not poses:
                tables["status"].append(dict(source=str(path), reason="no_28"))
                continue
            result = analyze(poses, meta, tuple(dict.fromkeys([*METRICS,*args.metric])))
            for target, rows in zip(tables.values(), result):
                target.extend(rows)
            errors += any(s["reason"] not in ("ok","off_grid") for s in result[-1])
        except (KeyError, ArithmeticError, ValueError, IndexError, OSError) as exc:
            tables["status"].append(dict(source=str(path), reason=f"error: {exc}"))
            errors += 1
    for name, rows in tables.items():
        save(out / f"{name}.csv", rows)
    print(out, {k:len(v) for k,v in tables.items()}, "invalid runs:", errors)
    if errors or not tables["windows"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
