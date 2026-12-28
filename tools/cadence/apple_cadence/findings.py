"""Classify measured events conservatively. Every timing link is descriptive."""
from bisect import bisect_left
from collections import Counter
from statistics import median

from intake import receipt
from metrics import (CLOCK_TOL_S, camera_body, camera_ready, camera_residuals, continuous, frame, pairs, predict,
                     submitted_phase, values)

LABEL = {
    "receipt_zero": "已收回执，未呈现",
    "receipt_missing": "呈现回执不完整",
    "gpu_unknown": "GPU 完成信息不全或时标待核",
    "callback_order": "回调与呈现时标次序，仅描述",
    "wait_invalid": "取帧等待时序无效",
    "phase": "步长与相位账有偏差",
    "bridge": "跨未呈现或重试的可见空档",
    "stall": "实际呈现长间隔，停顿候选",
    "cadence": "呈现间隔局部延长",
    "motion": "推进与呈现错位",
    "same_sim": "运动中仿真时刻重复",
    "travel": "机体位移与仿真增量不符",
    "camera": "相机视向局部阶跃候选",
    "roll": "相机上向局部阶跃",
    "eye": "相机相对位置局部阶跃",
    "repeat": "连续短周期候选",
    "bands": "重复呈现档位，仅描述",
    "four_beat": "4/5/7/4 四拍，仅描述",
    "short_present": "直接短呈现间隔，仅描述",
    "short_alternation": "约 12.5 与 25 ms 的直接呈现交替",
    "tail": "段尾零回执，实际间隔未闭合",
    "rate": "整段推进速率偏离",
}
SERIES = {"short": "推进短步", "long": "推进长步", "bands": "呈现档位"}
CAMERA_AXES = {"camera": "look", "roll": "up", "eye": "eye"}
CAMERA_LABELS = {"camera": "视向", "roll": "上向", "eye": "眼位"}
FEATURES = {"cpu_ms": ("CPU", 3.), "gpu_ms": ("GPU", 4.), "g_ms": ("GPU完成间隔", 4.),
            "gpu_queue_ms": ("GPU排队", 4.), "wait_ms": ("等待", 4.),
            "delivery_ms": ("交付等待", 4.), "hud_ms": ("HUD", 1.), "poll_ms": ("轮询", 1.)}
DECOMPOSITION = {"GPU完成间隔", "交付等待"}
PUBLIC = """left right attempt t_s session_s display_s sim_s p_ms s_ms t_ms g_ms err_ms baseline_ms basis excess_ms
distance_m speed_mps travel_ms travel_err_ms travel_minus_sim_ms look_step up_step eye_step look_rate look_display_rate
look_residual look_wide up_residual body_residual eye_residual look_timing cpu_ms wait_ms gpu_ms gpu_queue_ms
delivery_ms commit_lag_ms queued poll_ms hud_ms uploads upload_bytes stream callback_lag_ms zeros retries phase_residual_ms""".split()


def event(leg, kind, e, **details):
    out = dict(session=leg.session, run=leg.name, build=leg.condition["build"],
               segment=leg.condition["segment"], thermal=leg.condition["thermal"],
               kind=kind, label=LABEL[kind])
    out.update({k: e[k] for k in PUBLIC if k in e})
    if e.get("use_rate") is not None:
        out["use_rate"] = e["use_rate"]
    out.update(details)
    return out


def submission_events(leg):
    """Preserve first/last zero and callback failures independently of usable edge count."""
    previous = None
    for r in leg.rows:
        order = {}
        record = dict(right=r.submission, attempt=r.attempt, sim_s=r.sim_s,
                      t_s=round(r.begin_s-leg.rows[0].begin_s, 8), session_s=r.elapsed_ms/1000., **frame(r, order))
        status = receipt(r)
        if status != "shown":
            yield event(leg, "receipt_zero" if status == "zero" else "receipt_missing", record)
        elif (r.present_cb_s+CLOCK_TOL_S < r.present_s or
              (record["gpu_ms"] is not None and r.complete_cb_s > r.present_s+CLOCK_TOL_S)):
            # Completion and presentation callbacks are scheduled separately.
            # A late completion callback alone says nothing about GPU end order.
            yield event(leg, "callback_order", record,
                        present_cb_minus_present_ms=(r.present_cb_s-r.present_s)*1000.,
                        complete_cb_minus_present_ms=(r.complete_cb_s-r.present_s)*1000.
                        if record["gpu_ms"] is not None else None)
        if record["gpu_ms"] is None:
            yield event(leg, "gpu_unknown", record, **order)
        if record["invalid_wait"]:
            yield event(leg, "wait_invalid", record)
        if previous:
            z = submitted_phase(previous, r)
            if z is not None and abs(z) > .01:
                yield event(leg, "phase", record, left=previous.submission, phase_residual_ms=z,
                            phase_before_ms=previous.phase_ms, phase_after_ms=r.phase_ms,
                            raw_ms=r.raw_ms, step_ms=r.step_ms)
        previous = r


def local_band(block, i):
    """A cluster of adjacent delays is one episode, not a recurring display band."""
    e = block[i]
    if not e["direct"]:
        return False
    tolerance = max(.35, .012*e["p_ms"])
    episodes = matches = total = 0
    for direction in (-1, 1):
        inside = True
        for offset in range(1, 17):
            j = i + direction*offset
            if j < 0 or j >= len(block):
                break
            near = block[j]
            if not near["direct"] or abs(near["mid"] - e["mid"]) > .9:
                break
            total += 1
            match = abs(near["p_ms"] - e["p_ms"]) <= tolerance
            matches += match
            episodes += match and not inside
            inside = match
    # Rare, very long repeated gaps deserve inspection even with no work counters.
    # A common alternating cadence remains descriptive unless work also rises.
    rare_large = (e["p_ms"] + 2.e-5 >= max(80., 2.*e["_upper"]) and matches*4 <= total)
    return episodes >= 2 and not rare_large


DISPLAY_NEIGHBORS = 10


def display_side(block, i, direction):
    """Select only measured direct neighbors, never cross a recording discontinuity."""
    center = block[i]
    result = []
    for j in range(i + direction, len(block) if direction > 0 else -1, direction):
        neighbor = block[j]
        if abs(neighbor["mid"]-center["mid"]) > .55 + .0005*center["p_ms"]:
            break
        if neighbor["direct"]:
            result.append(neighbor)
        if len(result) >= DISPLAY_NEIGHBORS:
            break
    return result


def display_reference(block, i):
    e = block[i]
    left, right = display_side(block, i, -1), display_side(block, i, 1)
    if min(len(left), len(right)) >= 3:
        neighbors = [(a, b, (b["mid"]-e["mid"])/(b["mid"]-a["mid"]))
                     for a, b in zip(left, right)]
        base = predict(neighbors, "p_ms")
        upper = max(base, median(values(left[:5], "p_ms")), median(values(right[:5], "p_ms")))
        mode = "both"
    elif max(len(left), len(right)) >= 5:
        side, mode = (left, "before") if len(left) > len(right) else (right, "after")
        base = median(values(side, "p_ms"))
        upper = max(base, median(values(side[:5], "p_ms")))
    else:
        return
    e["basis"] = mode
    e["baseline_ms"] = base
    e["excess_ms"] = e["p_ms"] - base
    e["_upper"] = upper
    e["_band"] = e["excess_ms"] > 4. and local_band(block, i)


def flank(block, i, direction, cutoff):
    """Use the near, uninterrupted part of a flank. Stop at another slow group."""
    result = []
    for e in display_side(block, i, direction)[:5]:
        if e["p_ms"] + 2.e-5 >= cutoff:
            break
        result.append(e)
    return result


def repeating_group(block, start, end):
    """Check a recurring sub-80 ms display level from the edges of the whole group."""
    group = block[start:end]
    level = median(values(group, "p_ms"))
    tolerance = max(.35, .012*level)
    if level + 2.e-5 >= 80. or any(not e["direct"] or abs(e["p_ms"]-level) > tolerance for e in group):
        return False
    episodes = 0
    for i, direction in ((start, -1), (end-1, 1)):
        consecutive = 0
        for offset in range(1, 49):
            j = i + direction*offset
            if not 0 <= j < len(block):
                break
            e = block[j]
            if not e["direct"] or abs(e["mid"]-block[i]["mid"]) > 2.:
                break
            consecutive = consecutive+1 if abs(e["p_ms"]-level) <= tolerance else 0
            if consecutive == 2:
                episodes += 1
    return episodes >= 2


def bracketed_delays(block, timed=False):
    """A short group cannot set its own reference. Timed groups require direct edges."""
    cutoff = 18. if timed else 40.
    i = 0
    while i < len(block):
        if block[i]["p_ms"] + 2.e-5 < cutoff:
            i += 1
            continue
        start = i
        while i < len(block) and block[i]["p_ms"] + 2.e-5 >= cutoff:
            i += 1
        if not 2 <= i-start <= (8 if timed else 16):
            continue
        group = block[start:i]
        if sum(e["p_ms"] for e in group) > 2000. + 2.e-5:
            continue  # Leave sustained rate changes to the rolling one-second measure.
        before = flank(block, start, -1, cutoff)
        after = flank(block, i-1, 1, cutoff)
        if min(len(before), len(after)) < 3:
            continue
        ref = max(median(values(side, "p_ms")) for side in (before, after))
        if min(values(group, "p_ms")) + 2.e-5 < max(ref+18., (2. if timed else 1.65)*ref):
            continue
        if timed:
            # A single 40+ ms member must not suppress the whole wait cluster.
            # Uniformly long groups stay with the separate, wider flank detector.
            if (all(e["p_ms"] + 2.e-5 >= 40. for e in group)
                    or any(e["_timed_wait"] is None for e in before + group + after)):
                continue
            wait = max(median(values(side, "_timed_wait")) for side in (before, after))
            if any(e["_timed_wait"] - wait < max(4., .5*(e["p_ms"]-ref)) for e in group):
                continue
        recurring = not timed and repeating_group(block, start, i)
        for j, e in enumerate(group, start):
            if timed and e.get("basis") == "flanks":
                continue
            e["basis"] = "wait_flanks" if timed else "flanks"
            e["baseline_ms"] = e["_upper"] = ref
            e["excess_ms"] = e["p_ms"]-ref
            e["_band"] = recurring or local_band(block, j)
            if timed:
                if "_marks" not in e:
                    e["_marks"] = {}
                e["_marks"]["等待"] = e["_wait_rise"] = True


def references(es):
    """Display comparisons can span explicit zero callbacks. Work and motion cannot."""
    for block in continuous(es, direct=False):
        for i, e in enumerate(block):
            display_reference(block, i)
        bracketed_delays(block)
    for block in continuous(es):
        for i, e in enumerate(block):
            neighbors = list(pairs(block, i, "mid", .55 + .0005*e["p_ms"], 10))
            if len(neighbors) < 3:
                continue
            e["_s_base"] = predict(neighbors, "s_ms")
            e["_marks"] = {}
            for key, (label, threshold) in FEATURES.items():
                center = predict(neighbors, key)
                if center is not None and e[key] is not None:
                    e["_marks"][label] = e[key] - center >= threshold
            if e["p_ms"] < 40. and e["_marks"].get("等待") and e["_timed_wait"] is not None:
                base = predict(neighbors, "_timed_wait")
                e["_wait_rise"] = base is not None and e["_timed_wait"] - base >= 4.
            for axis in ("look", "up", "eye"):
                key = axis + "_residual"
                adjacent = [q[key] for a, b, _ in neighbors[:4] for q in (a, b)
                            if q.get(key) is not None]
                if len(adjacent) >= 4:
                    e["_" + axis + "_floor"] = median(adjacent)
        bracketed_delays(block, timed=True)


def annotate(es):
    camera_residuals(es)
    references(es)
    for block in continuous(es):
        previous = None
        for e in block:
            marks = e.get("_marks", {})
            for k, label, earlier in (("uploads", "上传", "前一帧上传"), ("stream", "流送", "前一帧流送")):
                if e[k] is not None:
                    marks[label] = e[k] > 0
                if previous and previous[k] is not None:
                    marks[earlier] = previous[k] > 0
            e["_marks"] = marks
            previous = e
    for e in es:
        p, s = e["p_ms"], e["s_ms"]
        if "baseline_ms" in e:
            ref = e["_upper"]
            independent = (e.get("_marks", {}).get("GPU") or
                           e.get("_marks", {}).get("CPU"))
            # At an edge, a one-sided reference cannot distinguish a small
            # rate change from a transient. Reserve it for clear long gaps.
            bilateral = e["basis"] in ("both", "flanks", "wait_flanks")
            inspect = bilateral or not e["direct"] or p + 2.e-5 >= max(80., 2.5*ref)
            prolonged_wait = p + 2.e-5 >= 2.*ref and e.get("_marks", {}).get("等待")
            timed_rise = bilateral and prolonged_wait and e.get("_wait_rise")
            long_gap = (inspect and p + 2.e-5 >= max(ref+18., 1.65*ref)
                        and (p + 2.e-5 >= 40. or timed_rise))
            high = bilateral and p > max(ref+8., 1.25*ref) + 2.e-5
            e["stall"] = bool(long_gap and (not e["_band"] or independent or prolonged_wait))
            e["recurrent"] = bool(e["_band"] and not e["stall"])
            e["cadence"] = bool(high and not e["_band"] and not e["stall"])
        if not e["direct"]:
            continue
        e["same_sim"] = s == 0 and (e["speed_mps"] or 0.) >= 1.
        travel_error = e["travel_minus_sim_ms"]
        e["travel"] = travel_error is not None and abs(travel_error) > max(3., .15*s)
        # A steady simulation sampled on alternating presentation bands is a display
        # pattern. Do not label it as a variable simulation step.
        ref = e.get("_s_base")
        e["motion"] = (s > 0 and ref is not None and abs(e["err_ms"]) > max(8., .20*p)
                       and abs(s-ref) > max(3., .10*ref))
        intrinsic = e.get("look_residual")
        body = camera_body(e,"look")
        floor = e.get("_look_floor")
        oscillatory = e.get("_osc", {})
        e["camera"] = (intrinsic is not None and body is not None and floor is not None
                       and intrinsic > .01 and (intrinsic > 2.5*floor or "look" in oscillatory)
                       and body < max(.003, .35*intrinsic))
        up, eye = e.get("up_residual"), e.get("eye_residual")
        body = camera_body(e,"up")
        e["roll"] = (not e["camera"] and up is not None and "_up_floor" in e and body is not None
                     and up > .01 and (up > 2.5*e["_up_floor"] or "up" in oscillatory)
                     and body < max(.003, .35*up))
        body = camera_body(e,"eye")
        e["eye"] = (not e["camera"] and not e["roll"] and eye is not None and "_eye_floor" in e
                    and body is not None and body < .003 and eye > 10.
                    and (eye > 3.*e["_eye_floor"] or "eye" in oscillatory))


def clusters(block, series):
    """Count successive above-threshold samples of one sign as one episode."""
    hits = []
    # If an oscillation was already underway, the first visible lobe can be partial.
    active = bool(block and series in CAMERA_AXES and CAMERA_AXES[series] in block[0].get("_osc", {}))
    motion_series = series in ("short", "long")
    for i, e in enumerate(block):
        if motion_series:
            yes = e.get("motion") and (e["err_ms"] < 0) == (series == "short")
        elif series == "delayed":
            yes = e.get("stall") or e.get("cadence")
        elif series in CAMERA_AXES:
            yes = e.get(series) and e.get("_osc", {}).get(CAMERA_AXES[series], 0) == 0
        elif series == "bands":
            yes = e.get("recurrent")
        else:
            yes = e.get(series)
        # A first eligible motion sample can be the middle of a lobe.
        # Only time a start if the preceding step also had a usable reference.
        if yes and not active and (not motion_series or (i and "_s_base" in block[i-1])):
            hits.append(e)
        active = yes
    return hits


def coherent(times, end):
    """Check six adjacent spacings against a local, not lifetime, clock."""
    if end < 6:
        return False
    start = end - 6
    period = (times[end] - times[start])/6.
    if not .012 <= period <= 2.5 + 1.e-6:
        return False
    for k in range(start + 1, end + 1):
        dt = times[k] - times[k-1]
        phase_error = times[k] - times[start] - (k-start)*period
        if abs(dt-period) > .16*period or abs(phase_error) > .22*period:
            return False
    return True


def steady_window(part):
    """Six spacings, with a relative noise limit and a least-squares trend test."""
    if max(part) > 1.08*min(part):
        return False
    level = median(part)
    # Sum of squared distances to the center of 0..5 is 17.5.
    slope = sum((i-2.5)*gap for i, gap in enumerate(part))/17.5
    if abs(slope) > .005*level:
        return False
    # A lone transition at either edge must not lengthen a clean plateau.
    noise = max(.1, 4.*median(abs(gap-level) for gap in part))
    return max(abs(part[0]-level), abs(part[-1]-level)) <= noise


def steady_span(part):
    """Use two windows of evidence for noisy rescues and test the whole slope."""
    low, high = min(part), max(part)
    if high-low <= .1:
        return True
    n = len(part)
    if n < 12 or high > 1.08*low:
        return False
    center = .5*(n-1)
    slope = sum((i-center)*gap for i, gap in enumerate(part))/(n*(n*n-1)/12.)
    return abs(slope) <= .0015*median(part)


def sweep_mask(gaps):
    """A local phase break may not hide a wider sweep with small adjacent changes."""
    marked = bytearray(len(gaps))
    start = 0
    for end in range(1, len(gaps)+1):
        if end < len(gaps) and max(gaps[end-1:end+1]) <= 1.16*min(gaps[end-1:end+1]):
            continue
        if end-start > 6 and max(gaps[start:end]) > 2.*min(gaps[start:end]):
            marked[start:end] = b"\x01"*(end-start)
        start = end
    return marked


def bounded_ranges(gaps, wider=False):
    """Only recover locally stable plateaus inside a rejected wide sweep."""
    if not wider and max(gaps) <= 2.*min(gaps):
        yield 0, len(gaps)
        return
    start = end = None
    for i in range(len(gaps)-5):
        if not steady_window(gaps[i:i+6]):
            continue
        if end is None or i > end:
            if end is not None and steady_span(gaps[start:end]):
                yield start, end
            start = i
        end = i+6
    if end is not None and steady_span(gaps[start:end]):
        yield start, end


def trains(hits):
    """Disjoint, bounded trains on presentation stamps. Indices include both ends."""
    t = [h["display_s"] for h in hits]
    intervals = [(b-a)*1000. for a,b in zip(t,t[1:])]
    sweep = sweep_mask(intervals)
    i = 0
    while i + 6 < len(t):
        if not coherent(t, i+6):
            i += 1
            continue
        j = i+6
        while j+1 < len(t) and coherent(t, j+1):
            j += 1
        gaps = intervals[i:j]
        for lo, hi in bounded_ranges(gaps, any(sweep[i:j])):
            a, b = i+lo, i+hi
            if t[b]-t[a] < .55:
                continue
            part = gaps[lo:hi]
            yield a, b, dict(end_right=hits[b]["right"], end_s=hits[b]["t_s"],
                             end_display_s=t[b], cycles=b-a, period_ms=median(part),
                             period_mean_ms=(t[b]-t[a])*1000./(b-a),
                             period_min_ms=min(part), period_max_ms=max(part),
                             example_submissions=" ".join(str(h["right"]) for h in hits[a:a+7]))
        i = j+1


def regular(hits):
    for i, _, detail in trains(hits):
        yield hits[i], detail


def motion_periods(leg, block):
    """A full cycle returns to the same sign, with or without neutral steps."""
    episodes = sorted(clusters(block, "short") + clusters(block, "long"), key=lambda e: e["right"])
    consumed = set()
    start = 0
    while start < len(episodes):
        stop = start+1
        while stop < len(episodes) and episodes[stop-1]["err_ms"] * episodes[stop]["err_ms"] < 0:
            stop += 1
        anchors, partners = episodes[start:stop:2], episodes[start+1:stop:2]
        for i, j, detail in trains(anchors):
            phases = [(partners[k]["display_s"] - anchors[k]["display_s"]) /
                      (anchors[k+1]["display_s"] - anchors[k]["display_s"]) for k in range(i, j)]
            if max(phases)-min(phases) > .22:
                continue
            a, z = anchors[i], anchors[j]
            consumed.update(range(a["right"], z["right"]+1))
            yield event(leg, "repeat", a, series="推进长短步交替",
                        anchor_phase="short" if a["err_ms"] < 0 else "long",
                        partner_right=partners[i]["right"], partner_phase=median(phases),
                        partner_phase_min=min(phases), partner_phase_max=max(phases), **detail)
        start = stop
    for part in continuous(e for e in block if e["right"] not in consumed):
        for series in ("short", "long"):
            for anchor, detail in regular(clusters(part, series)):
                yield event(leg, "repeat", anchor, series=SERIES[series], anchor_phase=series, **detail)


def band_profile(block, anchors):
    """Show a measured phase sequence only for a stable short pattern of direct intervals."""
    strides = {b["right"]-a["right"] for a,b in zip(anchors,anchors[1:])}
    if len(strides) != 1:
        return {}
    width, = strides
    if not 2 <= width <= 8:
        return {}
    lo = anchors[0]["right"]-block[0]["right"]
    hi = anchors[-1]["right"]-block[0]["right"]
    phases = []
    for k in range(width):
        samples = values(block[lo+k:hi:width], "p_ms")
        level = median(samples)
        if sum(abs(p-level) <= max(.4,.025*level) for p in samples) < .8*len(samples):
            return {}
        phases.append(level)
    if max(phases)-min(phases) < 3.:
        return {}
    return dict(band_steps=width, band_pattern_ms=" ".join(f"{p:.3f}" for p in phases))


def band_trains(block, hits):
    """Two alternating peak spacings may be successive phases of one longer pattern."""
    for i,j,detail in trains(hits):
        series = hits[i:j+1]
        profile = band_profile(block,series)
        if len(series) >= 13:
            gaps = [(b["display_s"]-a["display_s"])*1000. for a,b in zip(series,series[1:])]
            even, odd = gaps[::2], gaps[1::2]
            distinct = abs(median(even)-median(odd)) > max(1., .04*median(gaps))
            if distinct and all(max(g)-min(g) <= max(.8, .025*median(g)) for g in (even, odd)):
                alternate = series[::2]
                full = band_profile(block, alternate)
                span = next(trains(alternate), None)
                if full and span and span[0] == 0 and span[1] == len(alternate)-1:
                    series, detail, profile = alternate, span[2], full
                    detail["alternate_gap_ms"] = median(odd)
                    detail["first_gap_ms"] = median(even)
        lo = series[0]["right"]-block[0]["right"]
        hi = min(lo+9, series[-1]["right"]-block[0]["right"]+1)
        sample = " ".join(f"{v:.3f}" for v in values(block[lo:hi], "p_ms"))
        yield series, dict(band_example_ms=sample, **detail, **profile)


def presentation_bands(leg, block):
    """Supplement local upper-band events with directly measured rise/fall cycles.

    Small alternating spacings can place the local reference between both
    levels. Use the actual excursion and return, with timestamp coherence
    and stable heights, without changing the independent stall classifier.
    """
    occupied = set()
    for series, detail in band_trains(block, clusters(block, "bands")):
        occupied.update(range(series[0]["right"], detail["end_right"]+1))
        yield event(leg, "bands", series[0], series=SERIES["bands"], **detail)
    peaks = []
    for i in range(1, len(block)-1):
        e = block[i]
        p = e["p_ms"]
        if e.get("stall") or e.get("cadence") or p-block[i-1]["p_ms"] < 3.:
            continue
        # A two-step upper plateau is one excursion. A monotone rise has no return.
        if block[i+1]["p_ms"] > p+1. or min(q["p_ms"] for q in block[i+1:i+3]) > p-3.:
            continue
        peaks.append(e)
    for series, detail in band_trains(block, peaks):
        if any(e["right"] in occupied for e in series):
            continue
        if detail.get("band_steps") not in (2,3) and detail["period_ms"] + 2.e-5 < 100.:
            continue
        heights = values(series,"p_ms")
        if max(heights)-min(heights) > max(1., .04*median(heights)):
            continue
        for e in series:
            e["recurrent"] = True
        yield event(leg, "bands", series[0], series=SERIES["bands"], band_basis="rise_return", **detail)


def short_level(ms):
    # Native stamps have eight decimal places in seconds. Compare integer
    # 10 ns units so a value exactly 0.350 ms away stays outside the bin.
    ticks = round(ms*100_000)
    if abs(ticks-1_250_100) < 35_000:
        return 1
    return 2 if abs(ticks-2_500_200) < 35_000 else 0


def short_spans(levels):
    """Maximal 12.501/25.002 ms alternations, either phase, on direct P only."""
    start = previous = 0
    for i in range(len(levels)+1):
        level = levels[i] if i < len(levels) else 0
        if not level or level == previous:
            if i-start >= 3:
                yield start, i
            start = i if level else i+1
        previous = level


def band_phases(block, levels, bands, alternating=False):
    """Evaluate unrounded phase matches within this direct block."""
    origin = block[0]["right"]
    for band in bands:
        width = band.get("band_steps")
        if not width:
            continue
        lo, hi = band["right"]-origin, band["end_right"]-origin
        # Same samples as band_profile. Its rounded display string can lose
        # the distinction between 0.34999 and 0.35000 ms from a bin center.
        phases = [median(e["p_ms"] for e in block[lo+k:hi:width]) for k in range(width)]
        if alternating:
            pattern = [short_level(p) for p in phases]
            if 1 not in pattern or 2 not in pattern:
                continue

        def matches(i):
            k = (i-lo) % width
            p = phases[k]
            if alternating:
                return levels[i] == pattern[k] and abs(block[i]["p_ms"]-p) <= max(.4, .025*p)
            # Ordinary bands can straddle the 12.501/25.002 bins, but a
            # newly short P must stay visible. A median can be half a tick.
            sample = 2*round(block[i]["p_ms"]*100_000)
            phase = round(p*200_000)
            same_side = (sample < 2*SHORT_LIMIT) == (phase < 2*SHORT_LIMIT)
            return same_side and abs(sample-phase) <= max(80_000, phase/40)

        # Complete a partial cycle. At the two ends of a direct block the
        # display reference can lack a full neighborhood and miss earlier
        # peaks. Only include that margin if every measured phase matches.
        last = len(block)-1
        lower, upper = lo-width+1, hi+width-1
        if lower <= DISPLAY_NEIGHBORS:
            lower = 0
        if last-upper <= DISPLAY_NEIGHBORS:
            upper = last
        start, end = lo, hi
        while start > lower and matches(start) and matches(start-1):
            start -= 1
        while end < upper and matches(end) and matches(end+1):
            end += 1
        yield band, start, end, matches


def steady_levels(block, levels, bands, spans):
    """Only fold whole measured spans matching the phase of an existing train."""
    covered = {}
    for band, start, end, matches in band_phases(block, levels, bands, alternating=True):
        for n in range(bisect_left(spans, (start,)), len(spans)):
            a, b = spans[n]
            if b > end+1:
                break
            if all(matches(i) for i in range(a, b)):
                covered.setdefault(a, band)
    return covered


def short_alternations(leg, block, bands):
    """An observation, independent of the longer periodicity and stall tests."""
    levels = [short_level(e["p_ms"]) for e in block]
    spans = list(short_spans(levels))
    if not spans:
        return
    covered = steady_levels(block, levels, bands, spans)
    for lo, hi in spans:
        first, last = block[lo], block[hi-1]
        rows = leg.rows
        left, right = rows[first["index"]-1], rows[last["index"]]
        policy = left.experiment.policy if left.experiment else None
        count = right.experiment.policy.changes-policy.changes if policy and policy.pref_hz else None
        band = covered.get(lo)
        if not count and band:
            band.setdefault("nested_first_right", first["right"])
            band.update(nested_alternations=band.get("nested_alternations", 0)+1,
                        nested_end_right=last["right"])
            continue
        example = block[lo:min(hi, lo+9)]
        info = dict(input_source=left.input_source, reflight_stage=leg.condition.get("reflight_stage"),
                    experiment=left.experiment.name if left.experiment else None,
                    left_attempt=left.attempt, end_attempt=right.attempt, end_right=right.submission,
                    left_display_s=left.present_s-rows[0].begin_s, end_display_s=last["display_s"],
                    left_sim_s=left.sim_s, end_sim_s=right.sim_s, alternation_n=hi-lo,
                    alternation_ms=round((right.present_s-left.present_s)*1000., 5),
                    alternation_example_ms=" ".join(f"{e['p_ms']:.5f}" for e in example))
        if count is not None:
            # Include the left anchor when testing for a switch. Examples use
            # the right end of each P, just like the single-event ticket fields.
            tickets = [rows[e["index"]].experiment for e in example]
            info.update(left_pref_hz=policy.pref_hz, left_tick_ms=left.experiment.slot.slot_tick_ms,
                        alternation_switch_n=count,
                        alternation_pref_hz=" ".join(str(x.policy.pref_hz) for x in tickets),
                        alternation_tick_ms=" ".join(f"{x.slot.slot_tick_ms:.5f}" for x in tickets))
            if count:
                info["first_switch_attempt"] = next(rows[i].attempt
                    for i in range(first["index"], last["index"]+1)
                    if rows[i].experiment.policy.changes != policy.changes)
        yield event(leg, "short_alternation", first, **info)


# Compare reported 10 ns ticks. Thresholds describe spacing, not perceived stalls.
SHORT_COUNTS = """short_direct_n short_bridge_n short_8_n short_12_n short_other_n
short_uniform_n short_band_n short_alternating_n short_isolated_n short_group_n short_edge_n
short_squeeze_n short_squeeze_checked_n short_detail_n short_previous_n short_g_n short_delta_delivery_n
short_old_n short_inflight_checked_n short_first_anchor_checked_n short_repeat_anchor_checked_n
short_first_anchor_n short_repeat_anchor_n short_first_inflight_n short_repeat_inflight_n""".split()
SHORT_LIMIT = 1_450_000
SHORT_PUBLIC = """left right attempt t_s session_s display_s sim_s p_ms g_ms s_ms delivery_ms""".split()


def up_context(row, up, rows):
    """Only a measured, direct 60→120 change can link an old or new ticket."""
    first = rows[0]
    policy = row.experiment.policy if row.experiment else None
    if not policy or not policy.pref_hz:
        return dict(up_context="unknown")
    if not up:
        high = policy.pref_hz == 120 and first.experiment.policy.changes == policy.changes
        return dict(up_context="start_high" if high else "unobserved")
    stage = "first" if up["slot_changes"] == 1 else "repeat"
    offset = row.submission - up["left"]
    info = dict(up_context=stage, up_offset=offset, up_attempt=up["attempt"], up_right=up["right"])
    if offset > 0:
        return info
    # commit_s precedes cmd.commit(). cpu_end_s follows submission. If the
    # callback falls inside this bracket, the order cannot be recovered.
    new = rows[up["right"]-first.submission]
    cb = new.callback_s
    lag = round(row.present_s-cb, 8)
    info.update(up_display_minus_callback_ms=round(lag*1000., 5), up_inflight=None)
    if (row.commit_s and row.cpu_end_s and row.begin_s <= row.commit_s <= row.cpu_end_s <= new.begin_s
            and row.commit_s <= row.present_s):
        end = round(row.cpu_end_s-cb, 8)
        info["up_cpu_end_minus_callback_ms"] = round(end*1000., 5)
        if lag > CLOCK_TOL_S and end < -CLOCK_TOL_S:
            info["up_inflight"] = True
        elif lag < -CLOCK_TOL_S or round(row.commit_s-cb, 8) > CLOCK_TOL_S:
            info["up_inflight"] = False
    return info


def short_presentations(leg, es, events):
    """Partition short direct P. Keep bursts and confirmed preference boundaries visible."""
    counts = dict.fromkeys(SHORT_COUNTS, 0)
    counts["short_bridge_n"] = sum(not e["direct"] and round(e["p_ms"]*100_000) < SHORT_LIMIT for e in es)
    bands = {e["right"]:e for e in events if e.get("band_steps")}
    alternations = {i for e in events if e["kind"] == "short_alternation"
                    for i in range(e["right"], e["end_right"]+1)}
    old = {}
    for change in leg.changes.values():
        if "switch_callback_s" in change and change["slot_pref_hz"] == 120:
            # Include N even if it presented before the callback. Only
            # switch_displays' contiguous measured suffix can extend past N.
            stage = "first" if change["slot_changes"] == 1 else "repeat"
            counts["short_"+stage+"_anchor_checked_n"] += change["previous_p_ms"] is not None
            start = change["first_old_after_callback"] or change["left"]
            old.update(dict.fromkeys(range(start, change["left"]+1), change))
    details = []
    rows = leg.rows
    for block in continuous(es):
        ticks = [round(e["p_ms"]*100_000) for e in block]
        if min(ticks) >= SHORT_LIMIT:
            continue
        measured = bytearray(len(block))
        if bands:
            trains = [bands[e["right"]] for e in block if e["right"] in bands]
            if trains:
                for _, lo, hi, matches in band_phases(block, None, trains):
                    for n in range(lo, hi+1):
                        if ticks[n] < SHORT_LIMIT and matches(n):
                            measured[n] = 1
        # A locally uniform rate needs a three-interval witness, including
        # the sample itself. Do not mistake sustained 80/90/120 fps for dips.
        uniform = bytearray(len(block))
        for n in range(2, len(block)):
            if ticks[n] >= SHORT_LIMIT:
                continue
            p = ticks[n-2:n+1]
            if max(p) < SHORT_LIMIT and max(p)-min(p) < 70_000:
                uniform[n-2:n+1] = b"\1\1\1"
        active = None
        for i, e in enumerate(block):
            change = leg.changes.get(e["attempt"])
            if change and "switch_callback_s" in change:
                active = change if change["slot_pref_hz"] == 120 else None
            t = ticks[i]
            if t >= SHORT_LIMIT:
                continue
            before = ticks[i-1] if i else None
            after = ticks[i+1] if i+1 < len(ticks) else None
            right = e["right"]
            if right in alternations:
                context = "alternating"
            elif measured[i]:
                context = "band"
            elif uniform[i]:
                context = "uniform"
            elif before is None or after is None:
                context = "edge"
            elif min(before, after) >= SHORT_LIMIT:
                context = "isolated"
            else:
                context = "group"
            tier = "8" if abs(t-833_400) < 35_000 else "12" if short_level(e["p_ms"]) == 1 else "other"
            counts["short_direct_n"] += 1
            counts["short_"+tier+"_n"] += 1
            counts["short_"+context+"_n"] += 1
            if context in ("band", "uniform") and right not in old:
                continue
            idx = e["index"]
            row = rows[idx]
            prev_d = block[i-1]["delivery_ms"] if i else frame(rows[idx-1])["delivery_ms"]
            d, g = e["delivery_ms"], e["g_ms"]
            delta = round(d-prev_d, 5) if None not in (d, prev_d, g) else None
            squeeze = min(before, after)-t >= 400_000 if None not in (before, after) else None
            up = up_context(row, old.get(right, active), rows)
            if up.get("up_offset") == 0:
                counts["short_"+up["up_context"]+"_anchor_n"] += 1
            counts["short_old_n"] += "up_inflight" in up
            counts["short_inflight_checked_n"] += up.get("up_inflight") is not None
            if up.get("up_inflight"):
                counts["short_"+up["up_context"]+"_inflight_n"] += 1
            counts["short_squeeze_checked_n"] += squeeze is not None
            counts["short_squeeze_n"] += squeeze is True
            counts["short_detail_n"] += 1
            counts["short_previous_n"] += before is not None
            counts["short_g_n"] += g is not None
            counts["short_delta_delivery_n"] += delta is not None
            details.append(event(leg, "short_present", {k:e[k] for k in SHORT_PUBLIC},
                input_source=row.input_source, reflight_stage=leg.condition.get("reflight_stage"),
                experiment=row.experiment.name if row.experiment else None,
                short_context=context, short_tier=tier, short_squeeze=squeeze,
                previous_p_ms=before/100_000 if before is not None else None,
                next_p_ms=after/100_000 if after is not None else None,
                previous_delivery_ms=prev_d, delta_delivery_ms=delta, **up))
    return counts, details


# Fixed historical signature from the 305 investigation. Count sliding
# windows, including overlaps, independently of generic bands and stalls.
FOUR_COUNTS = ("four_windows_n", "four_n", "four_peak_hud_known_n",
               "four_peak_hud_n", "four_hud_known_n", "four_hud_clear_n")
FOUR_TICKS = (1_666_800, 2_083_500, 2_916_900, 1_666_800)


def four_beats(leg, es):
    """Anchor on the third (long) interval of each direct 4/5/7/4 window."""
    counts = dict.fromkeys(FOUR_COUNTS, 0)
    matches = []
    for block in continuous(es):
        counts["four_windows_n"] += max(0, len(block)-3)
        previous = None
        for i in range(2, len(block)-1):
            peak = block[i]
            # Use the same 10 ns bins as short_present. Do not round to a
            # displayed 2-decimal number before testing the strict boundary.
            if abs(round(peak["p_ms"]*100_000)-FOUR_TICKS[2]) >= 35_000:
                continue
            sample = block[i-2:i+2]
            ticks = [round(e["p_ms"]*100_000) for e in sample]
            if any(abs(a-b) >= 35_000 for a, b in zip(ticks, FOUR_TICKS)):
                continue
            start = leg.rows[sample[0]["index"]-1]
            flags = [leg.rows[e["index"]].hud for e in sample]
            flags = [f if f is not None and 0 <= f <= 15 else None for f in flags]
            d0, d1, g = sample[1]["delivery_ms"], peak["delivery_ms"], peak["g_ms"]
            counts["four_n"] += 1
            counts["four_peak_hud_known_n"] += flags[2] is not None
            counts["four_peak_hud_n"] += bool(flags[2])
            counts["four_hud_known_n"] += None not in flags
            counts["four_hud_clear_n"] += flags == [0, 0, 0, 0]
            matches.append(event(leg, "four_beat", {k:peak[k] for k in SHORT_PUBLIC},
                four_start=start.submission, four_start_sim_s=start.sim_s,
                four_end=sample[-1]["right"], four_end_sim_s=sample[-1]["sim_s"],
                four_p_ms=" ".join(f"{x/100_000:.5f}" for x in ticks),
                four_hud=" ".join(str(f) if f is not None else "?" for f in flags),
                four_previous_right=previous["right"] if previous is not None else None,
                four_gap_ms=(round((peak["display_s"]-previous["display_s"])*1000., 5)
                             if previous is not None else None),
                delta_delivery_ms=round(d1-d0, 5) if None not in (d0, d1, g) else None))
            previous = peak
    return counts, matches


def periodic(leg, es):
    # Presentations are observable through known non-presents. Motion derivatives
    # require consecutive positive steps and direct edges without any such gap.
    for block in continuous(es, direct=False):
        delays = clusters(block, "delayed")
        for i, j, detail in trains(delays):
            severe = sum(bool(e.get("stall")) for e in delays[i:j+1])
            label = "长停顿" if severe == j-i+1 else ("局部延长" if not severe else "混合呈现延长")
            yield event(leg, "repeat", delays[i], series=label, **detail)
    for block in continuous(es):
        bands = list(presentation_bands(leg, block))
        yield from short_alternations(leg, block, bands)
        yield from bands
    for block in continuous(es, moving=True):
        yield from motion_periods(leg, block)
        for name, axis in CAMERA_AXES.items():
            for part in continuous(e for e in block if camera_ready(e, axis)):
                for anchor, detail in regular(clusters(part, name)):
                    movement = "往复" if axis in anchor.get("_osc", {}) else "阶跃"
                    yield event(leg, "repeat", anchor, series=CAMERA_LABELS[name]+movement, **detail)


def end_observations(leg, es):
    """Do not turn a right-censored run of zero callbacks into a completed gap."""
    tail = 0
    for row in reversed(leg.rows):
        if receipt(row) != "zero":
            break
        tail += 1
    last = leg.rows[-1]
    if tail and (tail >= 2 or len(leg.rows) > tail):
        anchor = leg.rows[-tail-1] if len(leg.rows) > tail else None
        delta = (last.begin_s - anchor.present_s)*1000. if anchor else None
        if tail >= 2 or (delta is not None and delta > 0.):
            info = dict(right=last.submission, attempt=last.attempt, sim_s=last.sim_s,
                        session_s=last.elapsed_ms/1000., t_s=round(last.begin_s-leg.rows[0].begin_s, 8))
            yield event(leg, "tail", info, zeros=tail, left=anchor.submission if anchor else None,
                        tail_observed_ms=delta if delta is not None and delta > 0 else None)
    if len(es) >= 6:
        observed = sum(e["p_ms"] for e in es)
        advanced = sum(e["s_ms"] for e in es)
        # A whole-leg drift can exist without local step changes. A stationary
        # clock remains a distinct zero-step observation, not a speed judgment.
        if (observed >= 1000. and advanced > 0.
                and abs(advanced-observed) >= max(.05*observed, 2.*median(values(es, "p_ms")))):
            info = {k: es[-1][k] for k in ("right", "attempt", "t_s", "session_s", "display_s", "sim_s")}
            yield event(leg, "rate", info, left=es[0]["left"], advance_ratio=advanced/observed,
                        accumulated_ms=advanced-observed, rate_observed_s=observed/1000.,
                        rate_advanced_s=advanced/1000., rate_intervals=len(es))


def findings(leg, es):
    annotate(es)
    result = list(submission_events(leg))
    for e in es:
        if not e["direct"]:
            result.append(event(leg, "bridge", e))
        for k in ("stall", "cadence", "motion", "same_sim", "travel", "camera", "roll", "eye"):
            if e.get(k):
                marks = e.get("_marks", {})
                axis = CAMERA_AXES.get(k)
                flags = {"alternating": axis in e.get("_osc", {})} if axis else {}
                if axis in e.get("_matched", {}):
                    flags["body_control_deg"] = camera_body(e, axis)
                active = [n for n, marked in marks.items() if marked]
                result.append(event(leg, k, e, **flags,
                                    concurrent="、".join(n for n in active if n not in DECOMPOSITION),
                                    decomposition="、".join(n for n in active if n in DECOMPOSITION),
                                    available_signals=sum(n not in DECOMPOSITION for n in marks)))
    result.extend(periodic(leg, es))
    result.extend(end_observations(leg, es))
    return sorted(result, key=lambda x: (x["attempt"], x["kind"]))


def associations(es):
    """Count same-leg, same-thermal co-occurrence. A signal can be a consequence."""
    direct = [e for e in es if e["direct"] and e["t_s"] >= .5 and "_s_base" in e]
    signals = sorted({name for e in direct for name in e["_marks"]})
    out = []
    for kind in ("stall", "cadence", "motion", "camera", "roll", "eye"):
        controls = direct
        if kind == "motion":
            controls = [e for e in direct if e["s_ms"] > 0]
        if kind in ("camera", "roll", "eye"):
            k = CAMERA_AXES[kind]
            controls = [e for e in direct if camera_ready(e, k)
                        and (kind == "camera" or not e.get("camera"))
                        and (kind != "eye" or not e.get("roll"))]
        if not any(e.get(kind) for e in controls):
            continue
        for name in signals:
            counts = Counter((bool(e.get(kind)), e["_marks"][name]) for e in controls
                             if name in e["_marks"])
            event_n = counts[True, True] + counts[True, False]
            other_n = counts[False, True] + counts[False, False]
            if not event_n:
                continue
            out.append(dict(kind=kind, signal=name,
                            role="decomposition" if name in DECOMPOSITION else "coincidence",
                            offset=-1 if name.startswith("前一帧") else 0,
                            at_event=counts[True, True], event_n=event_n,
                            elsewhere=counts[False, True], other_n=other_n,
                            sufficient=min(event_n, other_n) >= 5))
    return out
