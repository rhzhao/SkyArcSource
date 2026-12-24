#!/usr/bin/env python3
"""FX19. Offline replay5 pulse analysis, Python 3.9+, --out NEW_DIRECTORY."""
import argparse
import csv
import hashlib
import io
import itertools
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "stock/run"
ORDER = "nccndn"
MODES = dict(n="normal", c="clear", d="direct")
TAG = [f"pulse{k}{c}" for k, c in enumerate(ORDER)]
IDS = (28, 14)
SIZE = {1: (1536, 1081), 2: (2853, 2007)}
TICKS = range(-60, 360)
TOTAL = len(TICKS) * len(IDS)
STAGES = {
    "Condensation": "mist", "Cloud volume": "cloud",
    "Articulated aircraft sunlight": "air", "Foliage sunlight": "trees",
    "Planar reflection": "mirror", "Survey and flight": "main", "Edge AA and grade": "aa"
}
HEAD = {
    "raw.csv": "id,ms,weather,vis,lib,quality,rep,slot,arm,frame,serial,heat,gpu_ms,encode_ms,allocated,pending,sea,skip",
    "pulse.csv": "serial,id,ms,mode,scissor_px,layer_px,pulse0,pulse1,aero0,layer,planar",
    "stages.csv": "id,repeat,stage,v_ms,f_ms,v_start_ms,f_start_ms",
    "stream.csv": ("seq,t_ms,settle,steps,advance_us,disk_read_bytes,wait_us,gen_worker,gen_worker_us,"
                   "gen_inline,gen_inline_us,stale,stale_gen_us,uploads,upload_us,upload_resident_bytes,"
                   "upload_charged_bytes,upload_skipped,upload_failed,rejected,evicted,evicted_bytes,"
                   "requested,queue_full,jobs_in_flight,active,charged_bytes,limit_bytes,pending,stopped")
}
FILES = ["inputs.json", "ok", "checked", "log", *HEAD]
SIGNALS = ("pulse0", "pulse1", "aero0")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(value):
    x = float(value)
    require(math.isfinite(x) and x >= 0, f"invalid measurement {value!r}")
    return x


def uint(value):
    require(value.isascii() and value.isdecimal(), f"invalid unsigned integer {value!r}")
    return int(value)


def records(data, name):
    require(data[name].endswith("\n"), f"truncated last line: {name}")
    f = csv.reader(io.StringIO(data[name]), strict=True)
    fields = HEAD[name].split(",")
    require(next(f, None) == fields, f"bad header: {name}")
    for i, row in enumerate(f, 2):
        require(len(row) == len(fields) and all(row), f"incomplete {name}:{i}")
        yield dict(zip(fields, row))


def metadata(data, q, k):
    meta = json.loads(data["inputs.json"])
    spec = f"AA:stream:{q}:28,14:{TAG[k]}"
    require(meta["spec"] == spec and meta["aircraft"] == "Arc07" and meta["base"] == "AA"
            and meta["left_sea"] == meta["right_sea"] == 0, f"expected {spec} Arc07 AA sea=00")
    hashes = meta["sources"]
    require(meta["control"] == hashes and {"hardware.metal", "daylight.metal", "clear_dusk.metal"} <= hashes.keys()
            and all(re.fullmatch("[a-f0-9]{64}", h) for h in [meta["binary"], *hashes.values()]),
            "source/control/binary manifest")
    end = number(data["ok"])
    require(0 < number(meta["started"]) < end and data["checked"].strip() == str(TOTAL),
            "missing completion or checked count")
    log = data["log"]
    size = "%dx%d" % SIZE[q]
    require("1 passed; 0 failed" in log and f"{size} init=" in log and
            re.findall(r"211 (\d+) serial=(\d+)", log) == [("28", "420"), ("14", "840")],
            "log size, completion or leg order")
    return meta, end


def read_stages(group, p):
    # Stages::finish outputs one contiguous group in attachment order.
    # Optional tree refresh has no corresponding flag in pulse.csv.
    names = [s["stage"] for s in group]
    used = {"cloud", "air", "main", "aa"}
    if p["layer"]:
        used.add("mist")
    if p["planar"]:
        used.add("mirror")
    if "Foliage sunlight" in names:
        used.add("trees")
    require(names == [label for label, key in STAGES.items() if key in used],
            f"missing, duplicate or unexpected stages {names!r}")
    out = {}
    for key in STAGES.values():
        out[key + "_on"] = int(key in used)
        for suffix in ("v_ms", "f_ms", "v_start_ms", "f_start_ms"):
            # Absence means no separate pass, not an observed zero-duration sample.
            out[f"{key}_{suffix}"] = None
    for stage in group:
        for suffix in ("v_ms", "f_ms", "v_start_ms", "f_start_ms"):
            out[f"{STAGES[stage['stage']]}_{suffix}"] = number(stage[suffix])
    return out


def read_stream(line, serial, pending, previous):
    s = {k: (number(v) if k.endswith(("_ms", "_us")) else uint(v)) for k, v in line.items()}
    require(s["seq"] == serial - 1 and s["pending"] == pending and s["t_ms"] > previous["t_ms"],
            "stream.seq/time/pending mismatch")
    require(s["settle"] == s["stopped"] == s["disk_read_bytes"] == s["gen_inline"] == 0
            and s["steps"] == 1 and s["uploads"] <= 2, "stream mode or worker stopped")
    require(s["active"] == previous["active"] + s["uploads"] - s["evicted"] <= 168
            and s["charged_bytes"] == previous["charged_bytes"] + s["upload_charged_bytes"] - s["evicted_bytes"]
            and s["charged_bytes"] <= s["limit_bytes"]
            and s["jobs_in_flight"] == previous["jobs_in_flight"] + s["requested"] - s["gen_worker"],
            "stream residency/job accounting")
    return s


def parse_run(data, q, k):
    meta, end = metadata(data, q, k)
    width, height = SIZE[q]
    raw, pulse, stream = (records(data, f + ".csv") for f in ("raw", "pulse", "stream"))
    stages = itertools.groupby(records(data, "stages.csv"), lambda r: (r["id"], r["repeat"]))
    last = dict(t_ms=-1, active=0, charged_bytes=0, jobs_in_flight=0)
    legs = {ident: {} for ident in IDS}
    mode = MODES[ORDER[k]]
    serial = 0
    for ident in IDS:
        lib = "hardware" if q == 2 else ("clear_dusk" if ident == 28 else "daylight")
        for i in TICKS:
            serial += 1
            ms = round(i * 1000 / 30)
            try:
                r, p, line = next(raw), next(pulse), next(stream)
                keys = dict(serial=str(serial), id=str(ident), ms=str(ms))
                require(all(r[key] == p[key] == v for key, v in keys.items()), "raw/pulse grid mismatch")
                fixed = dict(weather="0", vis="0", lib=lib, quality=str(q), rep="0", slot="0",
                             arm="A", frame="0", sea="0", skip="0")
                require(all(r[key] == v for key, v in fixed.items()) and p["mode"] == mode,
                        "raw protocol or pulse mode mismatch")
                require(r["pending"] in ("true", "false") and r["heat"] in ("0", "1", "2", "3"),
                        "raw.pending or heat")
                gpu = number(r["gpu_ms"])
                require(gpu > 0, "invalid GPU time")
                last = read_stream(line, serial, int(r["pending"] == "true"), last)
                a = {key: number(p[key]) for key in SIGNALS}
                a.update({key: uint(p[key]) for key in ("scissor_px", "layer_px", "layer", "planar")})
                require(a["scissor_px"] <= width*height and a["layer_px"] <= ((width+1)//2)*((height+1)//2)
                        and a["planar"] in (0, 1) and a["layer"] == int(a["layer_px"] > 0)
                        and (not a["layer"] or (mode == "normal" and a["scissor_px"] > 0)),
                        "area/layer/planar mismatch")
                if mode == "clear":
                    require(not any(a[key] for key in (*SIGNALS, "scissor_px")), "clear has pulse or area")
                stage_key, group = next(stages)
                require(stage_key == (str(ident), str(serial)), f"stages.id/repeat {stage_key}")
                times = read_stages(list(group), a)
                legs[ident][i] = dict(q=q, id=ident, run=TAG[k], mode=mode, lib=lib, i=i, ms=ms,
                                      serial=serial, heat=int(r["heat"]), gpu_ms=gpu,
                                      encode_ms=number(r["encode_ms"]), allocated=uint(r["allocated"]),
                                      **a, **last, **times)
            except (ValueError, StopIteration) as exc:
                raise ValueError(f"serial={serial} id={ident} i={i}: {str(exc) or 'truncated'}") from exc
    for name, rows in zip(("raw", "pulse", "stream", "stages"), (raw, pulse, stream, stages)):
        require(next(rows, None) is None, f"extra {name} rows")
    return meta, end, legs


def check_poses(runs):
    for ident in IDS:
        for i in TICKS:
            r = [run[ident][i] for run in runs]
            for field, slots in [("planar", range(6)), ("layer_px", (0, 3, 5)),
                                 *((key, (0, 3, 4, 5)) for key in (*SIGNALS, "scissor_px"))]:
                require(len({r[k][field] for k in slots}) == 1,
                        f"id={ident} i={i} cross-run mismatch: {field}")


def load():
    # No fallback to older datasets or partial cohorts.
    expected = {f"AA-stream-{q}-{tag}" for q in SIZE for tag in TAG}
    actual = {p.name for p in ROOT.glob("AA-stream-[12]-pulse*") if p.is_dir()}
    require(actual == expected, f"missing={sorted(expected-actual)}, unexpected={sorted(actual-expected)}")
    manifest = {}
    protocol = None
    for q in SIZE:
        runs = []
        previous = 0
        for k, tag in enumerate(TAG):
            folder = ROOT / f"AA-stream-{q}-{tag}"
            files = {name: (folder/name).read_bytes() for name in FILES}
            manifest[folder.name] = {name: hashlib.sha256(b).hexdigest() for name, b in files.items()}
            try:
                meta, end, legs = parse_run({n: b.decode() for n, b in files.items()}, q, k)
                if protocol is None:
                    protocol = meta["binary"], meta["sources"]
                require(protocol == (meta["binary"], meta["sources"]), "binary or shader changed")
                require(number(meta["started"]) >= previous, "process order or overlap")
                previous = end
                runs.append(legs)
            except (ValueError, KeyError, TypeError, csv.Error) as exc:
                raise ValueError(f"{folder.name}: {exc}") from exc
        check_poses(runs)
        yield q, runs, manifest


def pct(values, p):
    ordered = sorted(values)
    u = p * (len(ordered)-1)
    i = int(u)
    return ordered[i] + (u-i) * (ordered[min(i+1, len(values)-1)]-ordered[i])


def mean(values):
    return math.fsum(values) / len(values)


def ns(x):
    return round(x["gpu_ms"] * 1e6)


def sums(legs, ticks):
    return [sum(ns(leg[i]) for i in ticks) for leg in legs]


def contrast(x):
    n0, c1, c2, n3, d4, n5 = x
    normal, clear, bracket = (n0+n3)/2, (c1+c2)/2, (n3+n5)/2
    return dict(normal=normal, clear=clear, nc=normal-clear, n0_c1=n0-c1, n3_c2=n3-c2,
                n3_n0=n3-n0, c2_c1=c2-c1, bracket=bracket, direct=d4, nd=bracket-d4,
                n3_d4=n3-d4, n5_d4=n5-d4, n5_n3=n5-n3)


def window_sums(legs, ticks):
    # Integer ns for stable ordering. First pose wins an exact tie.
    for j in range(len(ticks)-29):
        span = ticks[j:j+30]
        x = sums(legs, span)
        yield dict(start=span[0], end=span[-1], **dict(zip(TAG, x)), **contrast(x))


PHASES = {
    "with_warm": TICKS, "warm": range(-60, 0), "leg": range(360),
    "first200": range(6), "next300": range(6, 15), "steady": range(15, 360),
    "before": range(15, 234), "fixed40": range(234, 274), "after": range(274, 360),
    "fixed30_first": range(234, 264), "fixed30_last": range(244, 274)
}
STAGE_METRICS = [key + suffix for key in STAGES.values() for suffix in ("_v_ms", "_f_ms")]
MEANS = ["gpu_ms", "encode_ms", "advance_us", "upload_us", "uploads", "upload_resident_bytes",
         "upload_charged_bytes", "scissor_px", "layer_px", *SIGNALS, *STAGE_METRICS]


def describe(rows):
    gpu = [r["gpu_ms"] for r in rows]
    peak = max(rows, key=ns)
    heat = [r["heat"] for r in rows]
    info = dict(gpu_sum_ms=sum(map(ns, rows))/1e6,
                gpu_p50_ms=pct(gpu, .50), gpu_p95_ms=pct(gpu, .95), gpu_p99_ms=pct(gpu, .99),
                gpu_max_ms=peak["gpu_ms"], peak_i=peak["i"],
                encode_p95_ms=pct([r["encode_ms"] for r in rows], .95),
                heat_start=heat[0], heat_end=heat[-1], **{f"heat{v}_n": heat.count(v) for v in range(4)},
                allocated_peak=max(r["allocated"] for r in rows),
                charged_peak=max(r["charged_bytes"] for r in rows),
                scissor_n=sum(r["scissor_px"] > 0 for r in rows),
                scissor_max_px=max(r["scissor_px"] for r in rows),
                layer_max_px=max(r["layer_px"] for r in rows),
                upload_n=sum(r["uploads"] > 0 for r in rows),
                upload_max_us=max(r["upload_us"] for r in rows))
    for key in ("pending", "uploads", "upload_resident_bytes", "upload_charged_bytes", "upload_us",
                "upload_failed", "upload_skipped", "rejected", "stale", "evicted", "evicted_bytes",
                *(k + "_on" for k in STAGES.values())):
        info[key + "_sum"] = sum(r[key] for r in rows)
    for key in MEANS:
        values = [r[key] for r in rows if r[key] is not None]
        info[key] = math.fsum(values) / len(rows)
        if key in STAGE_METRICS:
            info[key+"_when_on"] = mean(values) if values else None
    return info


def compare(legs, ticks, stats):
    rows = [[leg[i] for leg in legs] for i in ticks]
    paired = [contrast([r["gpu_ms"] for r in row]) for row in rows]
    out = {k + "_ms": v for k, v in contrast([s["gpu_ms"] for s in stats]).items()}
    out.update(nc_sum_ms=out["nc_ms"]*len(rows), nd_sum_ms=out["nd_ms"]*len(rows),
               nc_pct=100*out["nc_ms"]/out["normal_ms"], nd_pct=100*out["nd_ms"]/out["bracket_ms"])
    for name in ("normal", "clear", "bracket", "direct", "nc", "nd"):
        values = [p[name] for p in paired]
        for p in (50, 95, 99):
            out[f"{name}_p{p}_ms"] = pct(values, p/100)
    for name, slots, differences in (("nc", (0, 1, 2, 3), ("n3_n0", "c2_c1")),
                                     ("nd", (3, 4, 5), ("n5_n3",))):
        heat = sorted({row[k]["heat"] for row in rows for k in slots})
        out[name+"_thermal_states"] = "/".join(map(str, heat))
        out[name+"_heat_mismatch_n"] = sum(len({row[k]["heat"] for k in slots}) > 1 for row in rows)
        out[name+"_stream_mismatch_n"] = sum(len({(row[k]["uploads"], row[k]["upload_charged_bytes"],
                                                   row[k]["pending"]) for k in slots}) > 1 for row in rows)
        out[name+"_positive_n"] = sum(r[name] > 0 for r in paired)
        out[name+"_repeat_spread_ms"] = max(abs(out[k+"_ms"]) for k in differences)
        for key in MEANS[1:]:
            out[name+"_"+key] = contrast([s[key] for s in stats])[name]
    return out


def analyze(q, runs, tables):
    for ident in IDS:
        base = dict(q=q, id=ident)
        legs = [run[ident] for run in runs]
        for leg in legs:
            tables["poses"].extend(leg.values())
        for i in TICKS:
            x = [leg[i]["gpu_ms"] for leg in legs]
            tables["paired"].append(dict(**base, i=i, ms=legs[0][i]["ms"],
                                         **dict(zip(TAG, x)), **contrast(x)))
        phases = dict(PHASES)
        windows = list(window_sums(legs, PHASES["leg"]))
        for row in windows:
            tables["windows"].append(dict(**base, start=row["start"], end=row["end"],
                **{key+"_sum_ms": v/1e6 for key, v in row.items() if key not in ("start", "end")}))
        for scope in ("leg", "fixed40"):
            ticks = PHASES[scope]
            pool = [r for r in windows if r["start"] in ticks and r["end"] in ticks]
            peaks = {key: max(pool, key=lambda r: r[key]) for key in (*TAG, "normal", "clear", "bracket", "direct")}
            for key, win in peaks.items():
                phases[f"{scope}_worst30_{key}"] = range(win["start"], win["end"]+1)
            # Independent maximum difference and same-pose costs are distinct estimands.
            for a, b, delta in (("normal", "clear", "nc"), ("bracket", "direct", "nd")):
                x, y = peaks[a], peaks[b]
                independent = x[a]-y[b]
                tables["selection"].append(dict(**base, scope=scope, contrast=delta,
                    a_i=x["start"], b_i=y["start"], a_peak_ms=x[a]/1e6, b_peak_ms=y[b]/1e6,
                    at_a_ms=x[delta]/1e6, at_b_ms=y[delta]/1e6, independent_ms=independent/1e6,
                    at_a_minus_independent_ms=(x[delta]-independent)/1e6,
                    independent_minus_at_b_ms=(independent-y[delta])/1e6,
                    selection_span_ms=(x[delta]-y[delta])/1e6))
            for select, own, hold in ((TAG[0], "n0_c1", "n3_c2"), (TAG[3], "n3_c2", "n0_c1"),
                                      (TAG[1], "n0_c1", "n3_c2"), (TAG[2], "n3_c2", "n0_c1")):
                x = peaks[select]
                tables["holdout"].append(dict(**base, scope=scope, selector=select, start=x["start"],
                    own=own, held=hold, own_sum_ms=x[own]/1e6, held_sum_ms=x[hold]/1e6,
                    own_minus_held_ms=(x[own]-x[hold])/1e6))
        for key in ("normal", "clear", "bracket", "direct", *TAG):
            def score(i):
                cost = [ns(leg[i]) for leg in legs]
                return cost[TAG.index(key)] if key in TAG else contrast(cost)[key]
            ranked = sorted(PHASES["leg"], key=score, reverse=True)[:30]
            phases["top30_"+key] = sorted(ranked)
            for rank, i in enumerate(ranked, 1):
                tables["top30"].append(dict(**base, selector=key, rank=rank, i=i, ms=legs[0][i]["ms"],
                                            gpu_ms=score(i)/1e6, fixed40=int(234 <= i <= 273)))
        for name, ticks in phases.items():
            common = dict(**base, phase=name, n=len(ticks), first=ticks[0], last=ticks[-1],
                          in_fixed40=sum(234 <= i <= 273 for i in ticks))
            stats = [describe([leg[i] for i in ticks]) for leg in legs]
            for tag, info in zip(TAG, stats):
                tables["passes"].append(dict(**common, run=tag, **info))
            tables["contrasts"].append(dict(**common, **compare(legs, ticks, stats)))


def summary(tables):
    lines = ["# FX19 全航段诊断", "",
             "正常对清除取 (N0+N3−C1−C2)/2。正常对直绘取 (N3+N5)/2−D4。正值表示正常更慢。",
             "均为带计数器的 GPU 命令耗时，单位 ms。各分段可重叠。温度为进程热状态枚举。", "",
             "|q|ID|姿态段|N 均值|C 均值|N−C|重复差上限¹|N 两侧均值|D|N−D|热态 NC / ND|",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for x in tables["contrasts"]:
        if x["phase"] in ("warm", "first200", "next300", "steady", "leg", "fixed40",
                          "fixed30_first", "fixed30_last", "leg_worst30_normal", "top30_normal"):
            lines.append("|{q}|{id}|{phase} ({first}…{last})|{normal_ms:.3f}|{clear_ms:.3f}|{nc_ms:+.3f}|"
                         "{nc_repeat_spread_ms:.3f}|{bracket_ms:.3f}|{direct_ms:.3f}|{nd_ms:+.3f}|"
                         "{nc_thermal_states} / {nd_thermal_states}|".format(**x))
    lines += ["", "¹ max(|N3−N0|, |C2−C1|)，仅描述本批波动。top30 是非连续排序，起止仅为边界。", "",
              "## 同姿态与各自选窗的差别", "",
              "每格耗时为连续 30 姿态合计。NC 的 A 和 B 为正常与清除，ND 为两侧正常与直绘。", "",
              "|q|ID|范围|对照|A 起点|B 起点|A 窗差|各自峰差|B 窗差|两窗差值跨度|",
              "|---|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for row in tables["selection"]:
        lines.append("|{q}|{id}|{scope}|{contrast}|{a_i}|{b_i}|{at_a_ms:+.3f}|{independent_ms:+.3f}|"
                     "{at_b_ms:+.3f}|{selection_span_ms:.3f}|".format(**row))
    lines += ["", "## 固定窗和正常组慢窗的逐趟计数", "",
              "固定窗 234…273 和 N0/N3 同姿态均值最慢的连续 30 姿态。片元耗时为每姿态均值，"
              "未执行的独立通道对全窗贡献按 0 计。面积为矩形像素均值，上传为成功次数、驻留字节合计及耗时合计。", "",
              "|q|ID|起止|趟|机影 ms|镜 ms|主 ms|凝结层 ms|层次数|裁剪 px|层 px|上传次 / B / µs|热态 0/1/2/3 次|",
              "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in tables["passes"]:
        if r["phase"] in ("fixed40", "leg_worst30_normal"):
            lines.append("|{q}|{id}|{first}…{last}|{run}|{air_f_ms:.3f}|{mirror_f_ms:.3f}|{main_f_ms:.3f}|"
                         "{mist_f_ms:.3f}|{mist_on_sum}|{scissor_px:.0f}|{layer_px:.0f}|{uploads_sum} / "
                         "{upload_resident_bytes_sum} / {upload_us_sum:.1f}|{heat0_n}/{heat1_n}/{heat2_n}/{heat3_n}|".format(**r))
    lines += ["", "逐趟通道、面积、上传及热态见 passes.csv。配对差见 contrasts.csv。"
              "holdout.csv 按一对选择、另一对复核。direct 仅一趟。不得用于上屏帧率或等画质判定。"]
    return "\n".join(lines) + "\n"


def clean(row):
    return {key: round(value, 8) if isinstance(value, float) else value for key, value in row.items()}


def calculate():
    tables = {key: [] for key in ("poses", "paired", "passes", "windows", "contrasts",
                                  "selection", "holdout", "top30")}
    for q, runs, manifest in load():
        analyze(q, runs, tables)
    return tables, manifest


def write_csv(f, rows):
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(map(clean, rows))


def run(out):
    out = out.resolve()
    require(HERE in out.parents and not out.exists(), f"--out must be a new directory under {HERE}")
    tables, manifest = calculate()
    out.mkdir(parents=True)
    for name, rows in tables.items():
        with (out / (name+".csv")).open("x", newline="") as f:
            write_csv(f, rows)
    (out/"summary.md").write_text(summary(tables))
    evidence = dict(root=str(ROOT), files_sha256=manifest,
                    script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    rows={key: len(rows) for key, rows in tables.items()})
    (out/"complete.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    return evidence["rows"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, type=Path)
    try:
        print(run(ap.parse_args().out))
    except (ValueError, KeyError, TypeError, OSError, csv.Error, OverflowError) as exc:
        sys.exit(f"FX19 REJECT: {exc}")
