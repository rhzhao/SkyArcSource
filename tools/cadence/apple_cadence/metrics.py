"""Independent elapsed, simulation, motion and display measurements in SI units or milliseconds."""
from bisect import bisect_right
import math
from statistics import fmean, median

from experiments import policy_counts
from intake import link, receipt

HZ = 120.
CLOCK_TOL_S = 2.e-8  # CA timestamps are printed to 10 ns.
COLD = ((0., .2, "0-0.2s"), (.2, .5, "0.2-0.5s"), (.5, 1., "0.5-1s"),
        (1., float("inf"), "after1s"))


class Edge:
    """Bound memory for long native rings. Optional samples can be absent, not zero.

    Use explicit slots (including on Python 3.9) rather than keeping a large
    mapping, its dynamically constructed labels and four velocity vectors per
    rendered interval for the whole analysis.
    """
    __slots__ = tuple("""index left right attempt t_s session_s sim_s sim_mid display_s mid zeros retries
        direct p_ms s_ms t_ms g_ms err_ms target_err_ms sim_minus_target_ms fixed_err_ms
        phase_residual_ms cpu_ms wait_ms invalid_wait _timed_wait _wait_rise use_rate gpu_ms gpu_queue_ms delivery_ms callback_lag_ms
        commit_lag_ms hud_ms uploads upload_bytes stream poll_ms queued distance_m speed_mps
        travel_ms travel_err_ms travel_minus_sim_ms look_step up_step eye_step body_step
        look_rate up_rate eye_rate body_rate look_display_rate look_residual up_residual
        eye_residual body_residual look_timing look_wide baseline_ms excess_ms recurrent stall cadence
        motion travel same_sim camera roll eye basis _matched _osc _body _eye _look _up _band _eye_floor
        _look_floor _up_floor _marks _s_base _upper""".split())

    def __init__(self, **fields):
        for key, value in fields.items():
            setattr(self, key, value)

    __getitem__ = object.__getattribute__
    __setitem__ = object.__setattr__

    def __contains__(self, key):
        return hasattr(self, key)

    def get(self, key, default=None):
        return getattr(self, key, default)


def difference(a, b):
    return a - b if a is not None and b is not None else None


def duration(end, start):
    if not end or not start or end < start or start < 0:
        return None
    return (end - start) * 1000.


def nonnegative(x):
    return x if x is not None and x >= 0 else None


def percentile(samples, p):
    if not samples:
        return None
    x = sorted(samples)
    u = (len(x) - 1) * p / 100.
    i = int(u)
    return x[i] + (u - i) * (x[min(i + 1, len(x) - 1)] - x[i])


def rms(samples):
    return math.sqrt(fmean(v * v for v in samples)) if samples else None


def values(rows, key):
    return [r[key] for r in rows if r.get(key) is not None]


def scale(v, s):
    return tuple(x * s for x in v)


def sub(x, y):
    return tuple(a - b for a, b in zip(x, y))


def unit(v):
    if None in v:
        return None
    n = math.hypot(*v)
    return scale(v, 1. / n) if .98 < n < 1.02 else None


def turn(u, v):
    """Shortest world-space rotation vector in degrees for a unit direction or x,y,z,w pose."""
    u, v = unit(u), unit(v)
    if u is None or v is None:
        return None
    dot = sum(a * b for a, b in zip(u, v))
    is_quat = len(u) == 4
    if dot < 0.:
        if not is_quat:
            return None  # Abrupt reversal or basis change needs manual inspection.
        v, dot = scale(v, -1.), -dot
    axis = (u[1]*v[2] - u[2]*v[1], u[2]*v[0] - u[0]*v[2], u[0]*v[1] - u[1]*v[0])
    if is_quat:
        # Vector part of q_now × inverse(q_prior).
        axis = tuple(axis[i] + u[3] * v[i] - v[3] * u[i] for i in range(3))
    n = math.hypot(*axis)
    if n <= 1.e-12:
        return (0., 0., 0.)
    return scale(axis, (2. if is_quat else 1.) * math.degrees(math.atan2(n, dot)) / n)


def frame(r, order=None):
    """Optionally record clock-order evidence for the submission event only."""
    gpu_ok = (r.status == 4 and (r.session_ns is None or r.completed == 1)
              and (r.complete_cb_s or 0.) > 0.)
    tol = CLOCK_TOL_S
    start = r.commit_s or r.begin_s
    shown = receipt(r) == "shown"
    early_commit = start+tol < r.begin_s
    bad_commit = early_commit or (shown and start > r.present_s+tol)
    gpu_ok = (gpu_ok and not bad_commit and (r.gpu_start_s or 0.)+tol >= start
              and (r.gpu_end_s or 0.) <= r.complete_cb_s+tol)
    span = duration(r.gpu_end_s, r.gpu_start_s) if gpu_ok else None
    if bad_commit and order is not None:
        order.update(clock_order="commit_before_begin" if early_commit else "commit_after_present",
                     commit_minus_begin_ms=(start-r.begin_s)*1000.)
        if not early_commit:
            order["commit_minus_present_ms"] = (start-r.present_s)*1000.
    if shown and (r.gpu_end_s or 0.) > r.present_s+tol:
        # An observed presentation is independent evidence. Keep the reported
        # duration for review, but do not attribute work or bridge G across it.
        if order is not None and not bad_commit:
            order.update(clock_order="present_before_gpu_end", reported_gpu_ms=span,
                         gpu_end_minus_present_ms=(r.gpu_end_s-r.present_s)*1000.,
                         gpu_start_minus_present_ms=(r.gpu_start_s-r.present_s)*1000.
                         if (r.gpu_start_s or 0.) > 0 else None)
        span = None
    wait = duration(r.acquired_s, r.acquire_s)
    invalid_wait = bool(bad_commit or (r.acquired_s and r.acquire_s and
                        (wait is None or r.acquire_s+tol < r.begin_s
                         or (r.commit_s and r.acquired_s > r.commit_s+tol)
                         or (shown and r.acquired_s > r.present_s+tol))))
    measured = wait if r.commit_s and not invalid_wait else None
    if invalid_wait:
        wait = None
    elif wait is None:
        wait = nonnegative(r.wait_ms)
    # Native work_ms already subtracts drawable wait. It may include host work.
    cpu = nonnegative(r.work_ms)
    return dict(cpu_ms=cpu, wait_ms=wait, invalid_wait=invalid_wait, _timed_wait=measured,
                use_rate=r.use_rate, gpu_ms=span,
                gpu_queue_ms=duration(r.gpu_start_s, r.commit_s) if span is not None else None,
                delivery_ms=duration(r.present_s, r.gpu_end_s) if shown and span is not None else None,
                callback_lag_ms=duration(r.present_s, r.callback_s) if shown else None,
                commit_lag_ms=duration(r.present_s, r.commit_s) if shown and not bad_commit else None,
                hud_ms=nonnegative(r.hud_ms), uploads=nonnegative(r.uploads),
                upload_bytes=nonnegative(r.bytes), stream=nonnegative(r.stream),
                poll_ms=nonnegative(r.poll_ms), queued=nonnegative(r.queued))


def fixed_s(r):
    if r.tick is None or r.blend is None or not 0. <= r.blend <= 1.:
        return None
    earlier = r.tick - 1 if r.session_ns is None else r.prior_tick
    if earlier is None or not 0 <= earlier <= r.tick:
        return None
    return (earlier + (r.tick - earlier) * r.blend) / HZ


def pose(r):
    return dict(look=(r.look_x, r.look_y, r.look_z), up=(r.up_x, r.up_y, r.up_z),
                body=(r.qx, r.qy, r.qz, r.qw), eye=(r.eye_x, r.eye_y, r.eye_z))


def motion(a, b, s):
    xyz = (a.x, a.y, a.z), (b.x, b.y, b.z)
    velocities = (a.vx, a.vy, a.vz), (b.vx, b.vy, b.vz)
    dist = math.dist(*xyz) if all(None not in v for v in xyz) else None
    speed = fmean(math.hypot(*v) for v in velocities) if all(None not in v for v in velocities) else None
    travel = 1000. * dist / speed if dist is not None and (speed or 0.) >= 1. else None
    out = dict(distance_m=dist, speed_mps=speed, travel_ms=travel,
               travel_minus_sim_ms=difference(travel, s))
    left, right = pose(a), pose(b)
    for key in left:
        u, v = left[key], right[key]
        if key == "eye":
            step = scale(sub(v, u), 1000.) if None not in u and None not in v else None
        else:
            step = turn(u, v)
        vector = scale(step, 1000. / s) if step is not None and s > 0. else None
        out["_" + key] = vector
        out[key + "_step"] = math.hypot(*step) if step is not None else None
        out[key + "_rate"] = math.hypot(*vector) if vector is not None else None
    return out


def submitted_phase(a, b):
    """Check one submitted step even if it did not reach the display."""
    if (b.attempt != a.attempt + 1 or b.submission != a.submission + 1
            or None in (a.phase_ms, b.phase_ms, b.raw_ms, b.step_ms)):
        return None
    return b.step_ms - b.raw_ms + b.phase_ms - a.phase_ms


def edges(leg):
    """Bridge explicit zero receipts or known rejected attempts. Never invent a missing stamp."""
    first = leg.rows[0].begin_s
    out = []
    prior = None
    zeros = 0
    for i, b in enumerate(leg.rows):
        state = receipt(b)
        if state == "unknown":
            prior = None
            zeros = 0
            continue
        if state == "zero":
            if prior is not None:
                zeros += 1
            continue
        fb = frame(b)
        if prior is not None:
            a, fa = prior
            p = (b.present_s - a.present_s) * 1000.
            s = (b.sim_s - a.sim_s) * 1000.
            target = duration(b.target_s, a.target_s)
            g = (duration(b.gpu_end_s, a.gpu_end_s)
                 if fa["gpu_ms"] is not None and fb["gpu_ms"] is not None else None)
            k = difference(fixed_s(b), fixed_s(a))
            fixed = k * 1000. if k is not None else None
            skipped = b.attempt - a.attempt - (b.submission - a.submission)
            e = Edge(index=i, left=a.submission, right=b.submission, attempt=b.attempt,
                     t_s=round(b.begin_s-first, 8), session_s=b.elapsed_ms/1000.,
                     sim_s=b.sim_s, sim_mid=b.sim_s - s/2000.,
                     display_s=b.present_s-first, mid=b.present_s-first - p/2000.,
                     zeros=zeros, retries=skipped, direct=not zeros and not skipped,
                     p_ms=p, s_ms=s, t_ms=target, g_ms=g, err_ms=s-p,
                     target_err_ms=difference(target, p), sim_minus_target_ms=difference(s, target),
                     fixed_err_ms=difference(s, fixed), phase_residual_ms=submitted_phase(a, b),
                     **fb, **motion(a, b, s))
            e["travel_err_ms"] = difference(e["travel_ms"], p)
            out.append(e)
        prior = b, fb
        zeros = 0
    return out


def continuous(rows, direct=True, moving=False):
    """Do not carry derivatives across even a single missing observation."""
    part = []
    for e in rows:
        valid = (not direct or e["direct"]) and (not moving or e["s_ms"] > 0)
        if part and (not valid or e["left"] != part[-1]["right"]):
            yield part
            part = []
        if valid:
            part.append(e)
    if part:
        yield part


def pairs(block, i, clock, radius, limit=8):
    """Opposite neighbors with interpolation weights, excluding the center point."""
    t = block[i][clock]
    for j in range(1, min(i, len(block)-i-1, limit) + 1):
        a, b = block[i-j], block[i+j]
        dt, du = t - a[clock], b[clock] - t
        if min(dt, du) <= 0 or max(dt, du) > radius:
            break
        yield a, b, du / (dt + du)


def predict(neighbors, k):
    x = [a[k]*w + b[k]*(1.-w) for a, b, w in neighbors if a[k] is not None and b[k] is not None]
    return median(x) if len(x) >= 3 else None


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def outside_chord(current, before, after):
    """Velocity innovation outside the line segment joining local rate estimates.

    A monotonic speed ramp collinear with adjacent rates has no overshoot,
    even when the turn starts inside the wider local reference window.
    """
    span = sub(after, before)
    offset = sub(current, before)
    length2 = dot(span, span)
    projection = min(1., max(0., dot(span, offset)/length2)) if length2 else 0.
    return sub(offset, scale(span, projection))


def reversals(block, vectors, axis):
    """Group up to three consecutive samples per lobe. Require six distinct reversals."""
    chain = []
    for i, vector in vectors:
        phase = 0
        if chain:
            j, other, prev = chain[-1]
            cosine = dot(other, vector)/(math.hypot(*other)*math.hypot(*vector))
            if i-j <= 2 and cosine < -.5:
                phase = prev+1
            elif i-j == 1 and cosine > .5 and (len(chain)<3 or chain[-3][2]!=prev):
                phase = prev
            else:
                chain.clear()
        chain.append((i, vector, phase))
        if phase >= 6:
            for n, _, k in (chain if chain[-2][2] < 6 else chain[-1:]):
                e = block[n]
                if "_osc" not in e:
                    e["_osc"] = {}
                e["_osc"][axis] = k % 2


def plateau_edges(neighbors, k, current, tolerance):
    """Return actual flanking intervals, so body and camera use the same indices."""
    sides = []
    width = 1
    for side in (0, 1):
        for j, pair in enumerate(neighbors[:3]):
            v = pair[side][k]
            if math.dist(v, current) > tolerance:
                # A lone spike on either side cannot define a new background.
                other = neighbors[j+1][side][k] if j+1 < len(neighbors) else None
                if (other is None or math.dist(v, other) > tolerance
                        or math.dist(v, current) < 3.*tolerance):
                    return None
                sides.append(pair[side])
                break
            width += 1
    return sides if len(sides)==2 and width==3 else None


def camera_body(e, axis):
    """A triplet must clear both the independent and the time-matched body check."""
    return e.get("_matched", {}).get(axis, e.get("body_residual"))


def camera_residuals(rows):
    """Measure local overshoot separately from time-induced turn displacement."""
    for block in continuous(rows, moving=True):
        swings = {k: [] for k in ("look", "up", "eye")}
        for i, e in enumerate(block):
            neighbors = list(pairs(block, i, "sim_mid", .22, 6))
            if len(neighbors) < 3:
                continue
            for key in ("body", "look", "up", "eye"):
                k = "_" + key
                if e[k] is None:
                    continue
                supports = []
                for a, b, w in neighbors:
                    if a[k] is None or b[k] is None:
                        break
                    supports.append(tuple(x*w + y*(1.-w) for x, y in zip(a[k], b[k])))
                if len(supports) < 3:
                    continue
                # Three samples per side tolerate one neighboring sample
                # sharing the excursion. A smooth monotonic ramp still lies
                # inside the segment. Bound the claim by the independent
                # centered estimate, especially for frame-by-frame reversals.
                left = tuple(median(c) for c in zip(*(a[k] for a, _, _ in neighbors[:3])))
                right = tuple(median(c) for c in zip(*(b[k] for _, b, _ in neighbors[:3])))
                ref = tuple(median(c) for c in zip(*supports))
                wide = sub(e[k], ref)
                # A flat triplet masks both the median and the middle change.
                # Require two observed boundaries and a corroborating wide change.
                threshold = (10. if key == "eye" else .003 if key == "body" else .01)*1000./e["s_ms"]
                spread = math.hypot(*wide)
                # All angular channels share the same absolute floor. A small
                # amount of jitter or acceleration can ride on a larger step.
                tolerance = max((.5 if key == "eye" else .0005)*1000./e["s_ms"], .10*spread)
                flanks = plateau_edges(neighbors, k, e[k], tolerance) if spread > threshold else None
                bounds = [f[k] for f in flanks] if flanks else None
                local = outside_chord(e[k], *(bounds or (left, right)))
                change = min((local, wide), key=lambda v: math.hypot(*v))
                # A smooth turn can peak between the two reference medians.
                # An instantaneous step cannot exceed BOTH adjacent changes.
                adjacent = max(math.dist(e[k], v) for v in (bounds or (block[i-1][k], block[i+1][k])))
                residual = min(math.hypot(*change), adjacent)*e["s_ms"]/1000.
                e[key + "_residual"] = residual
                if key == "look":
                    e["look_wide"] = math.hypot(*wide) * e["s_ms"]/1000.
                    e["look_timing"] = math.hypot(*ref) * abs(e["err_ms"]) / 1000.
                    e["look_display_rate"] = 1000. * e["look_step"] / e["p_ms"]
                if key == "body":
                    continue
                body = e.get("body_residual")
                if flanks and body is not None:
                    # body_residual already requires three valid pairs, so
                    # both exact body samples selected above are available.
                    shared = outside_chord(e["_body"], *(f["_body"] for f in flanks))
                    body = max(body, math.hypot(*shared)*e["s_ms"]/1000.)
                    if "_matched" not in e:
                        e["_matched"] = {}
                    e["_matched"][key] = body
                floor = 10. if key == "eye" else .01
                body_limit = .003 if key == "eye" else max(.003, .35*residual)
                if residual > floor and body is not None and body < body_limit:
                    swings[key].append((i, change))
        for key, vectors in swings.items():
            reversals(block, vectors, key)
    for e in rows:
        del e._look, e._body, e._up, e._eye


def worst_second(rows):
    """Minimum count of fresh presentations in complete (t, t+1] windows."""
    result = None
    for part in continuous(rows, direct=False):
        times = [part[0]["display_s"] - part[0]["p_ms"] / 1000.] + [e["display_s"] for e in part]
        for i, start in enumerate(times[:-1]):
            if start + 1. > times[-1] + 1.e-6:
                break
            count = bisect_right(times, start + 1. + 1.e-6) - i - 1
            candidate = count, part[i]["left"]
            if result is None or candidate < result:
                result = candidate
    return result or (None, None)


def camera_ready(e, axis):
    return (e.get(axis + "_residual") is not None and e.get("body_residual") is not None
            and e.get("_" + axis + "_floor") is not None)


def adjacent_stats(rows, include_bridges=False):
    """Consecutive pairs within one timing domain. Never step over an excluded interval."""
    deltas = []
    peak = None
    for a,b in zip(rows,rows[1:]):
        if a["right"] != b["left"] or (not include_bridges and not (a["direct"] and b["direct"])):
            continue
        d = abs(b["p_ms"]-a["p_ms"])
        deltas.append(d)
        if not peak or d > peak[0]:
            peak = (d,b["right"])
    prefix = "adj_p_all_" if include_bridges else "adj_p_"
    return {prefix+k:v for k,v in dict(n=len(deltas), rms_ms=rms(deltas), p95_ms=percentile(deltas,95),
                                        max_ms=peak[0] if peak else None, max_right=peak[1] if peak else None).items()}


def train_counts(rows, starts):
    counts = dict(bands_n=0, repeat_n=0, bands_ge100_n=0, repeat_ge100_n=0)
    if starts:
        for row in rows:
            for e in starts.get(row["right"], ()):
                kind = e["kind"]
                counts[kind+"_n"] += 1
                if e["period_ms"] + 2.e-5 >= 100.:
                    counts[kind+"_ge100_n"] += 1
    return counts


def summarize(rows, starts=None):
    result = dict(**train_counts(rows, starts), intervals=len(rows), direct_n=sum(e["direct"] for e in rows),
                  bridges=sum(not e["direct"] for e in rows),
                  zero_sim_n=sum(e["s_ms"] == 0 for e in rows))
    direct = [e for e in rows if e["direct"]]
    p, err = values(rows, "p_ms"), values(rows, "err_ms")
    long_rows = [e for e in rows if e["p_ms"] + 2.e-5 >= 100.]
    result.update(ge100_n=len(long_rows), ge100_direct_n=sum(e["direct"] for e in long_rows),
                  ge100_bridge_n=sum(not e["direct"] for e in long_rows),
                  ge100_stall_n=sum(bool(e.get("stall")) for e in long_rows),
                  first_ge100_right=long_rows[0]["right"] if long_rows else None,
                  **adjacent_stats(rows), **adjacent_stats(rows, include_bridges=True))
    result.update(observed_s=sum(p)/1000., fps=1000./fmean(p) if p else None,
                  p50_ms=percentile(p, 50), p95_ms=percentile(p, 95), p99_ms=percentile(p, 99),
                  longest_ms=max(p, default=None), gt40_n=sum(x > 40.00001 for x in p),
                  err_rms_ms=rms(err), err_gt8_n=sum(abs(x) > 8.00001 for x in err),
                  advance_ratio=sum(values(rows, "s_ms"))/sum(p) if p else None,
                  accumulated_ms=sum(err) if err else None)
    result["worst_1s"], result["worst_left"] = worst_second(rows)
    targets = [e for e in direct if e["t_ms"] is not None]
    result.update(target_n=len(targets), target_err_rms_ms=rms(values(targets, "target_err_ms")),
                  target_matched_err_rms_ms=rms(values(targets, "err_ms")),
                  sim_minus_target_ms=rms(values(targets, "sim_minus_target_ms")),
                  fixed_err_rms_ms=rms(values(direct, "fixed_err_ms")),
                  direct_err_rms_ms=rms(values(direct, "err_ms")),
                  direct_err_p95_ms=percentile([abs(e["err_ms"]) for e in direct], 95),
                  movement_n=len(values(direct, "travel_ms")),
                  travel_err_p95_ms=percentile([abs(v) for v in values(direct, "travel_err_ms")], 95),
                  travel_minus_sim_p95_ms=percentile([abs(v) for v in values(direct, "travel_minus_sim_ms")], 95),
                  travel_err_rms_ms=rms(values(direct, "travel_err_ms")),
                  travel_minus_sim_rms_ms=rms(values(direct, "travel_minus_sim_ms")),
                  look_n=len(values(direct, "look_residual")),
                  body_n=len(values(direct, "body_residual")),
                  g_n=len(values(direct, "g_ms")), g_p95_ms=percentile(values(direct, "g_ms"), 95),
                  uploads_n=len(values(direct, "uploads")), stream_n=len(values(direct, "stream")),
                  up_p95_deg=percentile(values(direct, "up_residual"), 95),
                  up_n=len(values(direct, "up_residual")),
                  eye_n=len(values(direct, "eye_residual")),
                  fixed_n=len(values(direct, "fixed_err_ms")),
                  look_step_p95_deg=percentile(values(direct, "look_step"), 95),
                  eye_step_p95_mm=percentile(values(direct, "eye_step"), 95),
                  look_p95_deg=percentile(values(direct, "look_residual"), 95),
                  look_gt01_n=sum(v > .01 for v in values(direct, "look_residual")),
                  look_wide_gt01_n=sum(v > .01 for v in values(direct, "look_wide")),
                  look_wide_p95_deg=percentile(values(direct, "look_wide"), 95),
                  timing_p95_deg=percentile(values(direct, "look_timing"), 95),
                  body_p95_deg=percentile(values(direct, "body_residual"), 95),
                  eye_p95_mm=percentile(values(direct, "eye_residual"), 95))
    for name in ("cpu", "wait", "gpu", "gpu_queue", "delivery", "callback_lag", "hud"):
        samples = values(direct, name + "_ms")
        result[name + "_n"] = len(samples)
        result[name + "_p50_ms"] = percentile(samples, 50)
        result[name + "_p95_ms"] = percentile(samples, 95)
    for key in ("cadence", "stall", "motion", "camera", "roll", "eye", "same_sim", "recurrent"):
        result[key + "_n"] = sum(bool(e.get(key)) for e in rows)
    for axis in ("look", "up", "eye"):
        result[axis + "_tested_n"] = sum(camera_ready(e, axis) for e in direct)
    result["oscillation_n"] = sum("look" in e.get("_osc", {}) and e.get("camera", False) for e in direct)
    result["baseline_n"] = len(values(rows, "baseline_ms"))
    return result


def matched_tick(hz, ms):
    return (7. < ms < 10.) if hz == 120 else (14.667 <= ms <= 18.667)


def switch_displays(leg, es):
    """Compare actual presentation with the callback on the first new ticket.

    The callback is observed, not the time of the setter or a display grant.
    Only look within adjacent preference runs in a single direct block.
    """
    rows = leg.rows
    for block in continuous(es):
        lo, hi = block[0]["index"]-1, block[-1]["index"]
        for n, edge in enumerate(block):
            change = leg.changes.get(edge["attempt"])
            if not change or change["kind"] != "slot_switch":
                continue
            i = edge["index"]
            previous, ticket = rows[i-1], rows[i]
            cb = ticket.callback_s
            start = i
            while start > lo:
                old = rows[start-1]
                if (old.experiment.policy.pref_hz != change["previous_pref_hz"]
                        or round(old.present_s-cb, 8) <= CLOCK_TOL_S):
                    break
                start -= 1
            change.update(input_source=ticket.input_source, reflight_stage=leg.condition.get("reflight_stage"),
                          left=previous.submission, display_s=edge["display_s"],
                          switch_callback_s=round(cb-rows[0].begin_s, 8),
                          previous_display_minus_callback_ms=round((previous.present_s-cb)*1000., 5),
                          previous_p_ms=block[n-1]["p_ms"] if n else None,
                          old_after_callback_n=i-start,
                          old_after_callback_truncated=start == lo and rows[lo].submission > 1,
                          first_old_after_callback=rows[start].submission if start < i else None)
            for j in range(i, hi+1):
                sample = rows[j].experiment
                if sample.policy.pref_hz != change["slot_pref_hz"]:
                    break
                if matched_tick(sample.policy.pref_hz, sample.slot.slot_tick_ms):
                    change.update(first_matched_tick_right=rows[j].submission,
                                  first_matched_tick_attempt=rows[j].attempt,
                                  first_matched_tick_ms=sample.slot.slot_tick_ms)
                    break


def policy_timings(leg, es):
    """Attach directly measured change edges. Keep cross-request intervals out of each condition."""
    rows = leg.rows
    first = rows[0].experiment
    if not first or not first.policy or not first.policy.pref_hz:
        return {}
    if leg.changes:
        switch_displays(leg, es)
    buckets = {60: [], 120: []}
    cross = 0
    for e in es:
        if not e["direct"]:
            continue
        if e["attempt"] in leg.changes:
            leg.changes[e["attempt"]].update({k:e[k] for k in ("p_ms","s_ms","g_ms","t_ms","err_ms")})
        i = e["index"]
        hz = rows[i].experiment.policy.pref_hz
        if hz == rows[i-1].experiment.policy.pref_hz:
            buckets[hz].append(e)
        else:
            cross += 1
    out = dict(slot_cross_direct_n=cross)
    for hz, group in buckets.items():
        p, g = values(group, "p_ms"), values(group, "g_ms")
        matched = []
        for e in group:
            ticks = [rows[i].experiment.slot.slot_tick_ms for i in (e["index"]-1, e["index"])]
            if all(matched_tick(hz, t) for t in ticks):
                matched.append(e)
        # Three consecutive submissions are required for a same-request ΔP.
        # Filtering cannot bridge intervening preferences or unconfirmed ticks.
        stats = dict(direct_n=len(group), p50_ms=percentile(p, 50), p95_ms=percentile(p, 95),
                     s50_ms=percentile(values(group, "s_ms"), 50), g_n=len(g), g50_ms=percentile(g, 50),
                     err_rms_ms=rms(values(group, "err_ms")), movement_n=len(values(group, "travel_ms")),
                     travel_err_rms_ms=rms(values(group, "travel_err_ms")),
                     travel_minus_sim_rms_ms=rms(values(group, "travel_minus_sim_ms")),
                     ge100_n=sum(t+2.e-5 >= 100. for t in p), **adjacent_stats(group),
                     matched_tick_n=len(matched), matched_tick_p50_ms=percentile(values(matched, "p_ms"), 50),
                     matched_tick_err_rms_ms=rms(values(matched, "err_ms")))
        stats.update({"matched_tick_"+k:v for k,v in adjacent_stats(matched).items()})
        out.update({f"slot_{hz}_{key}": value for key, value in stats.items()})
    return out


def rate_counts(rows):
    """Count submitted target admissions separately from observed step changes."""
    yes = sum(r.use_rate == 1 for r in rows)
    no = sum(r.use_rate == 0 for r in rows)
    checked = [r for r in rows if r.use_rate == 1 and r.raw_ms is not None and r.raw_ms >= 0
               and r.step_ms is not None and r.step_ms >= 0]
    # Observed values only. This does not identify the OS, branch or internal state.
    guarded = sum(r.clock == 4 and link(r) == "link" and r.wall_ms is not None
                  and 100. <= r.wall_ms < 150. and 0. < r.raw_ms <= 100.
                  and r.step_ms == r.raw_ms for r in checked)
    return dict(use_rate_1_n=yes, use_rate_0_n=no, use_rate_unknown_n=len(rows)-yes-no,
                use_rate_guard_compatible_n=guarded,
                use_rate_checked_n=len(checked), use_rate_changed_n=sum(r.step_ms != r.raw_ms for r in checked))


def sample_groups(leg, es):
    """Origins are the start of the retained leg, not necessarily app launch."""
    first = leg.rows[0].begin_s
    for lo, hi, label in (*COLD, (0., float("inf"), "first60")):
        if label == "first60":
            samples = leg.rows[:60]
            group = [e for e in es if e["index"] < 60]
        else:
            samples = [r for r in leg.rows if lo <= round(r.begin_s-first, 8) < hi]
            group = [e for e in es if lo <= e["t_s"] < hi]
        if samples:
            yield label, samples, group
    if round(leg.rows[-1].begin_s-first, 8) < 5.:
        return
    # Only observed buckets, even if the clock spans a long suspension.
    samples_by_bin, edges_by_bin = {}, {}
    for r in leg.rows:
        lo = int(round(r.begin_s-first, 8)//5)*5
        samples_by_bin.setdefault(lo, []).append(r)
    for e in es:
        lo = int(e["t_s"]//5)*5
        edges_by_bin.setdefault(lo, []).append(e)
    for lo,samples in samples_by_bin.items():
        yield f"{lo}-{lo+5}s", samples, edges_by_bin.get(lo, [])


def windows(leg, es, starts=None):
    for label,samples,group in sample_groups(leg, es):
        yield dict(window=label, submitted=len(samples),
                   window_span_s=round(samples[-1].begin_s-samples[0].begin_s, 8),
                   shown=sum(receipt(r) == "shown" for r in samples),
                   first=samples[0].submission, last=samples[-1].submission,
                   max_cpu_ms=max((r.work_ms for r in samples
                                   if r.work_ms is not None and r.work_ms >= 0), default=None),
                   **rate_counts(samples), **policy_counts(samples), **summarize(group, starts))
