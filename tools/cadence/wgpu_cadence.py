#!/usr/bin/env python3
"""Read desktop SkyArc wgpu CPU present-return logs. Python 3.9+, stdlib only."""
import argparse
import csv
import json
import math
import re
import stat
import statistics
import sys
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import NamedTuple

NS = 1_000_000_000
MS = 1_000_000
MHZ_NS = 1000 * NS
SHORT_GAP_CAP_NS = 16_667_000
FIELDS = (
    "version,build,os,run_unix_ns,pid,frame,segment,boundary,queue_dropped,"
    "reference,reference_millihz,budget_ns,present_return_ns,raw_return_gap_ns,submit_gap_ns,"
    "active_interval_ns,cpu_return_fps,jitter_vs_budget_ns,delta_interval_ns,late_ns,missed_slots_est,"
    "before_request_ns,acquire_ns,input_prime_ns,sim_encode_submit_ns,notify_present_ns,"
    "update_elapsed_ns,tick,tick_delta,blend,paused,live,aircraft,preset,route,profile,camera,"
    "period,weather,visibility,rays_requested,hud,msaa,width,height,prime,"
    "reloaded,idle,surface_timeouts,surface_recoveries,discarded_drawables"
).split(",")
SCHEMAS = {"skyarc_wgpu_v1": FIELDS, "skyarc_wgpu_v2": FIELDS + ["reconfigure", "startup"]}
DEVICE = ("gpu_adapter", "gpu_backend", "present_mode")
SCHEMAS["skyarc_wgpu_v3"] = SCHEMAS["skyarc_wgpu_v2"] + [*DEVICE, "run_order", "exit_ns", "stream_stats"]
OTHER = object()
SCENE = ("preset", "route", "profile", "camera", "period", "weather", "visibility",
         "rays_requested", "hud", "msaa", "width", "height", "live")
PHASES = ("before_request", "acquire", "input_prime", "sim_encode_submit", "notify_present")
LABELS = ("请求前", "取帧", "输入与预载", "仿真编码提交", "通知与呈现调用")
COUNTS = ("queue_dropped", "surface_timeouts", "surface_recoveries", "discarded_drawables")
LIMITS = [
    "仅统计 Arc07 桌面 wgpu 的 CPU present() 返回时间。没有实际显示时间、显示丢帧或 GPU 完成证据。",
    "标称刷新率或 60 Hz 备用参考仅用于估算预算。取帧可反映先前排队和同步等待，无法单独定位 GPU 瓶颈。",
    "滚动文件可能已覆盖早期记录，末尾也可能尚未落盘。缺号、队列漏记与估算错过的周期须分开看。",
    "规则周期和卡顿仅为同一连续段的时间模式候选。短段、切换和无记录时段不能据此推断观感。",
    "仿真推进按 120 Hz Tick 和插值估算。没有实际显示或相机轨迹，不能确认观感、硬件光追、T2 或缓存同代发布。",
    "请求前阶段可含取帧超时、弃用输出目标及 4× MSAA 时的退休等待。取帧阶段只测最终成功的请求。",
]


class Sample(NamedTuple):
    n: int
    end: int
    dt: int
    tick: int
    tick_delta: int
    phases: tuple
    slots: int
    sim_ns: int = None
    update_ns: int = None
    submit_ns: int = None


def integer(value):
    if not (value.isascii() and value.isdigit() and len(value) <= 20):
        raise ValueError("invalid integer")
    return int(value)


def note(audit, kind, where=""):
    audit["issues"][kind] += 1
    if where and len(audit["examples"][kind]) < 3:
        audit["examples"][kind].append(where)


def check_path(path):
    """Check ancestors before use, expanding only fixed macOS mount aliases."""
    full = path.absolute()
    if ".." in full.parts:
        raise OSError("parent traversal")
    device = None
    mac = sys.platform == "darwin"
    for component in reversed([full, *full.parents]):
        volume = mac and len(component.parts) == 3 and component.parts[1].lower() == "volumes"
        try:
            info = component.lstat()
        except FileNotFoundError:
            if volume:
                raise OSError("missing volume")
            continue
        if mac and stat.S_ISLNK(info.st_mode):
            # No general resolve() on an untrusted parent. Recheck the whole
            # physical path, including anything below an approved alias.
            link = component.readlink()
            if (info.st_uid == 0 and (component == Path("/tmp")
                    or component == Path("/var") and Path("/var/folders") in (full, *full.parents))):
                target = Path("/private") / component.name
                if link not in (target, target.relative_to("/")):
                    raise OSError("unexpected system link")
            elif (Path.home().parent == Path("/Users")
                  and component == Path.home() / "Documents/Me Projects/SkyArcEngine"):
                target = Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine")
                if link != target:
                    raise OSError("unexpected project link")
            else:
                raise OSError("linked path")
            checked = check_path(target / full.relative_to(component))
            if not target.is_dir():
                raise OSError("missing link target")
            return checked
        if stat.S_ISLNK(info.st_mode) or (getattr(info, "st_file_attributes", 0)
                                        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
            raise OSError("linked path")
        if mac and device is not None and (info.st_dev != device) != volume:
            raise OSError("missing or unexpected mount")
        device = info.st_dev
    if mac and len(full.parts) == 2 and full.name.lower() == "volumes":
        raise OSError("missing volume")
    return full


def inputs(paths, audit):
    seen = set()
    for arg in paths:
        p = Path(arg)
        try:
            p = check_path(p)
            if p.is_dir():
                check_path(p / "Dev-wgpu")
                folder = p / "Dev-wgpu" if (p / "Dev-wgpu").is_dir() else p
                files = sorted(folder.glob("frames-v*-*.csv"))
                if not files:
                    note(audit, "no_slots", folder.name)
            else:
                files = [p]
        except OSError:
            note(audit, "unreadable", p.name)
            audit["input_errors"] += 1
            continue
        for f in files:
            try:
                if not check_path(f).is_file():
                    raise OSError
                key = f.resolve()
            except (OSError, RuntimeError):
                note(audit, "unreadable", f.name)
                audit["input_errors"] += int(f == p)
                continue
            if key in seen:
                note(audit, "repeated_input", f.name)
                continue
            seen.add(key)
            yield f


def parse(line, fields):
    values = next(csv.reader([line.decode("utf-8")], strict=True))
    if len(values) != len(fields) + 1:
        raise ValueError("source or fields")
    row = dict(zip(fields, values[1:]))
    if any("\x1f" in v or "\0" in v for v in values):
        raise ValueError("control character")
    for col in ("version", "build", "os", "aircraft"):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,95}", row[col]):
            raise ValueError("identifier")
    for col in ("boundary", "idle", "reconfigure"):
        if row.get(col) and not re.fullmatch(r"[a-z][a-z0-9_+]{0,63}", row[col]):
            raise ValueError("boundary")
    if "run_order" in row:
        integer(row["run_order"])
        for col in (*DEVICE, "stream_stats"):
            if (not re.fullmatch(r"[A-Za-z0-9 ._+=()|-]{0,384}", row[col])
                    or row[col].lstrip().startswith(("=", "+", "-"))):
                raise ValueError("metadata")
        if values[0] == "recorder_end":
            for col in ("run_unix_ns", "pid", "frame", "segment", "exit_ns", *COUNTS):
                integer(row[col])
            if (not row["boundary"] or integer(row["queue_dropped"]) > integer(row["frame"])
                    or any(row[k] for k in fields[9:32] + fields[33:47] + fields[51:53])):
                raise ValueError("exit fields")
            return row, "\x1f".join(values[1:])
    if values[0] != "cpu_present_return" or row.get("exit_ns") or row.get("stream_stats"):
        raise ValueError("source")
    for col in ("run_unix_ns", "pid", "frame", "segment", "tick", "present_return_ns",
                "budget_ns", "reference_millihz", *COUNTS):
        integer(row[col])
    for col in ("active_interval_ns", "raw_return_gap_ns", "submit_gap_ns", "tick_delta",
                "update_elapsed_ns", "missed_slots_est", "late_ns", *(p + "_ns" for p in PHASES)):
        if row[col]:
            integer(row[col])
    for col in ("jitter_vs_budget_ns", "delta_interval_ns"):
        if row[col]:
            integer(row[col].removeprefix("-"))
    for col in ("cpu_return_fps", "blend"):
        if row[col] and not math.isfinite(float(row[col])):
            raise ValueError("nonfinite")
    rate = int(row["reference_millihz"])
    budget = int(row["budget_ns"])
    if rate <= 0 or budget <= 0 or abs((MHZ_NS + rate // 2) // rate - budget) > 1:
        raise ValueError("reference")
    if int(row["frame"]) <= 0 or int(row["queue_dropped"]) >= int(row["frame"]):
        raise ValueError("frame")
    for col in ("paused", "live", "prime", "reloaded", "rays_requested", "hud", "startup"):
        if row.get(col, "false") not in ("true", "false"):
            raise ValueError("flag")
    if not row["blend"] or not 0 <= float(row["blend"]) <= 1:
        raise ValueError("blend")
    for col in ("reference", *SCENE):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,95}", row[col]):
            raise ValueError("identifier")
    return row, "\x1f".join(values[1:])


def read_slots(paths, audit):
    # Store one compact CSV payload per key. A conflicting frame is quarantined,
    # never chosen by file order, timestamp of the file or slot number.
    groups = defaultdict(dict)
    explicit = set()
    for arg in paths:
        try:
            explicit.add(check_path(Path(arg)))
        except OSError:
            pass  # inputs() reports each rejected argument.
    for p in inputs(paths, audit):
        try:
            with p.open("rb") as src:
                header = src.readline(8192).decode("utf-8-sig").rstrip("\r\n").split(",")
                schema = header[0]
                if schema not in SCHEMAS or header[1:] != SCHEMAS[schema]:
                    note(audit, "unknown_header", p.name)
                    audit["input_errors"] += int(p in explicit)
                    continue
                audit["files"] += 1
                for i, line in enumerate(src, 2):
                    if not line.endswith(b"\n"):
                        note(audit, "truncated_tail", f"{p.name}#{i}")
                        continue
                    try:
                        row, payload = parse(line, header[1:])
                    except (ValueError, csv.Error, StopIteration):
                        note(audit, "invalid_row", f"{p.name}#{i}")
                        continue
                    if row["aircraft"] != "Arc07":
                        if not row.get("exit_ns"):
                            audit["other_aircraft_rows"] += 1
                            payload = OTHER
                    key = (int(row["run_unix_ns"]), int(row["pid"]), schema,
                           row["version"], row["build"], row["os"], row.get("run_order"))
                    n = -1 if row.get("exit_ns") else int(row["frame"])
                    bucket = groups[key]
                    if n not in bucket:
                        bucket[n] = payload
                    elif bucket[n] == payload:
                        audit["identical_overlaps"] += 1
                    elif bucket[n] is not None:
                        bucket[n] = None
                        note(audit, "conflicting_frame", f"{p.name}#{i}")
        except (OSError, UnicodeError):
            note(audit, "unreadable", p.name)
            audit["input_errors"] += int(p in explicit)
    return groups


def ms(ns):
    return round(ns / MS, 6)


def sec(ns):
    return round(ns / NS, 9)


def distribution(ns):
    a = sorted(ns)
    if not a:
        return None
    n = len(a)
    result = {"mean": ms(sum(a) / n), "min": ms(a[0]), "max": ms(a[-1])}
    for q in (1, 50, 95, 99):
        result[f"p{q}"] = ms(a[(n * q + 99) // 100 - 1])
    return result


def worst_second(samples):
    # Min CPU returns in a fully observed (t, t+1s] within this window.
    anchor = samples[0].end - samples[0].dt
    last = samples[-1].end
    best = None
    j = 0
    for i, item in enumerate(samples):
        if anchor + NS > last:
            break
        while j < len(samples) and samples[j].end <= anchor + NS:
            j += 1
        if best is None or j - i < best["returns"]:
            best = {"start_s": sec(anchor), "returns": j - i}
        anchor = item.end
    return best


def periodic(values, trim=None):
    """Shortest repeated shape, in a local block. Filter out drift and trivial noise."""
    med = statistics.median
    floor = max(0.75 * MS, 0.05 * med(values))
    if len(values) < 8 or max(values) - min(values) < floor:
        return None
    for period in range(2, min(12, len(values) // 4) + 1):
        cycles = len(values) // period
        size = cycles * period
        # The robust change at the same phase one cycle later removes a
        # linear drift that could otherwise resemble a short repeating ramp.
        offsets = [values[i] - values[i - period] for i in range(period, size)]
        drift = med(offsets)
        spread = med(abs(d - drift) for d in offsets)
        slope = drift / period
        blocks = []
        for start in range(0, size, period):
            x = [values[start + j] - j * slope for j in range(period)]
            centre = med(x)
            blocks.append([a - centre for a in x])
        template = [med(col) for col in zip(*blocks)]
        amplitude = max(template) - min(template)
        # A phase change larger than the whole template is not a local
        # trend. In particular, a low/low/high/high rhythm is not period 2.
        if amplitude < max(floor, 3 * spread) or abs(drift) >= amplitude:
            continue
        # A small signal needs stronger support, especially when looking for
        # many short repeats in a long, otherwise noisy capture.
        phases = [med(values[i:size:period]) for i in range(period)]
        weak = min(amplitude, max(phases) - min(phases)) < 2 * MS
        tolerance = max(0.08 * MS, 0.1 * amplitude) if weak else max(0.35 * MS, 0.15 * amplitude)
        good = [all(abs(a - b) <= tolerance for a, b in zip(block, template))
                for block in blocks]
        matches = sum(good)
        if matches >= max(4, math.ceil(cycles * (0.9 if weak else 0.8))):
            # Do not claim a neighbouring mode just because most of a long
            # block matches. Keep isolated edge outliers for phase comparison.
            if trim is not None:
                trim.extend(k * period if k >= 2 else 0
                            for k in (good.index(True), good[::-1].index(True)))
            return {"period_frames": period, "cycles": cycles, "matched_cycles": matches,
                    "amplitude_ms": ms(amplitude), "phase_step_mad_ms": ms(spread),
                    "phase_medians_ms": [ms(a) for a in phases], "cycle_ms": ms(sum(phases))}
    return None


def periodic_blocks(samples, lengths=None):
    # Subdivide a mixed block. A switch from a steady rate to a repeating
    # pattern should not turn every slow phase into a separate stall.
    if lengths is None:
        lengths = [s.dt for s in samples]
    per_sample = [None] * len(samples)
    patterns = []

    def detect(start, stop):
        block = lengths[start:stop]
        if len(block) < 8 or max(block) - min(block) < 0.75 * MS:
            return
        trim = []
        model = periodic(block, trim)
        if model is None:
            if len(block) >= 16:
                middle = (start + stop) // 2
                detect(start, middle)
                detect(middle, stop)
            elif max(block) - min(block) >= 6 * MS:
                # A short phase switch can leave a valid four-cycle island
                # next to a partial repeat. Keep only its supported span.
                for size in range(len(block) - 1, 7, -1):
                    for offset in range(len(block) - size + 1):
                        if periodic(block[offset:offset + size]):
                            detect(start + offset, start + offset + size)
                            return
            return
        if any(trim):
            detect(start + trim[0], stop - trim[1])
            return
        p = model["period_frames"]
        stop = start + model["cycles"] * p
        per_sample[start:stop] = [(p, start)] * (stop - start)
        patterns.append(dict(model, first_frame=samples[start].n, last_frame=samples[stop - 1].n))

    starts = list(range(0, len(samples), 120))
    if len(starts) > 1 and len(samples) - starts[-1] < 48:
        starts.pop()
    for start, stop in zip(starts, starts[1:] + [len(samples)]):
        detect(start, stop)
    # Check the gaps around split points with overlapping windows. Only scan
    # unclaimed spans and require a clear change before running extra tests.
    for half in (30, 15, 12):
        for centre in range(half, len(samples) - half + 1, min(half // 2, 15)):
            lo, hi = centre - half, centre + half
            if per_sample[centre]:
                continue
            while lo < centre and per_sample[lo]:
                lo += 1
            while hi > centre and per_sample[hi-1]:
                hi -= 1
            if hi - lo < 8 or any(per_sample[lo:hi]):
                continue
            block = lengths[lo:hi]
            if max(block) - min(block) >= 2 * MS:
                detect(lo, hi)
    patterns.sort(key=lambda p: p["first_frame"])
    # Compare compatible edge samples to like phases without counting
    # incomplete cycles as independent evidence for the pattern.
    for pat in patterns:
        start = pat["first_frame"] - samples[0].n
        stop = pat["last_frame"] - samples[0].n + 1
        phase = pat["phase_medians_ms"]
        tolerance = max(0.35, 0.15 * (max(phase) - min(phase)))
        for i, step in ((start - 1, -1), (stop, 1)):
            while 0 <= i < len(samples) and per_sample[i] is None:
                if abs(ms(lengths[i]) - phase[(i - start) % len(phase)]) > tolerance:
                    break
                per_sample[i] = len(phase), start
                i += step
    for i, step in enumerate(per_sample):
        if step is None:
            if i == 0 or per_sample[i-1][0] != 1:
                start = i
            per_sample[i] = 1, start
    return per_sample, patterns


# Two of the longest modelled periods. Probe one further interval before
# labelling a whole slow stretch, including at an open end of a window.
MAX_BURST = 24


def rate_band(samples, span, refs, base, budget):
    """Estimate a slower local rate without averaging in its own spikes."""
    values = sorted(samples[j].dt for j in span)
    low = values[1]  # allow one isolated return below the slower rate
    band = [v for v in values if abs(v - low) <= low / 6]
    if len(band) < 4:
        return None
    level = statistics.median(band)
    typical = statistics.median(refs)
    if len(span) <= MAX_BURST:
        # Require a stable reference and evidence of a modest rate change.
        # A shorter shoulder needs a distinct spike to justify a second rate.
        ratio = level / typical
        aligned = abs(level - round(level / budget) * budget) <= min(level / 20, budget / 4)
        common = min(abs(ratio - 1.5), abs(ratio - 2)) <= 1 / 12
        if (min(refs) < 0.8 * base or level > (2 + 1 / 12) * base or not (aligned or common)
                or (len(band) < 8 and values[-1] < 1.5 * level)):
            return None
    return level, len(band), typical


def breaks_cycle(samples, high, period):
    """Only split a short phase when strong peaks separate incompatible cycles."""
    if len(high) < 2 or any(j < period or j + period >= len(samples) for j in high):
        return False
    changed = False
    for j in high:
        a, b = samples[j - period].dt, samples[j + period].dt
        if samples[j].dt < 1.5 * max(a, b):
            return False
        changed |= max(a, b) >= 1.25 * min(a, b)
    return changed


def burst_bases(samples, steps, budget, changes=None):
    """Use independent local evidence at each side of a short excursion."""
    n = len(samples)
    floor = 2 * budget - 1  # allow 1 ns rounding for a two-slot interval
    result = {}
    for direction in (1, -1):
        for offset in range(2, n - 1):
            start = offset if direction == 1 else n - 1 - offset
            first = samples[start].dt
            previous = samples[start - direction].dt
            if first < 1.5 * budget or first < 1.25 * previous:
                continue
            # Stop at the next slow group. Across a single normal interval,
            # skip already identified slow returns to get a second witness.
            refs = []
            for k in range(1, min(offset, MAX_BURST + 8) + 1):
                i = start - k * direction
                value = samples[i].dt
                if len(refs) == 1 and i in result and value >= 1.25 * previous:
                    continue
                if len(refs) >= 2 and value >= 1.25 * max(refs) and steps[i][0] == 1:
                    break
                refs.append(value)
                if len(refs) == 8:
                    break
            if len(refs) < 2:
                continue
            base = sorted(refs)[3 * len(refs) // 4]
            # Keep a noisy two-slot plateau together. Admission still uses floor.
            cut = max(1.5 * budget, 1.25 * max(base, previous))
            length = 0
            while (length <= MAX_BURST and offset + length < n
                   and samples[start + direction * length].dt >= cut):
                length += 1
            if length < 2:
                continue
            span = range(start, start + direction * length, direction)
            period = steps[start][0]
            if length >= max(8, period):
                rate = rate_band(samples, span, refs, base, budget)
                if rate:
                    level, support, typical = rate
                    if changes is not None and abs(first - level) <= level / 6:
                        changes.append((span, base, level, support, typical))
                    base = level
                if length > MAX_BURST:
                    continue  # inner excursions still get their own probes
            threshold = max(floor, 1.5 * base, base + 4 * MS)
            high = [j for j in span if samples[j].dt >= threshold]
            if (len(high) < period and all(steps[j][0] == period for j in span)
                    and not breaks_cycle(samples, high, period)):
                continue
            for j in high:
                if j not in result or base < result[j][0]:
                    result[j] = base, threshold
    return result


def slow_intervals(samples, steps, budget, bursts=None, changes=None):
    """Check excess above a leave-one-out median, comparing like phases only."""
    med = statistics.median
    if changes is None:
        changes = []
    if bursts is None:
        bursts = burst_bases(samples, steps, budget, changes)
    # A local phase model may cut off references on the slower side of
    # a change. A long probe must not hide a separately confirmed burst.
    levels = {j: level for span, _, level, _, _ in changes for j in span
              if (len(span) <= MAX_BURST or j not in bursts)
              and abs(samples[j].dt - level) <= level / 6}
    for i, point in enumerate(samples):
        stride, _ = steps[i]
        peers = [samples[j].dt for k in range(-8, 9)
                 if k and 0 <= (j := i + k * stride) < len(samples) and steps[j] == steps[i]]
        if i in bursts:
            base, threshold = bursts[i]
            method = "outside_burst"
        elif len(peers) >= 3:
            base = med(peers)
            spread = med(abs(t - base) for t in peers)
            threshold = base + max(base / 2, 4 * MS, 4 * spread)
            method = "same_phase" if stride > 1 else "local_median"
        else:
            base = max(budget, med(peers)) if peers else budget
            threshold = max(100 * MS, 3 * budget, 1.5 * base)
            method = "short_window"
        if i in levels and levels[i] > base and point.dt >= threshold:
            base = levels[i]
            threshold = max(threshold, 1.5 * base, base + 4 * MS)
            method = "rate_step"
        candidate = point.dt >= threshold
        if not candidate and point.dt < 100 * MS:
            continue
        yield dict(kind="stall" if candidate else "long_interval",
                   frame=point.n, tick=point.tick, time_s=sec(point.end),
                   sim_step_ms=ms(point.sim_ns) if point.sim_ns is not None else None,
                   update_elapsed_ms=ms(point.update_ns) if point.update_ns is not None else None,
                   submit_gap_ms=ms(point.submit_ns) if point.submit_ns is not None else None,
                   interval_ms=ms(point.dt), baseline_ms=ms(base), threshold_ms=ms(threshold),
                   excess_ms=ms(point.dt - base), baseline_method=method,
                   missed_slots_est=point.slots, tick_delta=point.tick_delta,
                   largest_phase=PHASES[point.phases.index(max(point.phases))],
                   phases_ms={k: ms(v) for k, v in zip(PHASES, point.phases)})


def consecutive_stalls(slow):
    groups = []
    for event in slow:
        if event["kind"] != "stall":
            continue
        n = event["frame"]
        if not groups or groups[-1]["last_frame"] + 1 != n:
            groups.append(dict(first_frame=n, duration_ms=0, count=0,
                               start_s=round(event["time_s"] - event["interval_ms"] / 1000, 9)))
        g = groups[-1]
        g["count"] += 1
        g.update(last_frame=n, end_s=event["time_s"],
                 duration_ms=round(g["duration_ms"] + event["interval_ms"], 6))
    return [g for g in groups if g["count"] > 1]


def short_return_shape(samples, points, start):
    """Rescue four short cycles across a block seam only with a second feature."""
    beat = points[start:start + 4]
    p = beat[1].n - beat[0].n
    if not 3 <= p <= 12 or any(b.n - a.n != p for a, b in zip(beat, beat[1:])):
        return False
    offset = beat[0].n - samples[0].n - p + 1
    if offset < 0:
        return False
    shape = [s.dt for s in samples[offset:offset + p]]
    floor = statistics.median(shape) * 1.25
    return (sum(t >= floor for t in shape) >= 2 and
            all(abs(samples[offset + i].dt - shape[i % p]) <= 0.35 * MS
                for i in range(p, 4 * p)))


def clock_sweep(gaps, period):
    return (max(gaps) - min(gaps) > max(MS, 0.01 * period) and
            (all(a <= b for a, b in zip(gaps, gaps[1:])) or all(a >= b for a, b in zip(gaps, gaps[1:]))))


def phase_limit(period):
    return max(period / 50, min(period / 20, SHORT_GAP_CAP_NS // 2))


def phase_bound(times, side):
    """Tight lower (+1) or upper (-1) period bound over all onset pairs."""
    cap = SHORT_GAP_CAP_NS // 2
    hull = deque([0])
    bound = 0 if side == 1 else float("inf")
    for j in range(1, len(times)):
        # A prior onset may be dropped once its successor gives a tighter
        # bound. Test at their joining slope without rounding the times.
        while len(hull) > 1:
            i, k = hull[0], hull[1]
            dx, dy = k - i, times[k] - times[i]
            distance = side * ((times[j] - times[i]) * dx - (j - i) * dy)
            if 100 * distance < max(2 * dy, min(5 * dy, 100 * cap * dx)):
                break
            hull.popleft()
        i = hull[0]
        dt, n = times[j] - times[i], j - i
        # Solve n * P + side * phase_limit(P) = dt for the three pieces.
        fast = 20 * dt / (20 * n + side)
        mid = (dt - side * cap) / n
        slow = 50 * dt / (50 * n + side)
        if side == 1:
            bound = max(bound, min(slow, max(fast, mid)))
        else:
            bound = min(bound, max(slow, min(fast, mid)))
        # Maintain the lower (upper) convex hull. Each index enters once.
        while len(hull) > 1:
            i, k = hull[-2], hull[-1]
            if side * ((times[j] - times[k]) * (k - i) - (times[k] - times[i]) * (j - k)) > 0:
                break
            hull.pop()
        hull.append(j)
    return bound


def phase_energy(errors):
    center = sum(errors) / len(errors)
    variation = sum((e - center)**2 for e in errors)
    earlier = later = peak = 0
    for a, b in zip(errors, errors[1:]):
        change = (b - a)**2
        peak = max(peak, change)
        if b > a:
            later += change
        else:
            earlier += change
    # Each interior offset occurs in two adjacent pairs, each endpoint in one.
    paired = variation - ((errors[0] - center)**2 + (errors[-1] - center)**2) / 2
    return variation, earlier, later, paired, peak


def shared_phase(points, spans, strict=(), rejected=None):
    """Fit one clock, retaining a separate origin and local evidence per burst."""
    groups = []
    numerator = denominator = 0
    for start, last in spans:
        times = [p.end - points[start].end for p in points[start:last + 1]]
        n = len(times)
        gaps = [b - a for a, b in zip(times, times[1:])]
        mean = times[-1] / (n - 1)
        if not 100 * MS <= mean <= 2500 * MS or clock_sweep(gaps, mean):
            return None
        # Scale both centered sums by 12, preserving integer nanoseconds.
        numerator += 6 * sum((2 * i + 1 - n) * t for i, t in enumerate(times))
        denominator += n * (n * n - 1)
        groups.append(times)
    lo = max(100 * MS, max(phase_bound(t, 1) for t in groups))
    hi = min(2500 * MS, min(phase_bound(t, -1) for t in groups))
    if lo > hi:
        return None
    period = min(hi, max(lo, numerator / denominator))
    earlier = later = variation = 0
    corroborating = 0
    for (start, _), times in zip(spans, groups):
        errors = [t - i * period for i, t in enumerate(times)]
        var, neg, pos, paired, peak = phase_energy(errors)
        # Require independent timing or a local check before pooling.
        # A single sharp transition is not a sequence of one-sided jumps.
        if start not in strict and (neg + pos < 1.5 * paired or max(pos, neg) - peak > 2 * min(pos, neg)):
            if rejected is None:
                return None
            rejected.add(start)
        # A single noisy burst must not supply the variation of its peers.
        if neg + pos >= 1.5 * var:
            corroborating += 1
        earlier += neg
        later += pos
        variation += var
    changes = earlier + later
    if (rejected or not variation or 2 * corroborating < len(groups) or changes < 1.5 * variation
            or max(earlier, later) > 2 * min(earlier, later)):
        return None
    return period, len(groups), changes / variation, min(earlier, later) / changes, corroborating


def phase_record(points, start, end, fit, standalone):
    period, bursts, ratio, balance, corroborating = fit
    group = points[start:end]
    errors = [p.end - group[0].end - i * period for i, p in enumerate(group)]
    low, high = min(errors), max(errors)
    gaps = [b.end - a.end for a, b in zip(group, group[1:])]
    hit = recurrence(group[0], group[-1], gaps, group[1].n - group[0].n,
                     (period, phase_limit(period), max(-low, high)), "burst_phase")
    _, neg, pos, paired, peak = phase_energy(errors)
    hit.update(phase_span_ms=ms(high - low), phase_bursts=bursts,
               phase_change_ratio=round(ratio, 6), phase_balance=round(balance, 6),
               phase_corroborating=corroborating,
               phase_local_test="spacing" if standalone else "offsets",
               phase_local_ratio=round((neg + pos) / paired, 6) if paired else None,
               phase_direction_excess_ms2=round((max(pos, neg) - peak - 2 * min(pos, neg)) / MS**2, 6))
    return hit


def supported_width(m, h, r, bursts, *, timed=True):
    """Minimum eligible width under the two streak occupancy screens."""
    def log_choose(n, k):
        return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)

    if len(bursts) < 2:
        return None
    k, w = len(bursts), min(bursts)
    # For k streaks to reach width w, reserve w matches in each of k
    # slots among m-h+1. Also condition on r nonempty streaks, where
    # each already owns one match. Both bounds must be small.
    shuffled = log_choose(m - h + 1, k) + log_choose(m - k*w, h - k*w) - log_choose(m, h)
    clustered = (log_choose(r, k) + log_choose(h - 1 - k*(w - 1), r - 1)
                 - log_choose(h - 1, r - 1))
    # At least two streaks must qualify. Split the scan budget over
    # the possible counts of other streaks (zero through r-2).
    # The wider normalized budget requires extra timing evidence.
    budget = 0.005 * h / m / (2 - 2.0**(2 - r) if timed else 2)
    one_shorter = False
    if k == r and r >= 4:
        # A single shorter burst can hide equal longer ones. Reserve
        # the mass of all common lengths L with 5 <= h-(r-1)*L < L,
        # in any order, before testing either shape.
        ways = r * ((h - 5) // (r - 1) - h // r)
        mass = ways * math.exp(-log_choose(h - 1, r - 1))
        if mass < budget:
            budget -= mass
            one_shorter = bursts.count(max(bursts)) == r - 1
    if max(clustered, shuffled) <= math.log(budget) - (r - k) * math.log(2):
        return w
    return max(bursts) if one_shorter else None


def repeated_spacings(points, by_frame, *, phases=None):
    """Return spacing widths and optionally index recoverable bursts by onset."""
    m = len(points) - 1
    runs = defaultdict(list)
    streaks = Counter()
    i = 0
    while i < m:
        gap = points[i + 1].n - points[i].n
        end = i + 1
        while end < m and points[end + 1].n - points[end].n == gap:
            end += 1
        if by_frame[gap] >= 10:  # two bursts of at least six onsets
            streaks[gap] += 1
            if end - i >= 5:
                runs[gap].append((i, end))
        i = end

    supported = {}
    for gap, spans in runs.items():
        if len(spans) < 2:
            continue
        strict = set()
        narrow = set()
        for i, j in spans:
            group = points[i:j + 1]
            stop, hit = return_run(None, group, 0, 1)
            if stop == len(group) and hit and hit["basis"] == "time_and_frames" and not hit["double_gaps"]:
                # Keep a delayed first sample from increasing its own
                # dispersion allowance when it acts as a witness.
                gaps = [b.end - a.end for a, b in zip(group, group[1:])]
                if steady_return_clock(gaps, min(gaps), len(group)):
                    strict.add(i)
                    if max(gaps) - min(gaps) <= 0.35 * MS:
                        narrow.add(i)
        h, r = by_frame[gap], streaks[gap]
        sizes = [j - i for i, j in spans]
        trials = [(spans, h, r)]
        if len(sizes) == r and r >= 4 and sizes.count(max(sizes)) == r - 1:
            # One shorter burst may identify the shape but it cannot
            # support the longer ones unless it also qualifies for output.
            short = min(sizes)
            if supported_width(m, h, r, sizes):
                trials.append(([(i, j) for i, j in spans if j - i > short], h - short, r - 1))

        for group, matches, total in trials:
            trusted = [j - i for i, j in group if i in strict]
            precise = all(i in narrow for i, _ in group if i in strict)
            width = supported_width(m, matches, total, trusted, timed=precise)
            if width and width == min(trusted):
                supported.setdefault(gap, width)
                if phases is not None:
                    for i, j in group:
                        if i in strict:
                            phases[i] = j + 1, None, True
                if len(trusted) == len(group):
                    break
            if phases is None:
                continue

            sizes = [j - i for i, j in group]
            if supported_width(m, matches, total, sizes) != min(sizes):
                continue
            rejected = set()
            fit = shared_phase(points, group, strict, rejected)
            if rejected:
                # Retry once without the failed bursts. All of their
                # frame gaps still count as background.
                group = [(i, j) for i, j in group if i not in rejected]
                sizes = [j - i for i, j in group]
                if sizes and supported_width(m, matches, total, sizes) == min(sizes):
                    fit = shared_phase(points, group, strict)
            if fit:
                for start, last in group:
                    phases[start] = last + 1, fit, start in strict
                break
    return supported


def ordinary_spacing(histograms, count, stride, frames, period, tolerance):
    """Conservative scan heuristic for a common spacing, not a p-value."""
    n, by_frame, by_time = histograms
    if n < 32 or count >= min(32, n / 2):
        return False
    hits = n
    if frames:
        hits = by_frame[frames] + (by_frame[2 * frames] if stride == 1 else 0)
    if period:
        # A bounded number of 10 ms bins, independent of the recording length.
        targets = (period, 2 * period) if stride == 1 else (period,)
        matching = 0
        for gap in targets:
            lo = int((gap - tolerance) // (10 * MS))
            hi = int((gap + tolerance) // (10 * MS))
            matching += sum(by_time[k] for k in range(lo, hi + 1))
        hits = min(hits, matching)
    # Exclude this run from the background. The first gap selected the model.
    background = (max(0, hits - count + stride) + 1) / (n - count + 2)
    return n * background ** (count - stride - 1) > 0.05


def steady_return_clock(gaps, period, count):
    """Reject sweeps and demand more observations at higher dispersion."""
    half = len(gaps) // 2
    drift = abs(sum(gaps[:half]) - sum(gaps[-half:])) / half
    low, high = min(gaps), max(gaps)
    two_levels = all(min(p - low, high - p) < MS for p in gaps)
    limit = 0.12 if count >= 8 and two_levels else min(0.12, 0.01 * (count - 4))
    return (drift <= max(MS, 0.035 * period)
            and not clock_sweep(gaps, period)
            and high - low <= max(MS, limit * period))


def return_run(samples, points, start, stride, histograms=None, supported=None):
    """Fit a time period and an exact ordinal period in one forward pass.

    A local burst check omits samples and histograms. It cannot use the
    short-shape exception or borrow support from the rest of the window.
    """
    n = len(points)
    seed = range(start + stride, min(n, start + stride + 5))
    ts = statistics.median(points[j].end - points[j - stride].end for j in seed)
    fs = statistics.median(points[j].n - points[j - stride].n for j in seed)
    # A gap between two onsets includes the timing error at both ends.
    eps = min(100 * MS, max(0.04 * ts, min(0.1 * ts, SHORT_GAP_CAP_NS)))
    first = points[start]
    if stride == 1 and start + 6 < n:
        # Avoid absorbing a stray onset immediately before a clean run.
        if (points[start + 1].n - first.n != fs and
                all(points[j].n - points[j - 1].n == fs for j in range(start + 2, start + 7))):
            return start + 1, None
        # If five equal frame gaps end here, the next burst cannot
        # tighten the timing tolerance of this one.
        outside = (points[start + 6].n - points[start + 5].n != fs and
                   all(points[j].n - points[j - 1].n == fs for j in range(start + 1, start + 6)))
        if not outside and all(abs(points[j].end - points[j - 1].end - ts) <= 0.01 * ts
                               for j in range(start + 3, start + 7)):
            eps = min(eps, 0.02 * ts)
            if abs(points[start + 1].end - first.end - ts) > eps:
                return start + 1, None
    lo, hi = 100 * MS, 2500 * MS
    clock = frames = True
    units = doubles = 0
    last_double = -6
    end = start + stride
    for j in range(start + stride, n):
        a, b = points[j - stride], points[j]
        dt, dn = b.end - a.end, b.n - a.n
        if dt > 5000 * MS:
            break
        # Only an isolated interior gap can represent two periods. Never
        # invent an intermediate event, or bridge an actual record boundary.
        f = 1 if dn == fs else 2 if dn == 2 * fs else 0
        t = 2 if dt > 1.5 * ts else 1
        bridge = stride == 1 and j > start + 1 and j + 1 < n and j - last_double >= 5
        match_f = frames and (f == 1 or (f == 2 and bridge and points[j + 1].n - b.n == fs))
        match_t = clock and (t == 1 or (bridge and abs(points[j + 1].end - b.end - ts) <= eps))
        if match_t:
            origin = points[start + (j - start) % stride]
            cycles = units + t if stride == 1 else (j - start) // stride
            elapsed = b.end - origin.end
            # Intersect feasible period ranges for this gap and the accumulated phase.
            lower = max(lo, (dt - eps) / t, (elapsed - eps) / cycles)
            upper = min(hi, (dt + eps) / t, (elapsed + eps) / cycles)
            match_t = lower <= upper
        if not match_t and not match_f:
            break
        if (stride == 1 and clock and frames and j - start >= 6
                and (not match_f or not match_t or t != f)):
            break
        if match_t and match_f and t != f:
            match_t, match_f = t == 1, f == 1
        clock, frames = match_t, match_f
        if clock:
            lo, hi = lower, upper
        step = t if clock else f
        if step == 2:
            doubles += 1
            last_double = j
        units += step
        end = j + 1
    count = end - start
    if count < 6 * stride:
        if not (samples is not None and stride == 1 and count >= 4 and clock and frames and not doubles
                and short_return_shape(samples, points, start)):
            return end, None
    last = points[end - 1]
    if stride == 2:
        units = (count - 1) // 2
    final = points[start + 2 * units] if stride == 2 else last
    mean = (final.end - first.end) / units
    if not 100 * MS <= mean <= 2500 * MS:
        return end, None
    period = min(hi, max(lo, mean))
    if stride == 2:
        # The two phases must be distinct, not a harmonic of equally spaced peaks.
        lead = [points[j + 1].end - points[j].end for j in range(start, end - 1, 2)]
        if min(lead) < 0.56 * mean and max(lead) > 0.44 * mean:
            return end, None
        if 2 * (points[start + 1].n - first.n) == fs:
            frames = False
    gaps = [points[j].end - points[j - stride].end for j in range(start + stride, end)]
    if clock:
        clock = steady_return_clock([d for d in gaps if d <= 1.5 * ts], period, count)
    if count < 6 and not clock:
        return end, None
    if not (clock or frames):
        return end, None
    evidence = "short_shape" if count < 6 else "spacing"
    if histograms is not None and ordinary_spacing(histograms, count, stride, fs if frames else None,
                                                  period if clock else None, eps):
        width = supported.get(fs)
        if not (stride == 1 and frames and clock and not doubles and width and count - 1 >= width
                and steady_return_clock(gaps, min(gaps), count)):
            return end, None
        evidence = "burst_spacing"
    max_error = 0
    if clock:
        steps = 0
        for j, gap in enumerate(gaps, stride):
            steps = j // stride if stride == 2 else steps + (2 if gap > 1.5 * ts else 1)
            origin = points[start + j % stride]
            max_error = max(max_error, abs(points[start + j].end - origin.end - steps * period))
    return end, recurrence(first, last, gaps, fs if frames else None,
                           (period, eps, max_error) if clock else None, evidence,
                           stride=stride, doubles=doubles)


def recurrence(first, last, gaps, fs, clock, evidence, *, stride=1, doubles=0):
    period, eps, max_error = clock or (None, None, None)
    frames = fs is not None
    count = len(gaps) + stride
    units = (count - 1) // stride + doubles
    return dict(kind="cpu_recurrence", frame=first.n, tick=first.tick, time_s=sec(first.end),
                first_frame=first.n, last_frame=last.n, last_time_s=sec(last.end),
                basis="time_and_frames" if clock and frames else "time" if clock else "frames",
                onsets=count, onsets_per_cycle=stride, double_gaps=doubles, cycles=units,
                evidence=evidence,
                period_frames=int(fs) if frames else None,
                period_ms=ms(period) if clock else None,
                time_tolerance_ms=ms(eps) if clock else None,
                max_phase_error_ms=ms(max_error) if clock else None,
                min_cycle_gap_ms=ms(min(gaps)), max_cycle_gap_ms=ms(max(gaps)),
                mean_onset_gap_ms=ms((last.end - first.end) / (count - 1)))


def cpu_recurrences(samples, slow):
    """Within this continuous CPU-return window, use one onset per stall group."""
    points = []
    previous = None
    for event in slow:
        if event["kind"] != "stall":
            continue
        frame = event["frame"]
        if previous != frame - 1:
            points.append(samples[frame - samples[0].n])
        previous = frame
    if len(points) < 4:
        return

    # Once per window, never once per candidate.
    background = {}
    for stride in (1, 2):
        by_frame, by_time = Counter(), Counter()
        if len(points) >= 32:
            for i in range(stride, len(points)):
                a, b = points[i - stride], points[i]
                by_frame[b.n - a.n] += 1
                by_time[(b.end - a.end) // (10 * MS)] += 1
        background[stride] = len(points), by_frame, by_time

    phases = {}
    supported = repeated_spacings(points, background[1][1], phases=phases) if len(points) >= 32 else {}

    def runs(group, stride):
        start = 0
        while start + (4 if stride == 1 else 12) <= len(group):
            end, hit = return_run(samples, group, start, stride, background[stride], supported)
            step = max(start + 1, end - (1 if hit else 5))
            if stride == 1 and phases:
                stop = phases[start][0] if start in phases else 0
                if not hit or end < stop or (end == stop and hit["basis"] == "frames"):
                    # A rejected prefix or double-gap bridge can cover
                    # several valid starts. Emit all of them before stepping.
                    cursor = start
                    for i in range(start, step):
                        if i >= cursor and i in phases:
                            stop, fit, standalone = phases[i]
                            if fit is None:
                                # The entire slice passed independently. Rebuild
                                # its record only if the normal scan skipped it.
                                _, record = return_run(None, group[i:stop], 0, 1)
                                record["evidence"] = "burst_spacing"
                            else:
                                record = phase_record(group, i, stop, fit, standalone)
                            yield i, stop, record
                            cursor = stop - 1
                    if cursor > start:
                        start = max(cursor, step)
                        continue
            if hit:
                yield start, end, hit
            start = step

    # Prefer one onset per cycle. Only try the two-phase model in unclaimed gaps.
    left = 0
    for start, end, event in runs(points, 1):
        for _, _, pair in runs(points[left:start], 2):
            yield pair
        yield event
        left = end
    for _, _, pair in runs(points[left:], 2):
        yield pair


def window_report(samples, run_id, index, segment, scene, reference, events):
    kind, rate, budget = reference
    first, last = samples[0], samples[-1]
    key = f"{run_id}.{index}"
    before = first.end - first.dt
    lengths = [a.dt for a in samples]
    elapsed = sum(lengths)
    steps, patterns = periodic_blocks(samples)
    changes = []
    bursts = burst_bases(samples, steps, budget, changes)
    for span, base, level, support, typical in changes:
        # The edge is the first return at the new rate in chronological order.
        point = samples[span.start if span.step > 0 else span.start + 1]
        events.append(dict(kind="rate_step", run_id=run_id, window_id=key,
                           frame=point.n, tick=point.tick, time_s=sec(point.end),
                           first_frame=samples[min(span)].n, last_frame=samples[max(span)].n,
                           sample_ms=ms(sum(samples[j].dt for j in span)),
                           direction="longer" if span.step > 0 else "shorter",
                           baseline_ms=ms(base), reference_median_ms=ms(typical),
                           level_ms=ms(level), support=support))
    if any(steps[i][0] > 1 for i in bursts):
        # Refit only continuous portions outside the burst. Its own phase
        # structure must not become a baseline for either side.
        patterns = []
        start = 0
        for stop in range(len(samples) + 1):
            if stop < len(samples) and stop not in bursts:
                continue
            if start < stop:
                local, models = periodic_blocks(samples[start:stop])
                steps[start:stop] = [(p, a + start) for p, a in local]
                patterns.extend(models)
            if stop < len(samples):
                steps[stop] = 1, stop
            start = stop + 1
    sim = [s.sim_ns for s in samples]
    _, motion = periodic_blocks(samples, sim)
    for name, models in (("cadence", patterns), ("motion", motion)):
        for pattern in models:
            sample = samples[pattern["first_frame"] - first.n]
            events.append(dict(pattern, kind=name, run_id=run_id, window_id=key,
                               frame=sample.n, time_s=sec(sample.end), tick=sample.tick))
    slow = list(slow_intervals(samples, steps, budget, bursts, changes))
    repeats = list(cpu_recurrences(samples, slow))
    for group in (slow, repeats):
        events.extend(dict(event, run_id=run_id, window_id=key) for event in group)
    phases = {name: distribution(a.phases[i] for a in samples) for i, name in enumerate(PHASES)}
    jump = [abs(a - b) for a, b in zip(lengths, lengths[1:])]
    multiple = round(statistics.median(lengths) / budget)
    regular = (len(lengths) >= 8 and multiple >= 2 and
               sum(abs(t - multiple * budget) <= 0.05 * budget for t in lengths)
               >= 0.9 * len(lengths))
    return dict(
        run_id=run_id, window_id=key, segment=segment, scene=dict(zip(SCENE, scene)),
        first_frame=first.n, last_frame=last.n, start_s=sec(before), end_s=sec(last.end),
        first_tick=first.tick, last_tick=last.tick, intervals=len(samples), duration_s=sec(elapsed),
        reference=kind, reference_millihz=rate, budget_ms=ms(budget),
        cpu_return_fps=round(len(samples) * NS / elapsed, 3),
        interval_ms=distribution(lengths), adjacent_abs_delta_ms=distribution(jump),
        submit_gap_ms=distribution(s.submit_ns for s in samples if s.submit_ns is not None),
        update_elapsed_ms=distribution(s.update_ns for s in samples),
        sim_step_ms=distribution(sim),
        sim_step_abs_delta_ms=distribution(abs(a - b) for a, b in zip(sim, sim[1:])),
        sim_minus_return_ms=distribution(s.sim_ns - s.dt for s in samples),
        sim_abs_error_ms=distribution(abs(s.sim_ns - s.dt) for s in samples),
        sim_unchanged=sum(t == 0 for t in sim), motion_patterns=motion,
        phases_ms=phases, worst_1s=worst_second(samples),
        over_budget=sum(t > budget for t in lengths),
        at_least_100ms=sum(t >= 100 * MS for t in lengths),
        missed_slots_est=sum(s.slots for s in samples),
        regular_slots=multiple if regular else None,
        late_ms=distribution(max(t - budget, 0) for t in lengths),
        tick_unchanged=sum(s.tick_delta == 0 for s in samples),
        stall_candidates=sum(e["kind"] == "stall" for e in slow), patterns=patterns,
        stall_clusters=consecutive_stalls(slow),
        **({"cpu_recurrence_count": len(repeats)} if repeats else {}),
    )


def pose_ticks(row):
    # session.rs interpolates the two latest states at 120 Hz. With only
    # the first state available both sample endpoints are the same tick.
    tick = int(row["tick"])
    return tick if tick <= 1 else tick - 1 + float(row["blend"])


def analyse_run(key, rows, run_id, report):
    stamp, pid, schema, version, build, os_name, order = key
    audit, events, windows = report["audit"], report["events"], report["windows"]
    counts, transitions = Counter(), Counter()
    current = []
    previous = None
    configs = set()
    window_start = len(windows)
    all_dt = []
    first_n = last_n = None
    device = {}
    other = prefix = 0
    terminal = rows.pop(-1, None)
    # Older writers subtracted pairs of Instants before converting to ns.
    # Integer truncation can lose 1 ns per subtraction, up to 4 across 5 phases.
    tolerance = int(schema != "skyarc_wgpu_v3")

    def finish():
        if current:
            windows.append(window_report(current, run_id, len(windows) - window_start + 1,
                                         prior_segment, prior_scene, prior_ref, events))
            current.clear()

    for n in sorted(rows):
        payload = rows[n]
        if payload is None:
            continue
        if payload is OTHER:
            other += 1
            counts["other_aircraft_frames"] += 1
            continue
        r = dict(zip(SCHEMAS[schema], payload.split("\x1f")))
        if not device:
            device = {k: r.get(k) for k in DEVICE}
        scene = tuple(r[k] for k in SCENE)
        ref = (r["reference"], int(r["reference_millihz"]), int(r["budget_ns"]))
        segment = int(r["segment"])
        end, tick = int(r["present_return_ns"]), int(r["tick"])
        raw = int(r["raw_return_gap_ns"] or 0)
        active = int(r["active_interval_ns"] or 0)
        counts.update({k: int(r[k]) for k in COUNTS})
        counts["rows"] += 1
        info = {"frame": n, "time_s": sec(end), "tick": tick, "run_id": run_id}
        why = r["boundary"]
        gap = 0
        if previous is None:
            first_n = n
            prefix = n - 1 - other
            if prefix:
                why = why or "retained_start"
                info["earlier_frames_unavailable"] = prefix
            else:
                why = why or ("aircraft_change" if other else "start")
        else:
            gap = n - last_n - 1 - other
            if gap:
                counts["gap_frames"] += gap
                counts["gap_events"] += 1
                info["gap_frames"] = gap
                queued = int(r["queue_dropped"])
                info["unattributed_missing"] = max(0, gap - queued)
                info["recorded_boundary"] = why
                if queued > gap:
                    note(audit, "queue_count_mismatch", f"{run_id}#{n}")
                why = ("queue_gap" if queued == gap else "queue_count_mismatch" if queued > gap
                       else "mixed_gap" if queued else "missing_records")
            elif other:
                why = why or "aircraft_change"
            elif end <= prior_end or abs(end - prior_end - raw) > tolerance:
                why = why or "clock_or_gap_mismatch"
                note(audit, "inconsistent_time", f"{run_id}#{n}")
            if not other and prior_ref != ref:
                counts["reference_changes"] += 1
                info.update(from_reference=prior_ref[0], to_reference=ref[0],
                            from_millihz=prior_ref[1], to_millihz=ref[1],
                            from_budget_ms=ms(prior_ref[2]), to_budget_ms=ms(ref[2]))
                why = why or "reference_change"
            if not other and prior_scene != scene:
                info["scene_changes"] = [k for k, a, b in zip(SCENE, prior_scene, scene) if a != b]
                why = why or "scene_change"
            if segment != prior_segment:
                why = why or "segment_change"
            if tick < prior_tick:
                why = why or "tick_reset"
            if previous["paused"] == "true" and r["paused"] != "true":
                why = why or "resume"
            if previous["idle"] == "unfocused" and not r["idle"]:
                why = why or "focus_regained"
        if other:
            info["other_aircraft_frames"] = other
            other = 0
        # Also protect early v2 files whose recovery marker did not cut the
        # segment and v1 files whose second frame or prime spans were active.
        if n <= 2 or r.get("startup") == "true":
            why = why or "startup"
        if int(r["surface_recoveries"]):
            info["surface_recoveries"] = int(r["surface_recoveries"])
            why = why or "surface_recovery"
        if int(r["queue_dropped"]):
            info["queue_dropped"] = int(r["queue_dropped"])
            why = why or "queue_gap"
        if r["reloaded"] == "true" or r.get("reconfigure") or r["prime"] == "true":
            why = why or "reload_or_prime"
        if r["paused"] == "true" or r["idle"]:
            why = why or r["idle"] or "paused"
        if not r["update_elapsed_ns"]:
            why = why or "no_update"
        if not active:
            why = why or "not_active"
        if not why and pose_ticks(r) < pose_ticks(previous):
            note(audit, "pose_regression", f"{run_id}#{n}")
            why = "pose_regression"

        if not why:
            phases = tuple(int(r[k + "_ns"] or -1) for k in PHASES)
            if min(phases) < 0 or abs(sum(phases) - active) > 4 * tolerance or active != raw:
                note(audit, "inconsistent_phases", f"{run_id}#{n}")
                why = "inconsistent_phases"
            elif sum(phases) != active or active != end - prior_end:
                counts["clock_rounding_adjusted"] += 1
                active = end - prior_end
        if int(r["surface_timeouts"]) or int(r["discarded_drawables"]):
            events.append(dict(info, kind="receipt", surface_timeouts=int(r["surface_timeouts"]),
                               discarded_drawables=int(r["discarded_drawables"]),
                               raw_gap_ms=ms(raw) if r["raw_return_gap_ns"] else None,
                               before_request_ms=ms(int(r["before_request_ns"])) if r["before_request_ns"] else None,
                               acquire_ms=ms(int(r["acquire_ns"])) if r["acquire_ns"] else None,
                               window_id=None if why else f"{run_id}.{len(windows) - window_start + 1}"))
        if why:
            finish()
            transitions[why] += 1
            if r["boundary"] or why not in ("paused", "unfocused", "occluded", "not_active") or info.get("gap_frames"):
                events.append(dict(info, kind="boundary", reason=why,
                                   raw_gap_ms=ms(raw) if r["raw_return_gap_ns"] else None,
                                   idle=r["idle"], reconfigure=r.get("reconfigure", "")))
        else:
            slots = max(0, (active * ref[1] + MHZ_NS // 2) // MHZ_NS - 1)
            if str(slots) != r["missed_slots_est"]:
                note(audit, "slot_count_recomputed", f"{run_id}#{n}")
            if str(tick - prior_tick) != r["tick_delta"]:
                note(audit, "tick_delta_recomputed", f"{run_id}#{n}")
            step = round((pose_ticks(r) - pose_ticks(previous)) * NS / 120)
            current.append(Sample(n, end, active, tick, tick - prior_tick, phases, slots,
                                  step, int(r["update_elapsed_ns"]), int(r["submit_gap_ns"])
                                  if r["submit_gap_ns"] else None))
            all_dt.append(active)
            configs.add((scene, ref))
        previous, prior_scene, prior_ref, prior_segment = r, scene, ref, segment
        last_n, prior_end, prior_tick = n, end, tick
    finish()
    win = windows[window_start:]
    exit_reason = None
    other_exit = False
    if terminal:
        r = dict(zip(SCHEMAS[schema], terminal.split("\x1f")))
        other_exit = r["aircraft"] != "Arc07"
        if other_exit and first_n is None:
            return
        n = int(r["frame"])
        if n < max(rows, default=0) or (last_n and int(r["exit_ns"]) < prior_end):
            note(audit, "inconsistent_exit", f"{run_id}#{n}")
            terminal = None
            other_exit = False
    if terminal:
        exit_reason = r["boundary"]
        if not device:
            device = {k: r[k] for k in DEVICE}
        pending = {k: int(r[k]) for k in COUNTS}
        counts.update(pending)
        gap = n - (last_n or 0) - other
        queued = pending["queue_dropped"]
        if gap:
            counts["gap_frames"] += gap
            counts["gap_events"] += 1
        if gap != queued:
            note(audit, "missing_tail_records" if gap > queued else "queue_count_mismatch",
                 f"{run_id}#{n}")
        events.append(dict(kind="exit", run_id=run_id, frame=n, other_aircraft_exit=other_exit,
                           gap_frames=gap, unattributed_missing=max(0, gap - queued),
                           reason=exit_reason, time_s=sec(int(r["exit_ns"])), idle=r["idle"],
                           stream_stats=None if other_exit else r["stream_stats"] or None, **pending))
    if first_n is None and not terminal:
        return
    comparable = len(configs) == 1
    report["runs"].append(dict(
        run_id=run_id, run_unix_ns=str(stamp), pid=pid, version=version, build=build,
        os=os_name, input_schema=schema, aircraft="Arc07", rows=counts["rows"],
        first_frame=first_n, last_frame=last_n, unavailable_prefix=prefix,
        run_order=order, exit_reason=exit_reason, other_aircraft_exit=other_exit, device=device,
        other_aircraft_frames=counts["other_aircraft_frames"],
        clock_rounding_adjusted=counts["clock_rounding_adjusted"],
        windows=len(win), mixed_settings=len(configs) > 1, configurations=len(configs),
        active_intervals=len(all_dt), active_s=sec(sum(all_dt)),
        cpu_return_fps=round(len(all_dt) * NS / sum(all_dt), 3) if comparable else None,
        interval_ms=distribution(all_dt) if comparable else None,
        excluded_rows=dict(transitions), reference_changes=counts["reference_changes"],
        gap_frames=counts["gap_frames"], gap_events=counts["gap_events"],
        missed_slots_est=sum(w["missed_slots_est"] for w in win),
        stall_candidates=sum(w["stall_candidates"] for w in win),
        **{k: counts[k] for k in COUNTS}))


def analyse(paths):
    paths = list(paths)
    audit = dict(files=0, identical_overlaps=0, other_aircraft_rows=0, input_errors=0,
                 issues=Counter(), examples=defaultdict(list))
    groups = read_slots(paths, audit)
    report = dict(schema="skyarc.wgpu_cadence.v1", backend="wgpu_cpu_present_return",
                  status="ok", audit=audit, runs=[], windows=[], events=[], limits=LIMITS[:])
    if any(key[2] == "skyarc_wgpu_v1" for key in groups):
        report["limits"].append("v1 仅作旧日志参考，未完整记录失焦和重配置。")
    for index, key in enumerate(sorted(groups, key=lambda k: (int(k[-1] or k[0]), k)), 1):
        analyse_run(key, groups.pop(key), f"r{index}", report)
    row_issues = audit["issues"].keys() - {"repeated_input", "no_slots"}
    if row_issues or any(r["unavailable_prefix"] or r["gap_frames"] or r["queue_dropped"]
                         or (r["input_schema"] == "skyarc_wgpu_v3" and not r["exit_reason"])
                         for r in report["runs"]):
        report["status"] = "partial"
        report["limits"].append("记录有缺失、校验异常或 v3 尚无有效终结行。请核对 audit、各会话缺号及退出标记。")
    report["events"].sort(key=lambda e: (int(e["run_id"][1:]), e["frame"], e["kind"] == "exit", e["kind"]))
    if not audit["files"] or audit["input_errors"]:
        report["status"] = "invalid_input"
    elif not report["windows"]:
        report["status"] = "no_intervals"
    return report


def summary(report, top):
    runs, windows, events = report["runs"], report["windows"], report["events"]
    audit = report["audit"]
    lines = [
        "# Arc07 桌面 Dev wgpu 的 CPU 返回节奏",
        "",
        "记录 CPU 端 present() 返回、更新入参和提交间隔。按 Tick 和插值估计推进。秒数从各自记录器启动算起。",
        f"状态 {report['status']}，读取 {audit['files']} 文件，{len(runs)} 会话，"
        f"{len(windows)} 连续段，{sum(w['intervals'] for w in windows)} 个有效间隔。"
        f"合并了 {audit['identical_overlaps']} 条相同副本，跳过 {audit['other_aircraft_rows']} 条其他机型。",
    ]

    def section(title, items, describe):
        if not items:
            return
        lines.extend(["", f"## {title}（共 {len(items)}）", ""])
        lines.extend("- " + describe(x) for x in items[:top])
        if top is not None and len(items) > top:
            lines.append(f"\n其余 {len(items) - top} 项见完整导出。")

    def describe_run(r):
        if r["mixed_settings"]:
            rate = "跨配置，分段列出"
        elif not r["active_intervals"]:
            rate = "无有效间隔"
        else:
            rate = f"CPU 返回率 {r['cpu_return_fps']:.2f}/s"
        frames = f"帧 {r['first_frame']}–{r['last_frame']}" if r['rows'] else "没有成功返回记录"
        device = " / ".join(value for value in r["device"].values() if value)
        identity = f"设备与呈现请求 {device}。" if device else ""
        exit_status = r["exit_reason"] or "未记录"
        if r["other_aircraft_exit"]:
            exit_status += "（其他机型退出，计数含会话末尾待写事件）"
        return (f"{r['run_id']} · {r['version']} 构建 {r['build']} / {r['os']} / PID {r['pid']}，"
                f"{frames}，有效 {r['active_intervals']} 个间隔共 "
                f"{r['active_s']:.3f} s，{rate}。开头不可见 {r['unavailable_prefix']} 帧，"
                f"段间及末尾缺号 {r['gap_frames']}，队列漏记 {r['queue_dropped']}，两者可能重合。"
                f"其他机型已知帧号 {r['other_aircraft_frames']}。{identity}循环退出标记 {exit_status}。"
                f"超时 {r['surface_timeouts']}，恢复 {r['surface_recoveries']}，"
                f"弃用输出目标 {r['discarded_drawables']}，参考切换 {r['reference_changes']}，"
                f"估计错过 {r['missed_slots_est']} 个标称周期，卡顿候选 {r['stall_candidates']} 次。")

    def describe_window(w):
        interval = w["interval_ms"]
        acq = w["phases_ms"]["acquire"]
        before = w["phases_ms"]["before_request"]
        submit = f"{w['submit_gap_ms']['p95']:.3f} ms" if w["submit_gap_ms"] else "未记录"
        jump = w["adjacent_abs_delta_ms"]
        one = w["worst_1s"]
        delta = f"{jump['p95']:.3f} ms" if jump else "样本不足"
        minimum = (f"完整一秒内最少返回 {one['returns']} 次（从 {one['start_s']:.3f} s 起）"
                   if one else "本段不足一秒")
        slot = f"约每 {w['regular_slots']} 个标称周期返回一次。" if w["regular_slots"] else ""
        return (f"{w['window_id']} 帧 {w['first_frame']}–{w['last_frame']}，"
                f"{w['start_s']:.3f}–{w['end_s']:.3f} s，{w['reference']} "
                f"{w['reference_millihz'] / 1000:g} Hz，CPU 返回率 {w['cpu_return_fps']:.2f}/s，"
                f"{minimum}。间隔 p50/p95/p99/最大 "
                f"{interval['p50']:.3f}/{interval['p95']:.3f}/{interval['p99']:.3f}/{interval['max']:.3f} ms，"
                f"相邻间隔变动绝对值 p95 为 {delta}。请求前 p95/最大 {before['p95']:.3f}/{before['max']:.3f} ms，"
                f"取帧 p95/最大 {acq['p95']:.3f}/{acq['max']:.3f} ms。"
                f"超预算 {w['over_budget']}/{w['intervals']}，超额 p95/最大 "
                f"{w['late_ms']['p95']:.3f}/{w['late_ms']['max']:.3f} ms。"
                f"提交间隔 p95 为 {submit}，传入更新的时长 p95 为 {w['update_elapsed_ms']['p95']:.3f} ms，"
                f"估计推进 p50/p95 为 {w['sim_step_ms']['p50']:.3f}/{w['sim_step_ms']['p95']:.3f} ms，"
                f"与 CPU 返回间隔的绝对偏差 p95 为 {w['sim_abs_error_ms']['p95']:.3f} ms。"
                f"本段有 {w['at_least_100ms']} 个间隔达到 100 ms。Tick 未变 {w['tick_unchanged']} 次。{slot}")

    def describe_stall(e):
        phases = "，".join(f"{label} {e['phases_ms'][name]:.3f}" for name, label in zip(PHASES, LABELS))
        return (f"{e['window_id']} 帧 {e['frame']}，{e['time_s']:.6f} s，Tick {e['tick']} "
                f"变化 {e['tick_delta']}，间隔 {e['interval_ms']:.3f} ms，"
                f"基线 {e['baseline_ms']:.3f} ms（{e['baseline_method']}），"
                f"估计错过 {e['missed_slots_est']} 个标称周期。分段耗时（ms）为{phases}。")

    def describe_recurrence(e):
        checks = []
        if e["period_ms"] is not None:
            checks.append(f"按返回时差约 {e['period_ms']:.3f} ms，"
                          f"最大相位偏差 {e['max_phase_error_ms']:.3f} ms")
        if e["period_frames"] is not None:
            checks.append(f"按返回序号 {e['period_frames']} 帧")
        if e["evidence"] == "short_shape":
            checks.append("短样本，仅有局部轮廓支持")
        if e["evidence"] == "burst_spacing":
            checks.append("相同返回序号间距在本段多次成组出现，各支持串分别通过时间校验")
        if e["evidence"] == "burst_phase":
            checks.append(f"相同返回序号间距按起点相位补充判断，{e['phase_bursts']} 串共用周期，"
                          f"本串相位跨度 {e['phase_span_ms']:.3f} ms")
        if e["double_gaps"]:
            checks.append(f"{e['double_gaps']} 处双倍间距，不能据此推断丢帧")
        return (f"{e['window_id']} 帧 {e['first_frame']}–{e['last_frame']}，"
                f"{e['time_s']:.6f}–{e['last_time_s']:.6f} s。"
                f"{e['onsets']} 个慢组起点，每轮 {e['onsets_per_cycle']} 个。"
                + "，".join(checks) + "。"
                f"同相位起点间距 {e['min_cycle_gap_ms']:.3f}–{e['max_cycle_gap_ms']:.3f} ms。")

    def describe_transition(e):
        items = [e.get("reason", e["kind"])]
        if e.get("raw_gap_ms") is not None:
            items.append(f"原始间隔 {e['raw_gap_ms']:.3f} ms")
        if e.get("before_request_ms") is not None:
            items.append(f"请求前 {e['before_request_ms']:.3f} ms")
        if e.get("acquire_ms") is not None:
            items.append(f"成功取帧 {e['acquire_ms']:.3f} ms")
        if "from_millihz" in e:
            items.append(f"{e['from_reference']} {e['from_millihz'] / 1000:g} Hz → "
                         f"{e['to_reference']} {e['to_millihz'] / 1000:g} Hz")
        for field in ("idle", "reconfigure", "surface_recoveries", "surface_timeouts",
                      "discarded_drawables", "gap_frames", "queue_dropped", "unattributed_missing",
                      "scene_changes", "stream_stats"):
            if e.get(field):
                items.append(f"{field} {e[field]}")
        label = "退出时序号" if e["kind"] == "exit" else "帧"
        return f"{e['run_id']} {label} {e['frame']}，{e['time_s']:.6f} s，" + "，".join(items)

    stalls = sorted((e for e in events if e["kind"] == "stall"),
                    key=lambda e: -e["excess_ms"])
    long_intervals = [e for e in events if e["kind"] == "long_interval"]
    changes = [e for e in events if e["kind"] in ("boundary", "receipt", "exit")]
    section("会话", runs, describe_run)
    section("连续段", windows, describe_window)
    section("CPU 返回慢组重复候选（无实显时间）",
            [e for e in events if e["kind"] == "cpu_recurrence"], describe_recurrence)
    rates = [e for e in events if e["kind"] == "rate_step"]
    if rates:
        section("CPU 返回间隔变化候选（局部取样）", rates,
                lambda e: (f"{e['window_id']} 帧 {e['frame']}，{e['time_s']:.6f} s，"
                           f"间隔{'变长' if e['direction'] == 'longer' else '变短'}。"
                           f"较快侧基线 {e['baseline_ms']:.3f} ms，"
                           f"较慢侧取样帧 {e['first_frame']}–{e['last_frame']} 共 {e['sample_ms']:.3f} ms，"
                           f"其中 {e['support']} 个间隔的中位数为 {e['level_ms']:.3f} ms。"
                           + ("较慢侧显著降速，请核对原始间隔。"
                              if e['level_ms'] >= 50 or e['level_ms'] >= 2.5 * e['baseline_ms'] else "")))
    for key, title in (("patterns", "CPU 返回周期候选"), ("motion_patterns", "仿真推进周期候选")):
        section(title, [(w["window_id"], p) for w in windows for p in w[key]],
                lambda pair: (f"{pair[0]} 帧 {pair[1]['first_frame']}–{pair[1]['last_frame']}，"
                              f"每 {pair[1]['period_frames']} 帧合计约 {pair[1]['cycle_ms']:.3f} ms，"
                              f"符合 {pair[1]['matched_cycles']}/{pair[1]['cycles']} 轮，"
                              f"各位置中位数为 {pair[1]['phase_medians_ms']} ms。"))
    section("连续卡顿候选", [(w["window_id"], c) for w in windows for c in w["stall_clusters"]],
            lambda pair: (f"{pair[0]} 帧 {pair[1]['first_frame']}–{pair[1]['last_frame']}，"
                          f"{pair[1]['count']} 个间隔共 {pair[1]['duration_ms']:.3f} ms。"))
    section("按超出基线时长排列的卡顿候选", stalls, describe_stall)
    section("低于候选门限但至少 100 ms 的间隔", long_intervals, describe_stall)
    section("边界与取帧事件", changes, describe_transition)
    lines.extend(["", "## 判读限制", ""] + ["- " + text for text in report["limits"]])
    return "\n".join(lines) + "\n"


def flatten(record, prefix=""):
    for name, value in record.items():
        key = prefix + name
        if isinstance(value, dict):
            yield from flatten(value, key + "_")
        elif isinstance(value, list):
            yield key, json.dumps(value, ensure_ascii=False, allow_nan=False)
        elif value is not None:
            yield key, value


def write_csv(path, records, first_keys):
    names = dict.fromkeys(first_keys)
    for record in records:
        for name, _ in flatten(record):
            names[name] = None
    with path.open("x", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(names))
        writer.writeheader()
        for record in records:
            writer.writerow(dict(flatten(record)))


def export(report, directory):
    root = check_path(Path(directory))
    root.mkdir(exist_ok=True)
    targets = [root / name for name in ("summary.json", "summary.csv", "events.csv", "report.md")]
    if any(p.exists() or p.is_symlink() for p in targets):
        raise FileExistsError
    with targets[0].open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, allow_nan=False, indent=2)
        out.write("\n")
    write_csv(targets[1], report["windows"], ["run_id", "window_id", "first_frame", "last_frame"])
    write_csv(targets[2], report["events"], ["run_id", "window_id", "kind", "frame", "time_s", "tick"])
    with targets[3].open("x", encoding="utf-8") as out:
        out.write(summary(report, None))


def main(argv=None):
    parser = argparse.ArgumentParser(description="读 Arc07 桌面 Dev wgpu CPU 返回日志（无实显时间）。")
    parser.add_argument("inputs", metavar="INPUT", nargs="+", help="原始 CSV、Dev-wgpu 或上级目录")
    parser.add_argument("--top", type=int, default=12, metavar="N", help="终端每节最多列出 N 项，默认 12")
    parser.add_argument("--json", action="store_true", help="标准输出只写完整 JSON")
    parser.add_argument("--out", metavar="DIR", help="另外导出 JSON、CSV 与 Markdown，拒绝覆盖已有文件")
    args = parser.parse_args(argv)
    if args.top < 0:
        parser.error("--top 不可为负数")
    result = analyse(args.inputs)
    audit = result["audit"]
    if args.out and result["status"] != "invalid_input":
        try:
            export(result, args.out)
        except OSError as error:
            note(audit, "output_exists" if isinstance(error, FileExistsError) else "write_failed")
            result["status"] = "output_error"
    for issue, count in sorted(audit["issues"].items()):
        print(f"wgpu_cadence {issue} × {count}", *audit["examples"].get(issue, []), file=sys.stderr)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    else:
        print(summary(result, args.top), end="")
    return {"ok": 0, "partial": 0, "no_intervals": 1}.get(result["status"], 2)


if __name__ == "__main__":
    # Keep machine-readable output UTF-8 even when a redirected Windows
    # stream inherits a legacy code page. Leave importing applications alone.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
