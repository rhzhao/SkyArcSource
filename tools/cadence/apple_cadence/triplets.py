"""Inspect three-interval peak spacing in a verified Apple flight. No v2 writes."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import fmean, median
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import diagnose
from findings import four_beats
import flight_policy
import intake
from metrics import CLOCK_TOL_S, continuous, edges, matched_tick, rms

PROMINENCE_MS = 7.5


def spacing(block):
    # Both neighbors must be inside the same block. Distance is in P intervals.
    peaks = [b for a, b, c in zip(block, block[1:], block[2:])
             if b["p_ms"] - max(a["p_ms"], c["p_ms"]) >= PROMINENCE_MS - CLOCK_TOL_S * 1000]
    gaps, times = [], []
    streak = best = 0
    span = None
    for a, b in zip(peaks, peaks[1:]):
        gaps.append(b["right"] - a["right"])
        times.append(round((b["display_s"] - a["display_s"]) * 1000, 5))
        streak = streak + 1 if gaps[-1] == 3 else 0
        if streak > best:
            best, span = streak, [b["right"] - 3 * streak, b["right"]]
    return dict(peak_right=[p["right"] for p in peaks], gap_intervals=gaps, gap_ms=times,
                gap3_n=gaps.count(3), longest_gap3_n=best, longest_peak_span=span)


def delta(series):
    return [b - a for a, b in zip(series, series[1:])]


def variation(block):
    p = [e["p_ms"] for e in block]
    g = [e["g_ms"] for e in block]
    # D is time from GPU end to presentation. P = G + delta(D).
    dp, dg = delta(p), delta(g)
    dd = [x - y for x, y in zip(dp, dg)]
    return dict(intervals=len(p), adjacent_n=len(dp), p_mean_ms=fmean(p), g_mean_ms=fmean(g),
                dp_rms_ms=rms(dp), dg_rms_ms=rms(dg), d2_delivery_rms_ms=rms(dd),
                cross_ms2=2 * fmean(x * y for x, y in zip(dg, dd)) if dp else None,
                s_minus_p_rms_ms=rms([e["s_ms"] - e["p_ms"] for e in block]),
                relative_step_rms=rms([e["s_ms"] / e["p_ms"] - 1 for e in block]))


def domain(r):
    x = r.experiment
    return (x.slot.slot_mode, *x.policy, r.use_rate)


def four_by_tick(leg, block):
    """One four-spacing window spans five submissions, including its left anchor."""
    counts, hits = four_beats(leg, block)
    right = [e["right"] for e in hits]
    mode, hz, *_ = domain(leg.rows[block[0]["index"]-1])
    matched_n, matched = 0, []
    if mode == 5 and hz in (60, 120):
        peaks = set(right)
        run = 0
        for i in range(block[0]["index"]-1, block[-1]["index"]+1):
            row = leg.rows[i]
            tick = row.experiment.slot.slot_tick_ms
            run = run + 1 if matched_tick(hz, tick) else 0
            if run >= 5:
                matched_n += 1
                peak = leg.rows[i-1].submission
                if peak in peaks:
                    matched.append(peak)
    return dict(four_windows_n=counts["four_windows_n"], four_right=right,
                matched_four_windows_n=matched_n, matched_four_right=matched)


def queue_timing(leg, block, peaks):
    """Compare commits at the displayed frame and two submissions later.

    Require three consecutive direct intervals under the same control. A later
    acquire can overlap the original display, so preserve the signed offset.
    """
    rows = leg.rows
    bins = {name: [] for name in ("lt19", "19to27", "ge27", "four")}
    rejected = Counter()
    for i in range(len(block) - 2):
        e, middle, later = block[i:i+3]
        a, b, c, d = rows[e["index"]-1:later["index"]+1]
        if any(r.reset or r.history for r in (a, b, c, d)):
            rejected["history"] += 1
            continue
        # A reported wait without actual clock bounds cannot prove ordering.
        if (not a.commit_s or a.commit_s <= 0
                or any(x["_timed_wait"] is None for x in (e, middle, later))
                or not a.commit_s < b.commit_s < c.commit_s < d.commit_s):
            rejected["clock"] += 1
            continue
        sample = (e["p_ms"], e["g_ms"], e["delivery_ms"],
                  (b.commit_s-a.commit_s)*1000, (d.commit_s-c.commit_s)*1000,
                  e["_timed_wait"], later["_timed_wait"], (d.acquired_s-b.present_s)*1000)
        ticks = round(e["p_ms"] * 100_000)
        bins["lt19" if ticks < 1_900_000 else "19to27" if ticks < 2_700_000 else "ge27"].append(sample)
        if e["right"] in peaks:
            bins["four"].append(sample)

    def stats(samples):
        if not samples:
            return {"n": 0}
        fields = ("p_ms", "g_ms", "delivery_ms", "commit_step_ms", "commit_step_plus2_ms",
                  "wait_ms", "wait_plus2_ms", "return_from_display_plus2_ms")
        return dict(n=len(samples), medians=dict(zip(fields, map(median, zip(*samples)))),
                    commit_ge25=sum(round(x[3]*100_000) >= 2_500_000 for x in samples),
                    commit_plus2_ge25=sum(round(x[4]*100_000) >= 2_500_000 for x in samples),
                    wait_plus2_ge25=sum(round(x[6]*100_000) >= 2_500_000 for x in samples),
                    near_return=sum(round(abs(x[7])*100_000) <= 100_000 for x in samples))

    return dict(no_followup=min(2, len(block)), rejected=rejected,
                groups={key: stats(v) for key, v in bins.items()})


def summarize(leg):
    rows = leg.rows
    rejected = Counter()
    usable = []
    for e in edges(leg):
        a, b = rows[e["index"]-1], rows[e["index"]]
        if not e["direct"]:
            rejected["bridge"] += 1
        elif domain(a) != domain(b):
            rejected["control_change"] += 1
        elif e["s_ms"] <= 0:
            rejected["stationary"] += 1
        elif not e["g_ms"] or e["delivery_ms"] is None or a.present_s < a.gpu_end_s:
            rejected["gpu_gap"] += 1
        else:
            usable.append(e)
    blocks = []
    for block in continuous(usable, moving=True):
        a, b = rows[block[0]["index"]-1], rows[block[-1]["index"]]
        mode, hz, changes, reason, rate = domain(a)
        fine = sum(7 < rows[e["index"]].experiment.slot.slot_tick_ms < 10 for e in block)
        four = four_by_tick(leg, block)
        blocks.append(dict(left=a.submission, right=b.submission, sim_s=[a.sim_s, b.sim_s],
                           mode=mode, preferred_hz=hz, changes=changes, reason=reason, use_rate=rate,
                           fine_right_n=fine, **spacing(block), **variation(block),
                           **four, queue_timing=queue_timing(leg, block, set(four["four_right"]))))
    r = rows[0]
    return dict(run=leg.name, boundary=leg.reason, segment=r.segment, period=r.period, marker=r.marker,
                timing=intake.link(r), thermal=r.thermal, low_power=r.low_power,
                first=r.submission, last=rows[-1].submission, rejected_intervals=rejected, blocks=blocks)


def stamps(paths):
    return [(s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
            for s in map(Path.lstat, paths)]


def screen(root):
    paths = [root / "data/cadence.csv"]
    files = paths + [root / "run.json", root / "console.log"]
    before = stamps(files)
    # The public report intentionally omits individual edges. Re-open the same
    # immutable snapshot through the bound reader, never an unverified CSV.
    audit = diagnose.analyze(paths, arc07=True, flight_run=root)["audit"]
    policy = flight_policy.bind(paths, True, root)
    data, check = intake.load(paths, policy=policy)
    if (stamps(files) != before or check["flight_policy"] != audit["flight_policy"]
            or check["input_rows"] != audit["input_rows"]):
        raise intake.InputIssue("采集快照在复读时发生变化。")
    parts = [summarize(leg) for leg in intake.legs(data, check, arc07=True)]
    return dict(kind="presentation_peak_spacing", prominence_ms=PROMINENCE_MS,
                flight_policy=audit["flight_policy"], zero=audit["zero"],
                non_submission=audit["non_submission"], legs=parts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flight-run", required=True, type=Path)
    try:
        print(json.dumps(screen(parser.parse_args().flight_run), allow_nan=False))
    except intake.InputIssue as error:
        parser.error(str(error))
    except (OSError, ValueError):
        parser.error("无法读取稳定的飞行记录或输出结果。")
