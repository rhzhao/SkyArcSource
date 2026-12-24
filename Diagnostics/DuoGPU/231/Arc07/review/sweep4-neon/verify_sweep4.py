"""Independent CPU verification & adversarial self-tests for Arc07 sweep4 review.
Read-only on all Arc07 inputs; writes only inside D/review/sweep4-neon.
"""
if not __debug__:
    raise SystemExit("Must run without -O/-OO")

import csv
import hashlib
import importlib.util
import io
import json
import os
import re
import statistics as st
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07")
OUT = D / "review/sweep4-neon"
TMP = OUT / "tmp"
TMP.mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_xml_table(path: Path, expected_schema: str):
    node = None
    ids = {}
    fields = None
    rows = []

    def resolve(el):
        if "ref" in el.attrib:
            return ids[el.attrib["ref"]]
        for ch in el:
            resolve(ch)
        val = el.text.strip() if el.text and el.text.strip() else el.attrib.get("fmt", "")
        if "id" in el.attrib:
            ids[el.attrib["id"]] = val
        return val

    for event, el in ET.iterparse(path, events=("start", "end")):
        if event == "start":
            if el.tag == "node":
                assert node is None
                node = el
                ids = {}
                fields = None
        elif el.tag == "schema":
            assert el.attrib.get("name") == expected_schema
            fields = [m.text for m in el.findall(".//mnemonic")]
        elif el.tag == "row":
            rows.append(dict(zip(fields, (resolve(c) for c in el))))
            node.remove(el)
            el.clear()
        elif el.tag == "node":
            node = None
            el.clear()
    return rows


def merge_intervals(iv):
    if not iv:
        return []
    out = []
    for a, b in sorted(iv):
        assert a < b
        if out and a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1][1] = b
        else:
            out.append([a, b])
    return out


def union_len(iv):
    return sum(b - a for a, b in merge_intervals(iv))


def verify_manifests():
    res = {}
    pins_path = D / "tools/trace4/pins.sha256"
    pins_sha = sha256_file(pins_path)
    expected_pins = "742a29912242dba74d12652ee5cffbb8de988dbddd0a7de93a665b5c998505c9"
    assert pins_sha == expected_pins, f"pins sha mismatch: {pins_sha}"
    pins_entries = []
    for line in pins_path.read_text().splitlines():
        h, rel = line.split("  ", 1)
        got = sha256_file(D / rel)
        assert got == h, f"Mismatch in pins: {rel}"
        pins_entries.append(rel)

    b1_sums = D / "jobs/B1/trace2/SHA256SUMS"
    b1_entries = []
    for line in b1_sums.read_text().splitlines():
        h, rel = line.split("  ", 1)
        got = sha256_file(D / rel)
        assert got == h, f"Mismatch in B1 SHA256SUMS: {rel}"
        b1_entries.append(rel)

    b1_src = D / "jobs/B1/trace2/sources.sha256"
    b1_src_entries = []
    for line in b1_src.read_text().splitlines():
        h, rel = line.split("  ", 1)
        got = sha256_file(D / rel)
        assert got == h, f"Mismatch in B1 sources.sha256: {rel}"
        b1_src_entries.append(rel)

    res["pins_sha256"] = pins_sha
    res["pins_ok_count"] = len(pins_entries)
    res["b1_sha256sums_ok_count"] = len(b1_entries)
    res["b1_sources_ok_count"] = len(b1_src_entries)
    return res


def verify_trace4_and_swept4():
    res = {}
    M = D / "analysis/metal"
    S4 = M / "swept4"
    S2 = M / "swept2"
    target_pid = json.loads((D / "runs/10-trace/target.json").read_text())["pid"]
    proc = f"SkyArcApple ({target_pid})"

    # Load raw tables
    gpu_rows = parse_xml_table(M / "metal-gpu-intervals.xml", "metal-gpu-intervals")
    enc_rows = [r for r in parse_xml_table(M / "metal-application-encoders-list.xml", "metal-application-encoders-list") if r["process"] == proc]
    state_info = parse_xml_table(M / "gpu-performance-state-info.xml", "gpu-performance-state-info")
    state_rows = parse_xml_table(M / "gpu-performance-state-intervals.xml", "gpu-performance-state-intervals")

    j2_cmds = list(csv.DictReader((M / "join2/commands.csv").open()))
    flight_rows = list(csv.DictReader((D / "runs/10-trace/data/flight.csv").open()))
    nora_rows = list(csv.DictReader((D / "runs/10-trace/data/nora.csv").open()))

    s4_frames = list(csv.DictReader((S4 / "frames.csv").open()))
    s2_frames = list(csv.DictReader((S2 / "frames.csv").open()))
    s4_slices = list(csv.DictReader((S4 / "fragment-slices.csv").open()))
    s4_devrt = list(csv.DictReader((S4 / "device-rt.csv").open()))
    s4_conc = list(csv.DictReader((S4 / "concurrency.csv").open()))
    s4_state = list(csv.DictReader((S4 / "state.csv").open()))
    s4_audit = json.loads((S4 / "audit.json").read_text())

    # 1. Check sameF_ns / sameV_ns independently for all 831 commands + deep dive on serial 23 and 696
    enc_map = {r["encoder-id"]: r for r in enc_rows}
    by_channel = {"Fragment": [], "Vertex": []}
    cmd_intervals = defaultdict(lambda: {"Fragment": [], "Vertex": []})
    for idx, r in enumerate(gpu_rows):
        ch = r["channel-name"]
        a = int(r["start"])
        b = a + int(r["duration"])
        is_mapped = (r["process"] == proc and r["encoder-id"] in enc_map)
        cmd = r["cmdbuffer-id"] if is_mapped else None
        stg = enc_map[r["encoder-id"]]["encoder-label"] if is_mapped else ("unmapped_target" if r["process"] == proc else "not_target")
        if stg in ("Render Command 7", "Render Command 8"):
            stg = "unlabeled"
        by_channel[ch].append((idx, a, b, cmd, stg, is_mapped))
        if is_mapped:
            cmd_intervals[cmd][ch].append((idx, a, b, stg))

    cmd_by_serial = {int(r["serial"]): r["cmd"] for r in s4_frames}
    serial_by_cmd = {r["cmd"]: int(r["serial"]) for r in s4_frames}

    mismatches = 0
    diff_vs_s2 = Counter()
    for f4, f2 in zip(s4_frames, s2_frames):
        cmd = f4["cmd"]
        for col, ch in [("sameF_ns", "Fragment"), ("sameV_ns", "Vertex")]:
            overlaps = []
            for idx, a, b, _ in cmd_intervals[cmd][ch]:
                for idx2, x, y, _, _, _ in by_channel[ch]:
                    if idx2 == idx:
                        continue
                    lo = max(a, x)
                    hi = min(b, y)
                    if lo < hi:
                        overlaps.append((lo, hi))
            got = union_len(overlaps)
            if got != int(f4[col]):
                mismatches += 1
            if got != int(f2[col]):
                diff_vs_s2[col + "_rows"] += 1
                diff_vs_s2[col + "_over_ns"] += int(f2[col]) - got
    assert mismatches == 0

    # Deep dive serial 23 & serial 696
    def inspect_serial(ser):
        cmd = cmd_by_serial[ser]
        f4 = next(r for r in s4_frames if int(r["serial"]) == ser)
        f2 = next(r for r in s2_frames if int(r["serial"]) == ser)
        own_f_overlaps = []
        for idx, a, b, stg in cmd_intervals[cmd]["Fragment"]:
            for idx2, x, y, cmd2, stg2, mapped2 in by_channel["Fragment"]:
                if idx2 == idx:
                    continue
                lo, hi = max(a, x), min(b, y)
                if lo < hi:
                    own_f_overlaps.append(dict(own_stage=stg, other_serial=serial_by_cmd.get(cmd2, None), other_stage=stg2, mapped=mapped2, lo=lo, hi=hi, ns=hi - lo))
        # Also check clip [297452625, 297483291) for serial 23
        clip_info = None
        if ser == 23:
            ca, cb = 297452625, 297483291
            v_hits = [dict(stage=stg, lo=a, hi=b, overlap=max(0, min(b, cb) - max(a, ca))) for _, a, b, stg in cmd_intervals[cmd]["Vertex"] if max(a, ca) < min(b, cb)]
            f_hits = [dict(stage=stg, lo=a, hi=b, overlap=max(0, min(b, cb) - max(a, ca))) for _, a, b, stg in cmd_intervals[cmd]["Fragment"] if max(a, ca) < min(b, cb)]
            all_f_hits = [dict(serial=serial_by_cmd.get(c2), stage=s2, mapped=m2, lo=x, hi=y, overlap=min(y, cb) - max(x, ca)) for _, x, y, c2, s2, m2 in by_channel["Fragment"] if max(x, ca) < min(y, cb)]
            clip_info = dict(clip=[ca, cb], clip_ns=cb - ca, own_V=v_hits, own_F=f_hits, global_F=all_f_hits)
        return dict(
            serial=ser,
            swept2_sameF_ns=int(f2["sameF_ns"]),
            swept4_sameF_ns=int(f4["sameF_ns"]),
            delta_ns=int(f2["sameF_ns"]) - int(f4["sameF_ns"]),
            own_F_overlap_union_ns=union_len([(o["lo"], o["hi"]) for o in own_f_overlaps]),
            own_F_overlap_count=len(own_f_overlaps),
            own_F_overlaps=own_f_overlaps,
            clip_297452625=clip_info,
        )

    res["same_channel_audit"] = dict(
        mismatches=mismatches,
        diff_vs_s2=dict(diff_vs_s2),
        serial_23=inspect_serial(23),
        serial_696=inspect_serial(696),
    )

    # 2. Check 258 performance state rows
    pp = [(int(r["start"]), int(r["start"]) + int(r["duration"]), r["gpu-performance-state"], r["is-induced"]) for r in state_rows]
    assert len(pp) == 258 and len(s4_state) == 258
    for (a, b, l, ind), sr in zip(pp, s4_state):
        assert (a, b, l, ind) == (int(sr["lo"]), int(sr["hi"]), sr["label"], sr["induced"])
    pair_breakdown = Counter()
    gap_durations = []
    label_transitions_contiguous = Counter()
    label_transitions_across_gap = Counter()
    for (a1, b1, l1, _), (a2, b2, l2, _) in zip(pp, pp[1:]):
        assert a1 < b1 <= a2 < b2
        contiguous = (b1 == a2)
        same = (l1 == l2)
        pair_breakdown[("contiguous" if contiguous else "gap") + "_" + ("same" if same else "diff")] += 1
        if not contiguous:
            gap_durations.append(a2 - b1)
            if not same:
                label_transitions_across_gap[f"{l1}->{l2}"] += 1
        else:
            if not same:
                label_transitions_contiguous[f"{l1}->{l2}"] += 1

    # Check if GPU is active during the 63 gaps in state.csv
    all_gpu_spans = merge_intervals([(int(r["start"]), int(r["start"]) + int(r["duration"])) for r in gpu_rows])
    gap_intervals = [(b1, a2) for (_, b1, _, _), (a2, _, _, _) in zip(pp, pp[1:]) if b1 < a2]
    gap_gpu_overlap_ns = 0
    gaps_with_gpu_active = 0
    for ga, gb in gap_intervals:
        ov = sum(max(0, min(gb, b) - max(ga, a)) for a, b in all_gpu_spans if a < gb and b > ga)
        gap_gpu_overlap_ns += ov
        if ov > 0:
            gaps_with_gpu_active += 1

    # Check contiguous same-label splits: do they align with GPU frame boundaries or why are they split?
    contig_same_count = pair_breakdown["contiguous_same"]
    res["perf_state_audit"] = dict(
        consistent_state_available=state_info[0]["consistent-state-available"],
        consistent_state_enabled=state_info[0]["consistent-state-enabled"],
        consistent_state_sustained=state_info[0]["consistent-state-sustained"],
        total_rows=len(pp),
        first_ns=pp[0][0],
        last_ns=pp[-1][1],
        induced_counts=dict(Counter(x[3] for x in pp)),
        label_counts=dict(Counter(x[2] for x in pp)),
        pair_breakdown=dict(pair_breakdown),
        distinct_labels_across_rows=pair_breakdown["contiguous_diff"] + pair_breakdown["gap_diff"],
        contiguous_label_changes=pair_breakdown["contiguous_diff"],
        gaps_count=len(gap_intervals),
        gap_min_ns=min(gap_durations),
        gap_median_ns=st.median(gap_durations),
        gap_max_ns=max(gap_durations),
        gap_total_ns=sum(gap_durations),
        gaps_with_gpu_active=gaps_with_gpu_active,
        gap_gpu_overlap_ns=gap_gpu_overlap_ns,
        contiguous_transitions=dict(label_transitions_contiguous),
        gap_transitions=dict(label_transitions_across_gap),
    )

    # 3. Check last-frame / low_partial denominator & counter boundary
    rt_t = np.load(M / "rt2a/time_ns.npy", mmap_mode="r")
    rt_p = np.load(M / "rt2a/pct.npy", mmap_mode="r")
    last_tick = int(rt_t[-1])
    forward_end = last_tick + 2750
    first_tick = int(rt_t[0])

    flight_lp = [r for r in flight_rows if Decimal("18.5") <= Decimal(r["t"]) < Decimal("19.5")]
    nora_lp = [r for r in nora_rows if Decimal("18.5") <= Decimal(r["t"]) < Decimal("19.5")]
    j2_lp_all = [r for r in j2_cmds if Decimal("18.5") <= Decimal(r["t"]) < Decimal("19.5")]
    j2_lp_elig = [r for r in j2_lp_all if r["eligible"] == "True"]
    j2_lp_inelig = [r for r in j2_lp_all if r["eligible"] != "True"]

    # Check tail frames serial 842..853
    tail_frames = []
    for ser in range(842, 854):
        f4 = next(r for r in s4_frames if int(r["serial"]) == ser)
        cmd = f4["cmd"]
        f_spans = [(a, b, stg) for _, a, b, stg in cmd_intervals[cmd]["Fragment"]]
        v_spans = [(a, b, stg) for _, a, b, stg in cmd_intervals[cmd]["Vertex"]]
        tail_frames.append(dict(
            serial=ser,
            t=f4["t"],
            eligible=f4["eligible"],
            reason=f4.get("reason", ""),
            start_ns=int(f4["start_ns"]),
            end_ns=int(f4["end_ns"]),
            live_ns=int(f4["live_ns"]),
            entirely_out=int(f4["entirely_out"]),
            outside_ns=int(f4["outside_ns"]),
            delta_end_vs_last_tick_ns=int(f4["end_ns"]) - last_tick,
            delta_start_vs_last_tick_ns=int(f4["start_ns"]) - last_tick,
            n_V=len(v_spans),
            n_F=len(f_spans),
        ))

    # Check global max gpu_end_ns owner
    max_gpu_row = max(gpu_rows, key=lambda r: int(r["start"]) + int(r["duration"]))
    max_gpu_end = int(max_gpu_row["start"]) + int(max_gpu_row["duration"])
    max_gpu_cmd = max_gpu_row["cmdbuffer-id"]
    max_gpu_serial = serial_by_cmd.get(max_gpu_cmd)

    # Check max eligible gpu_end_ns
    elig_cmds = {r["cmd"] for r in s4_frames if r["eligible"] == "True"}
    max_elig_end = max(int(r["end_ns"]) for r in s4_frames if r["eligible"] == "True")
    max_elig_serial = max((r for r in s4_frames if r["eligible"] == "True"), key=lambda r: int(r["end_ns"]))["serial"]

    # Check low_partial device-rt used counts by stage & condition
    lp_devrt = [
        dict(stage=r["stage"], condition=r["condition"], frames=int(r["frames"]), seen=int(r["seen"]), used=int(r["used"]), retained_slices=int(r["retained_slices"]))
        for r in s4_devrt if r["window"] == "low_partial" and r["condition"] in ("single", "opposite") and (int(r["seen"]) > 0)
    ]

    # Check if ANY slice in fragment-slices.csv crosses last_tick or forward_end
    near_end_slices = [
        dict(serial=r["serial"], stage=r["stage"], cond=r["condition"], lo=int(r["lo"]), hi=int(r["hi"]), retain=r["retain"], filter=r["filter"])
        for r in s4_slices if int(r["hi"]) > last_tick - 50000 and int(r["lo"]) <= forward_end + 50000
    ]

    res["tail_and_denominator_audit"] = dict(
        first_tick=first_tick,
        last_tick=last_tick,
        forward_end=forward_end,
        max_gpu_end_ns=max_gpu_end,
        max_gpu_end_serial=max_gpu_serial,
        max_gpu_end_eligible=max_gpu_cmd in elig_cmds,
        max_gpu_end_vs_last_tick_ms=(max_gpu_end - last_tick) / 1e6,
        max_elig_end_ns=max_elig_end,
        max_elig_serial=int(max_elig_serial),
        max_elig_vs_last_tick_ms=(max_elig_end - last_tick) / 1e6,
        flight_low_partial_count=len(flight_lp),
        flight_low_partial_serial_range=[int(nora_lp[0]["serial"]), int(nora_lp[-1]["serial"])],
        join2_low_partial_all=len(j2_lp_all),
        join2_low_partial_eligible=len(j2_lp_elig),
        join2_low_partial_ineligible=[int(r["serial"]) for r in j2_lp_inelig],
        missing_from_trace_in_lp=len(flight_lp) - len(j2_lp_all),
        tail_frames_842_853=tail_frames,
        near_counter_end_slices=near_end_slices,
        low_partial_device_rt_summary=lp_devrt,
    )

    # 4. Check fragment-slices.csv filter invariant & roof retained gaps & strict_pct
    filter_invariant_ok = all((r["retain"] == "True") == (r["filter"] == "") for r in s4_slices)
    filter_reasons = Counter(r["filter"] for r in s4_slices)
    retained_with_gap = [
        dict(serial=r["serial"], t=r["t"], stage=r["stage"], condition=r["condition"], ns=int(r["ns"]), largest_gap_ns=int(r["largest_gap_ns"]), inner_n=int(r["inner_n"]), continuous=r["continuous"])
        for r in s4_slices if r["retain"] == "True" and int(r["largest_gap_ns"]) > 0
    ]
    res["slice_filter_and_gaps"] = dict(
        total_slices=len(s4_slices),
        filter_invariant_ok=filter_invariant_ok,
        filter_reason_counts=dict(filter_reasons),
        retained_with_gap=retained_with_gap,
    )

    # 5. Deep dive on 4.71% phase meaning (unweighted slice midpoint vs duration-weighted vs sample-weighted vs frame-level)
    def phase_audit(win_lo, win_hi, stage_name, cond_name):
        lo_d, hi_d = Decimal(win_lo), Decimal(win_hi)
        rows = [
            r for r in s4_slices
            if r["eligible"] == "True" and lo_d <= Decimal(r["t"]) < hi_d
            and r["stage"] == stage_name and r["condition"] == cond_name
            and r["retain"] == "True"
        ]
        # Verify phase_pct formula from raw detail[k]
        mids = []
        durs = []
        ns_list = []
        sample_positions = []
        by_frame = defaultdict(list)
        for r in rows:
            cmd = r["cmd"]
            f_iv = [(a, b) for _, a, b, s in cmd_intervals[cmd]["Fragment"] if s == stage_name]
            first = min(a for a, _ in f_iv)
            last = max(b for _, b in f_iv)
            a, b = int(r["lo"]), int(r["hi"])
            mid_pct = 50.0 * (a + b - 2 * first) / (last - first)
            assert abs(mid_pct - float(r["phase_pct"])) < 1e-9
            mids.append(mid_pct)
            durs.append(b - a)
            ns_list.append(int(r["inner_n"]))
            by_frame[int(r["serial"])].append((a, b, first, last, mid_pct, int(r["inner_n"])))
            # Exact inner tick positions
            i0 = int(rt_t.searchsorted(a + 2750, "left"))
            i1 = int(rt_t.searchsorted(b - 2750, "right"))
            assert i1 - i0 == int(r["inner_n"])
            for tick in rt_t[i0:i1]:
                sample_positions.append(100.0 * (int(tick) - first) / (last - first))

        mids_s = sorted(mids)
        # Duration-weighted percentiles of slice midpoints
        pairs = sorted(zip(mids, durs))
        tot_d = sum(durs)
        def wquant(q):
            acc = 0
            for m, d in pairs:
                acc += d
                if acc >= q * tot_d:
                    return m
            return pairs[-1][0]

        sp = np.array(sample_positions, dtype=np.float64)
        # Duration buckets by actual interval overlap with [0,25), [25,50), [50,75), [75,100]% of stage
        q_dur = [0.0, 0.0, 0.0, 0.0]
        for r in rows:
            cmd = r["cmd"]
            f_iv = [(a, b) for _, a, b, s in cmd_intervals[cmd]["Fragment"] if s == stage_name]
            first = min(a for a, _ in f_iv)
            last = max(b for _, b in f_iv)
            span = last - first
            a, b = int(r["lo"]), int(r["hi"])
            for qi in range(4):
                qa = first + span * qi / 4.0
                qb = first + span * (qi + 1) / 4.0
                ov = max(0.0, min(b, qb) - max(a, qa))
                q_dur[qi] += ov

        # Check top 10 longest slices
        longest = sorted(
            [dict(serial=int(r["serial"]), ns=int(r["ns"]), inner_n=int(r["inner_n"]), start_pct=round(100*(int(r["lo"])-min(x[0] for x in by_frame[int(r["serial"])]))/1, 2) if False else None, mid_pct=round(float(r["phase_pct"]), 2), guard_pct=round(float(r["guard_pct"]), 2)) for r in rows],
            key=lambda x: -x["ns"]
        )[:8]
        # Compute exact start/end pct for top 8 longest
        top8 = []
        for r in sorted(rows, key=lambda x: -int(x["ns"]))[:8]:
            cmd = r["cmd"]
            f_iv = [(a, b) for _, a, b, s in cmd_intervals[cmd]["Fragment"] if s == stage_name]
            first = min(a for a, _ in f_iv)
            last = max(b for _, b in f_iv)
            a, b = int(r["lo"]), int(r["hi"])
            top8.append(dict(
                serial=int(r["serial"]),
                dur_ms=round((b - a) / 1e6, 3),
                start_pct=round(100 * (a - first) / (last - first), 2),
                end_pct=round(100 * (b - first) / (last - first), 2),
                mid_pct=round(float(r["phase_pct"]), 2),
                inner_n=int(r["inner_n"]),
                guard_pct=round(float(r["guard_pct"]), 2),
            ))

        # Check duration of slices with mid < 25% vs >= 25%
        dur_mid_lt10 = sum(d for m, d in pairs if m < 10.0) / tot_d * 100
        dur_mid_lt25 = sum(d for m, d in pairs if m < 25.0) / tot_d * 100
        dur_mid_lt50 = sum(d for m, d in pairs if m < 50.0) / tot_d * 100
        cnt_mid_lt10 = sum(1 for m in mids if m < 10.0)
        cnt_mid_lt25 = sum(1 for m in mids if m < 25.0)
        cnt_mid_lt50 = sum(1 for m in mids if m < 50.0)

        return dict(
            slices=len(rows),
            frames=len(by_frame),
            total_ms=round(tot_d / 1e6, 3),
            samples=int(len(sp)),
            unweighted_mid_pct=dict(
                p10=round(float(np.percentile(mids_s, 10)), 2),
                p25=round(float(np.percentile(mids_s, 25)), 2),
                p50=round(st.median(mids_s), 4),
                p75=round(float(np.percentile(mids_s, 75)), 2),
                p90=round(float(np.percentile(mids_s, 90)), 2),
            ),
            duration_weighted_mid_pct=dict(
                p10=round(wquant(0.10), 2),
                p25=round(wquant(0.25), 2),
                p50=round(wquant(0.50), 2),
                p75=round(wquant(0.75), 2),
                p90=round(wquant(0.90), 2),
            ),
            per_sample_pos_pct=dict(
                p10=round(float(np.percentile(sp, 10)), 2),
                p25=round(float(np.percentile(sp, 25)), 2),
                p50=round(float(np.percentile(sp, 50)), 2),
                p75=round(float(np.percentile(sp, 75)), 2),
                p90=round(float(np.percentile(sp, 90)), 2),
                mean=round(float(sp.mean()), 2),
            ),
            slice_count_by_mid=dict(lt10=cnt_mid_lt10, lt25=cnt_mid_lt25, lt50=cnt_mid_lt50, ge50=len(mids) - cnt_mid_lt50),
            dur_pct_by_mid=dict(lt10=round(dur_mid_lt10, 2), lt25=round(dur_mid_lt25, 2), lt50=round(dur_mid_lt50, 2), ge50=round(100 - dur_mid_lt50, 2)),
            exact_quartile_dur_pct=[round(x / tot_d * 100, 2) for x in q_dur],
            top8_longest_slices=top8,
        )

    res["phase_audit"] = dict(
        town_sf_single=phase_audit("7.37", "9.6", "Survey and flight", "single"),
        town_sf_opposite=phase_audit("7.37", "9.6", "Survey and flight", "opposite"),
        east_sf_single=phase_audit("16.3", "17.3", "Survey and flight", "single"),
        east_sf_opposite=phase_audit("16.3", "17.3", "Survey and flight", "opposite"),
    )

    # 6. Verify concurrency.csv numbers & subwindow recount
    conc_map = {r["window"]: r for r in s4_conc}
    recount = int(conc_map["sub0"]["union_ns"]) + int(conc_map["dome"]["union_ns"]) - int(conc_map["town"]["union_ns"])
    assert recount == 27940585 == s4_audit["subwindow_recount_ns"]
    res["subwindow_recount_ns"] = recount

    return res


def verify_b1_trace2():
    res = {}
    B2 = D / "jobs/B1/trace2"

    # Independent replay from 7 source files (not importing recheck.py)
    flights = list(csv.DictReader((D / "runs/10-trace/data/flight.csv").open()))
    runs = list(csv.DictReader((D / "runs/10-trace/data/nora.csv").open()))
    routes = list(csv.DictReader((D / "runs/10-trace/data/route218.csv").open()))
    parts = list(csv.DictReader((D / "analysis/metal/join2/parts.csv").open()))
    shader_list = list(csv.DictReader((D / "jobs/B1/trace/rows/shader-list.csv").open()))
    intervals = list(csv.DictReader((D / "jobs/B1/trace/rows/intervals.csv").open()))
    old_samples = list(csv.DictReader((D / "jobs/B1/trace/results/samples.csv").open()))

    b2_main = list(csv.DictReader((B2 / "main.csv").open()))
    b2_details = list(csv.DictReader((B2 / "details.csv").open()))
    b2_groups = list(csv.DictReader((B2 / "groups.csv").open()))
    b2_cov = list(csv.DictReader((B2 / "coverage.csv").open()))
    b2_scope = json.loads((B2 / "scope.json").read_text())

    # Independently bind all 21,480 intervals to parts by brute-force / binary search
    parts_by_ch = defaultdict(list)
    for r in parts:
        parts_by_ch[r["channel"]].append((int(r["lo"]), int(r["hi"]), int(r["serial"]), r["stage"], r["eligible"]))
    for ch in parts_by_ch:
        parts_by_ch[ch].sort()

    # Check exact containment and denominator
    bound = {}
    per_part_labels = set()
    main_by_serial = defaultdict(dict)
    part_len_by_serial = {}
    flight_t = {i: flights[i - 1]["t"] for i in range(1, len(flights) + 1)}

    import bisect
    starts_by_ch = {ch: [p[0] for p in lst] for ch, lst in parts_by_ch.items()}
    for line_no, r in enumerate(intervals, 2):
        ch = r["channel-name"]
        assert ch == r["shader-type"]
        a = int(r["start"])
        d = int(r["duration"])
        b = a + d
        pct = Decimal(r["percent-of-kick"])
        lst = parts_by_ch[ch]
        hi_idx = bisect.bisect_right(starts_by_ch[ch], a)
        hits = []
        # Scan backwards up to 100 entries (max overlap is tiny)
        for p in lst[max(0, hi_idx - 200):hi_idx]:
            if p[0] <= a and b <= p[1]:
                hits.append(p)
        assert len(hits) == 1, f"line {line_no} hits={len(hits)}"
        pa, pb, ser, stage, elig = hits[0]
        assert (d * 10**11) // (pb - pa) == pct * 10**9
        key = (ch, pa, pb, r["name"])
        assert key not in per_part_labels
        per_part_labels.add(key)
        bound[line_no] = (ser, stage, ch, r["name"], pa, pb, a, b)
        if ch == "Fragment" and stage == "Survey and flight":
            t_d = Decimal(flight_t[ser])
            w = "old" if Decimal("7.37") <= t_d < Decimal("9.60") else ("east" if Decimal("16.30") <= t_d < Decimal("17.30") else None)
            if w:
                assert elig == "True"
                main_by_serial[ser][r["name"]] = (a - pa, b - pa)
                part_len_by_serial[ser] = (w, pb - pa)

    assert len(bound) == 21480 == b2_scope["bound_rows"]
    # Compare with old samples
    old_disagree = 0
    for r in old_samples:
        got = bound[int(r["csv_line"])]
        exp = (int(r["serial"]), r["stage"], r["channel"], r["shader"], int(r["part_lo_ns"]), int(r["part_hi_ns"]), int(r["start_ns"]), int(r["end_ns"]))
        if got != exp:
            old_disagree += 1
    assert old_disagree == 0

    # Compare our main_by_serial against b2_main
    b2_main_check = defaultdict(dict)
    for r in b2_main:
        b2_main_check[int(r["serial"])][r["label"]] = (int(r["start_in_part_ns"]), int(r["end_in_part_ns"]))
    assert b2_main_check == main_by_serial

    # Deep check nesting & exceptions (especially serial 713, 714, 379, 393, 399, 401, and east land_fs < 1ms)
    def inspect_b1_frame(ser, focus_label):
        w, plen = part_len_by_serial[ser]
        spans = main_by_serial[ser]
        fa, fb = spans[focus_label]
        contained = []
        partial = []
        disjoint = []
        for nm, (la, lb) in sorted(spans.items()):
            if nm == focus_label:
                continue
            item = dict(
                label=nm,
                start_ns=la,
                end_ns=lb,
                dur_us=round((lb - la) / 1e3, 3),
                start_pct=round(100 * la / plen, 3),
                end_pct=round(100 * lb / plen, 3),
            )
            if fa <= la and lb <= fb:
                contained.append(item)
            elif max(fa, la) < min(fb, lb):
                item["overlap_ns"] = min(fb, lb) - max(fa, la)
                item["protrudes_left_ns"] = max(0, fa - la)
                item["protrudes_right_ns"] = max(0, lb - fb)
                partial.append(item)
            else:
                disjoint.append(item)
        return dict(
            window=w,
            serial=ser,
            focus=focus_label,
            part_ms=round(plen / 1e6, 3),
            focus_start_ns=fa,
            focus_end_ns=fb,
            focus_dur_us=round((fb - fa) / 1e3, 3),
            focus_start_pct=round(100 * fa / plen, 3),
            focus_end_pct=round(100 * fb / plen, 3),
            contained_count=len(contained),
            partial_count=len(partial),
            contained=contained,
            partial=partial,
        )

    # Independently recompute groups & coverage
    recomp_cov = {}
    for w in ("old", "east"):
        sers = sorted(s for s, (ww, _) in part_len_by_serial.items() if ww == w)
        tot_part = sum(part_len_by_serial[s][1] for s in sers)
        tot_union = sum(union_len(list(main_by_serial[s].values())) for s in sers)
        early_hit = 0
        early_union_10 = 0
        for s in sers:
            d = part_len_by_serial[s][1]
            clipped = [(10 * a, min(10 * b, 7 * d)) for a, b in main_by_serial[s].values() if 10 * a < 7 * d]
            if clipped:
                early_hit += 1
                early_union_10 += union_len(clipped)
        recomp_cov[w] = dict(
            serials=len(sers),
            part_ns=tot_part,
            union_ns=tot_union,
            cov_pct=f"{Decimal(100 * tot_union) / Decimal(tot_part):.5f}",
            early_hit=early_hit,
            early_cov_pct=f"{Decimal(100 * early_union_10) / Decimal(7 * tot_part):.5f}",
        )
    for r in b2_cov:
        w = r["window"]
        assert recomp_cov[w]["serials"] == int(r["serials"])
        assert recomp_cov[w]["part_ns"] == int(r["fragment_part_ns"])
        assert recomp_cov[w]["union_ns"] == int(r["labelled_union_ns"])
        assert recomp_cov[w]["cov_pct"] == r["labelled_span_coverage_pct"]
        assert recomp_cov[w]["early_hit"] == int(r["first_70pct_frames_with_label"])
        assert recomp_cov[w]["early_cov_pct"] == r["first_70pct_span_coverage_pct"]

    # Check if there are ANY OTHER >=1ms labels in old/east besides facade_fs & land_fs!
    other_ge1ms = []
    for ser, spans in sorted(main_by_serial.items()):
        w, plen = part_len_by_serial[ser]
        for nm, (a, b) in spans.items():
            if b - a >= 1_000_000 and nm not in ("facade_fs (1)", "land_fs (38)"):
                other_ge1ms.append(dict(window=w, serial=ser, label=nm, span_us=round((b - a) / 1e3, 3)))

    # Check boundary sensitivity around 1 ms (e.g. 500 us..1000 us)
    near_1ms = []
    for ser, spans in sorted(main_by_serial.items()):
        w, plen = part_len_by_serial[ser]
        for nm in ("facade_fs (1)", "land_fs (38)"):
            a, b = spans[nm]
            if 500_000 <= b - a < 1_000_000:
                near_1ms.append(dict(window=w, serial=ser, label=nm, span_us=round((b - a) / 1e3, 3)))

    res["b1_replay"] = dict(
        bound_rows=len(bound),
        old_disagreements=old_disagree,
        coverage_verified=recomp_cov,
        other_ge1ms_labels=other_ge1ms,
        near_1ms_500_to_1000us=near_1ms,
        exceptions_and_examples=dict(
            east_713_facade=inspect_b1_frame(713, "facade_fs (1)"),
            east_714_facade=inspect_b1_frame(714, "facade_fs (1)"),
            old_379_facade=inspect_b1_frame(379, "facade_fs (1)"),
            old_393_facade=inspect_b1_frame(393, "facade_fs (1)"),
            old_399_facade=inspect_b1_frame(399, "facade_fs (1)"),
            old_401_facade=inspect_b1_frame(401, "facade_fs (1)"),
        ),
    )
    return res


def run_adversarial_unit_tests():
    tests = {}
    env = dict(os.environ, TMPDIR=str(TMP), PYTHONDONTWRITEBYTECODE="1")

    # T1: trace4/reader.py -O / -OO rejection
    for flag in ("-O", "-OO"):
        p = subprocess.run([sys.executable, flag, "-B", "-c", "import reader"], cwd=D / "tools/trace4", env=env, capture_output=True, text=True)
        tests[f"trace4_reader_{flag}"] = dict(rc=p.returncode, blocked=(p.returncode != 0), stderr_tail=p.stderr.strip().splitlines()[-1] if p.stderr.strip() else "")

    # T2: trace4/overlap.py & counter.py -O / -OO rejection
    for mod in ("counter", "overlap", "tests"):
        p = subprocess.run([sys.executable, "-O", "-B", "-c", f"import {mod}"], cwd=D / "tools/trace4", env=env, capture_output=True, text=True)
        tests[f"trace4_{mod}_-O"] = dict(rc=p.returncode, blocked=(p.returncode != 0))

    # T3: B1/trace2/recheck.py normal, --source, -O, -OO
    for label, args in [
        ("b1_recheck_pkg", [sys.executable, "-B", str(D / "jobs/B1/trace2/recheck.py")]),
        ("b1_recheck_source", [sys.executable, "-B", str(D / "jobs/B1/trace2/recheck.py"), "--source"]),
        ("b1_recheck_-O", [sys.executable, "-O", "-B", str(D / "jobs/B1/trace2/recheck.py")]),
        ("b1_recheck_-OO_source", [sys.executable, "-OO", "-B", str(D / "jobs/B1/trace2/recheck.py"), "--source"]),
    ]:
        p = subprocess.run(args, cwd=D, env=env, capture_output=True, text=True)
        tests[label] = dict(rc=p.returncode, stdout=p.stdout.strip(), stderr=p.stderr.strip())

    # T4: Import trace4/reader.py, counter.py, overlap.py in-process for synthetic edge-case tests
    sys.path.insert(0, str(D / "tools/trace4"))
    import reader as t4_reader
    import counter as t4_counter
    import overlap as t4_overlap

    # T4a: whitespace-only text + fmt + node id reset + >2^53 int
    with tempfile.TemporaryDirectory(dir=TMP) as td:
        p = Path(td) / "x.xml"
        p.write_text(
            '<trace>'
            '<node><schema name="s"><col><mnemonic>v</mnemonic></col></schema>'
            '<row><n id="1" fmt="ok"> \t\n </n></row><row><n ref="1"/></row></node>'
            '<node><schema name="s"><col><mnemonic>v</mnemonic></col></schema>'
            '<row><n id="1" fmt="bad">9007199254740993</n></row></node>'
            '</trace>'
        )
        got = [r["v"] for r in t4_reader.collection(p, "s")]
        tests["reader_whitespace_and_node_reset"] = dict(passed=(got == ["ok", "ok", "9007199254740993"]), got=got)

    # T4b: counter.py >2^53 timestamp precision & uint64 >= 2^63 accelerator-id behavior
    with tempfile.TemporaryDirectory(dir=TMP) as td:
        p = Path(td) / "c.xml"
        big_t1 = (1 << 53) + 1
        big_t2 = (1 << 53) + 2751
        hdr = (
            '<?xml version="1.0"?><trace-query-result><node><schema name="gpu-counter-value">'
            + "".join(
                f'<col><mnemonic>{m}</mnemonic><engineering-type>{et}</engineering-type></col>'
                for m, et in zip(t4_counter.fields, t4_counter.types)
            )
            + "</schema>"
        )
        r1 = f'<row><event-time id="1">{big_t1}</event-time><uint32 id="2">0</uint32><fixed-decimal id="3">12.5</fixed-decimal><uint64 id="4">99</uint64><uint32 ref="2"/><uint32 ref="2"/></row>\n'
        r2 = f'<row><event-time id="5">{big_t2}</event-time><uint32 ref="2"/><fixed-decimal ref="3"/><uint64 ref="4"/><uint32 id="6">1</uint32><uint32 ref="2"/></row>\n'
        p.write_text(hdr + r1 + r2 + "</node></trace-query-result>")
        tt, pp_arr, _ = t4_counter.stream(p, 99)
        tests["counter_gt_2p53_int64"] = dict(passed=(int(tt[0]) == big_t1 and int(tt[1]) == big_t2), t0=int(tt[0]), t1=int(tt[1]))

        # uint64 >= 2^63 test (signed array('q') fail-closed OverflowError)
        p2 = Path(td) / "c_u64.xml"
        big_u64 = (1 << 63) + 7
        r1u = f'<row><event-time id="1">1000</event-time><uint32 id="2">0</uint32><fixed-decimal id="3">12.5</fixed-decimal><uint64 id="4">{big_u64}</uint64><uint32 ref="2"/><uint32 ref="2"/></row>\n'
        r2u = f'<row><event-time id="5">3750</event-time><uint32 ref="2"/><fixed-decimal ref="3"/><uint64 ref="4"/><uint32 id="6">1</uint32><uint32 ref="2"/></row>\n'
        p2.write_text(hdr + r1u + r2u + "</node></trace-query-result>")
        try:
            t4_counter.stream(p2, big_u64)
            u64_res = "accepted"
        except OverflowError as e:
            u64_res = f"OverflowError (fail-closed): {e}"
        tests["counter_uint64_highbit"] = dict(result=u64_res)

    # T4c: overlap.py CounterRead edge test: slice extending into (last_tick, last_tick + d]
    # Under forward convention [T, T+d), [100, 1000+10) is 100% covered;
    # Under backward convention [T-d, T), last_tick=1000 only covers up to 1000, so [1000, 1010) is uncovered (gap=10)!
    ct = t4_overlap.CounterRead(np.arange(0, 1001, 10, dtype=np.int64), np.full(101, 50.0), 10)
    a, b = 0, 1010  # b == last_tick + d; length 1010, gap on backward is 10 (0.9901% -> 99.01% >= 99%!)
    st_edge = ct.stats(a, b)
    outside_flag = (a < int(ct.t[0]) or b > int(ct.t[-1]) + ct.d)
    tests["overlap_backward_tail_edge"] = dict(
        a=a, b=b, last_tick=int(ct.t[-1]), forward_end=int(ct.t[-1]) + ct.d,
        density_ok=st_edge["density_ok"], largest_gap_ns=st_edge["largest_gap_ns"],
        outside_counter_flagged=outside_flag,
        continuous=(st_edge["density_ok"] and not outside_flag and st_edge["largest_gap_ns"] == 0),
        note="If a long slice ends in (last_tick, last_tick+d], outside_counter is False and >=99% can still retain it with largest_gap_ns>0 (continuous=False); does not occur in 10-trace."
    )

    # T4d: B1 recheck.py synthetic adversarial tests (duplicate, missing frame, outside part, changed window)
    spec = importlib.util.spec_from_file_location("b1_recheck", D / "jobs/B1/trace2/recheck.py")
    b1_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b1_mod)
    orig_main_bytes = (D / "jobs/B1/trace2/main.csv").read_bytes()
    orig_lines = orig_main_bytes.decode().splitlines()

    def expect_reject(mutated_text):
        try:
            b1_mod.analyze(mutated_text.encode())
            return False, "UNEXPECTEDLY_ACCEPTED"
        except b1_mod.Rejected as e:
            return True, str(e)

    # duplicate row
    ok1, m1 = expect_reject("\n".join([orig_lines[0], orig_lines[1], orig_lines[1]] + orig_lines[2:]) + "\n")
    # missing frame (drop serial 350)
    ok2, m2 = expect_reject("\n".join(l for l in orig_lines if not l.startswith("old,350,")) + "\n")
    # end > part_ns
    cols = orig_lines[1].split(",")
    cols[-1] = str(int(cols[6]) + 1)
    ok3, m3 = expect_reject("\n".join([orig_lines[0], ",".join(cols)] + orig_lines[2:]) + "\n")
    # changed window label
    bad_w = orig_lines[1].replace("old,", "east,", 1)
    ok4, m4 = expect_reject("\n".join([orig_lines[0], bad_w] + orig_lines[2:]) + "\n")
    tests["b1_recheck_adversarial"] = dict(
        duplicate=dict(rejected=ok1, msg=m1),
        missing_frame=dict(rejected=ok2, msg=m2),
        outside_part=dict(rejected=ok3, msg=m3),
        changed_window=dict(rejected=ok4, msg=m4),
    )

    # T4e: verify repair.py produces byte-identical trace4/reader.py and trace4/overlap.py from trace3
    def check_repair_repro():
        t3 = D / "tools/trace3"
        t4 = D / "tools/trace4"
        # Run repair logic in memory without touching disk
        rep_src = (t4 / "repair.py").read_text()
        # Execute against temp copies inside TMP
        with tempfile.TemporaryDirectory(dir=TMP) as td:
            td = Path(td)
            (td / "trace3").mkdir()
            (td / "trace4").mkdir()
            for fn in ("reader.py", "overlap.py"):
                (td / "trace3" / fn).write_bytes((t3 / fn).read_bytes())
            (td / "trace4/repair.py").write_bytes((t4 / "repair.py").read_bytes())
            p = subprocess.run([sys.executable, "-B", str(td / "trace4/repair.py")], env=env, capture_output=True, text=True)
            assert p.returncode == 0, p.stderr
            same_r = (td / "trace4/reader.py").read_bytes() == (t4 / "reader.py").read_bytes()
            same_o = (td / "trace4/overlap.py").read_bytes() == (t4 / "overlap.py").read_bytes()
            return dict(reader_identical=same_r, overlap_identical=same_o)
    tests["trace4_repair_repro"] = check_repair_repro()

    return tests


def scan_pii_and_identifiers():
    """Scan all delivered files in tools/trace4, analysis/metal/swept4, logs/sweep4-testb.log, and jobs/B1/trace2
    for device model IDs, OS versions, GPU marketing names, usernames/personal paths, or foreign process names.
    """
    patterns = {
        "iphone_model_id": re.compile(r"\biPhone\d+,\d+\b", re.I),
        "ios_version": re.compile(r"\biOS\s*\d+(?:\.\d+)*\b", re.I),
        "gpu_marketing_name": re.compile(r"\b(?:Apple\s+)?A\d{2}\s*(?:Pro|Max|Bionic)?\b|\bM[1-9]\s*(?:Pro|Max|Ultra)\b"),
        "user_home_path": re.compile(r"/Users/[A-Za-z0-9_.-]+"),
        "bundle_or_app_name": re.compile(r"\b(?:SkyArcApple|org\.skyarc\.flightlab|SpringBoard|backboardd|WindowServer|MTLCompilerService)\b"),
        "pid_47470": re.compile(r"\b47470\b"),
        "vol_abs_path": re.compile(r"/Volumes/"),
    }

    def scan_dir(paths):
        hits = defaultdict(list)
        for p in paths:
            if p.suffix in (".npy",):
                continue
            text = p.read_text(errors="ignore")
            for pname, rx in patterns.items():
                ms = sorted(set(rx.findall(text)))
                if ms:
                    hits[str(p.relative_to(D))].append(dict(pattern=pname, matches=ms[:10]))
        return dict(hits)

    b1_files = [p for p in sorted((D / "jobs/B1/trace2").iterdir()) if p.is_file()]
    t4_files = [p for p in sorted((D / "tools/trace4").iterdir()) if p.is_file()]
    s4_files = [p for p in sorted((D / "analysis/metal/swept4").iterdir()) if p.is_file()]
    log_files = [D / "logs/sweep4-testb.log"]
    return dict(
        b1_trace2=scan_dir(b1_files),
        tools_trace4=scan_dir(t4_files),
        swept4=scan_dir(s4_files),
        logs=scan_dir(log_files),
    )


def main():
    report = {
        "manifests": verify_manifests(),
        "trace4_swept4": verify_trace4_and_swept4(),
        "b1_trace2": verify_b1_trace2(),
        "unit_tests": run_adversarial_unit_tests(),
        "identifier_scan": scan_pii_and_identifiers(),
    }
    out_json = OUT / "audit_evidence.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print("VERIFICATION COMPLETE ->", out_json)
    print(json.dumps({
        "manifests": report["manifests"],
        "same_channel_mismatches": report["trace4_swept4"]["same_channel_audit"]["mismatches"],
        "same_channel_diff_vs_s2": report["trace4_swept4"]["same_channel_audit"]["diff_vs_s2"],
        "serial_23_s2_vs_s4": (
            report["trace4_swept4"]["same_channel_audit"]["serial_23"]["swept2_sameF_ns"],
            report["trace4_swept4"]["same_channel_audit"]["serial_23"]["swept4_sameF_ns"],
        ),
        "perf_state_pairs": report["trace4_swept4"]["perf_state_audit"]["pair_breakdown"],
        "tail_denoms": {
            k: report["trace4_swept4"]["tail_and_denominator_audit"][k]
            for k in (
                "max_gpu_end_serial", "max_gpu_end_eligible", "max_gpu_end_vs_last_tick_ms",
                "max_elig_serial", "max_elig_vs_last_tick_ms",
                "flight_low_partial_count", "join2_low_partial_all",
                "join2_low_partial_eligible", "join2_low_partial_ineligible", "missing_from_trace_in_lp",
            )
        },
        "town_sf_single_phase": {
            "unweighted": report["trace4_swept4"]["phase_audit"]["town_sf_single"]["unweighted_mid_pct"],
            "dur_weighted_mid": report["trace4_swept4"]["phase_audit"]["town_sf_single"]["duration_weighted_mid_pct"],
            "per_sample": report["trace4_swept4"]["phase_audit"]["town_sf_single"]["per_sample_pos_pct"],
            "exact_quartile_dur_pct": report["trace4_swept4"]["phase_audit"]["town_sf_single"]["exact_quartile_dur_pct"],
        },
        "town_sf_opposite_phase": {
            "unweighted": report["trace4_swept4"]["phase_audit"]["town_sf_opposite"]["unweighted_mid_pct"],
            "dur_weighted_mid": report["trace4_swept4"]["phase_audit"]["town_sf_opposite"]["duration_weighted_mid_pct"],
            "per_sample": report["trace4_swept4"]["phase_audit"]["town_sf_opposite"]["per_sample_pos_pct"],
            "exact_quartile_dur_pct": report["trace4_swept4"]["phase_audit"]["town_sf_opposite"]["exact_quartile_dur_pct"],
        },
        "b1_other_ge1ms": report["b1_trace2"]["b1_replay"]["other_ge1ms_labels"],
        "unit_tests_summary": {k: v for k, v in report["unit_tests"].items()},
        "identifier_scan": report["identifier_scan"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
