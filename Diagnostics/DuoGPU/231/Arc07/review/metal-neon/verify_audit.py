#!/usr/bin/env python3
"""Independent offline pure-CPU audit of Arc07 trace scripts, join2, rt1, C2/r2, and E2/phone.
Strictly read-only on all inputs. Never loads large XMLs. Never outputs other process names or platform IDs."""
import csv
import hashlib
import json
import math
import statistics as st
import xml.etree.ElementTree as xt
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import numpy as np

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
M = D / 'analysis/metal'
S10 = D / 'runs/10-trace'
OUT = D / 'review/metal-neon'
OUT.mkdir(parents=True, exist_ok=True)

TARGET = json.loads((S10 / 'target.json').read_text())
PID = str(TARGET['pid'])
PROC = f'SkyArcApple ({PID})'

def ns(s):
    return int(Decimal(s) * 1000000000)

def read_csv(p):
    with p.open(newline='') as f:
        return list(csv.DictReader(f))

def stream_xml_schema_and_proc_stats(path, has_process=True):
    """Stream small/medium XMLs only; never output any other process names."""
    size = path.stat().st_size
    assert size < 25_000_000, f'Refusing to stream large XML {path.name} ({size} B)'
    with path.open('rb') as f:
        f.seek(-64, 2)
        tail_ok = b'</trace-query-result>' in f.read()
    ids = {}
    fields = []
    node_count = 0
    total_rows = 0
    proc_rows = []
    other_proc_rows = 0
    def resolve(el):
        if 'ref' in el.attrib:
            return ids[el.get('ref')]
        for ch in el:
            resolve(ch)
        v = el.text if el.text else el.get('fmt', '')
        if el.get('id'):
            ids[el.get('id')] = v
        return v
    for ev, el in xt.iterparse(path, events=('start', 'end')):
        if ev == 'start' and el.tag == 'node':
            node_count += 1
        elif ev == 'end' and el.tag == 'schema':
            fields = [v.text for v in el.findall('.//mnemonic')]
        elif ev == 'end' and el.tag == 'row':
            total_rows += 1
            row = dict(zip(fields, map(resolve, el)))
            if has_process:
                if row.get('process') == PROC:
                    proc_rows.append(row)
                else:
                    other_proc_rows += 1
            else:
                proc_rows.append(row)
            el.clear()
    return dict(
        file=path.name, bytes=size, tail_ok=tail_ok, nodes=node_count,
        fields=fields, total_rows=total_rows, proc_rows=len(proc_rows),
        other_rows=other_proc_rows, rows=proc_rows,
    )

def peek_xml_schema_only(path):
    """Read only the first 8192 bytes of a large XML to inspect schema without loading the file."""
    with path.open('rb') as f:
        head = f.read(8192).decode('utf-8', errors='replace')
        f.seek(-64, 2)
        tail_ok = b'</trace-query-result>' in f.read()
    mnemonics = []
    idx = 0
    while True:
        a = head.find('<mnemonic>', idx)
        if a == -1:
            break
        b = head.find('</mnemonic>', a)
        if b == -1:
            break
        mnemonics.append(head[a + 10:b])
        idx = b + 11
    return dict(file=path.name, bytes=path.stat().st_size, tail_ok=tail_ok, mnemonics=mnemonics)

def union_intervals(iv):
    if not iv:
        return 0
    s = sorted(iv)
    tot = 0
    cur_lo, cur_hi = s[0]
    for lo, hi in s[1:]:
        if lo > cur_hi:
            tot += cur_hi - cur_lo
            cur_lo, cur_hi = lo, hi
        elif hi > cur_hi:
            cur_hi = hi
    return tot + (cur_hi - cur_lo)

def intersect_len(lo, hi, merged):
    """Overlap length between [lo, hi) and sorted disjoint intervals merged."""
    # binary search
    import bisect
    starts = [x[0] for x in merged]
    i = max(0, bisect.bisect_left(starts, lo) - 1)
    tot = 0
    while i < len(merged) and merged[i][0] < hi:
        a = max(lo, merged[i][0])
        b = min(hi, merged[i][1])
        if b > a:
            tot += b - a
        i += 1
    return tot

def merge_intervals(iv):
    if not iv:
        return []
    s = sorted(iv)
    out = [list(s[0])]
    for lo, hi in s[1:]:
        if lo <= out[-1][1]:
            if hi > out[-1][1]:
                out[-1][1] = hi
        else:
            out.append([lo, hi])
    return [tuple(x) for x in out]

report = {}

# 0. Verify SHA256SUMS of C2/r2 and E2/phone
def verify_sha_file(base, fname):
    res = {}
    for line in (base / fname).read_text().splitlines():
        if not line.strip():
            continue
        h, name = line.split()
        actual = hashlib.sha256((base / name).read_bytes()).hexdigest()
        res[name] = (actual == h)
    return res

report['sha_verify'] = {
    'C2_r2': verify_sha_file(D / 'jobs/C2/r2', 'SHA256SUMS'),
    'E2_phone': verify_sha_file(D / 'jobs/E2/phone', 'handoff.sha256'),
}

# 1. Peek schemas of large XMLs (without loading!)
report['large_xml_schemas'] = {
    name: peek_xml_schema_only(M / name)
    for name in [
        'gpu-counter-value.xml',
        'gpu-shader-profiler-interval.xml',
        'metal-shader-profiler-intervals.xml',
        'metal-shader-profiler-shader-list.xml',
    ]
}

# 2. Audit medium/small Metal XMLs (PROC-only, no other process disclosure)
subs_info = stream_xml_schema_and_proc_stats(M / 'metal-application-command-buffer-submissions.xml', True)
enc_info = stream_xml_schema_and_proc_stats(M / 'metal-application-encoders-list.xml', True)
gpu_info = stream_xml_schema_and_proc_stats(M / 'metal-gpu-intervals.xml', True)
comp_info = stream_xml_schema_and_proc_stats(M / 'metal-command-buffer-completed.xml', False)
pstate_info = stream_xml_schema_and_proc_stats(M / 'gpu-performance-state-intervals.xml', False)

subs = subs_info['rows']
encs = enc_info['rows']
grows = gpu_info['rows']
comps = comp_info['rows']

enc_by_id = {r['encoder-id']: r for r in encs}
sub_cbs = {r['cmdbuffer-id'] for r in subs}

dropped_gpu = [r for r in grows if r['encoder-id'] not in enc_by_id]
matched_gpu = [r for r in grows if r['encoder-id'] in enc_by_id]
matched_non_vf = [r for r in matched_gpu if r['channel-name'] not in ('Vertex', 'Fragment')]

comp_cb_counts = Counter(r['cmdbuffer-id'] for r in comps)
comp_dups = sum(1 for v in comp_cb_counts.values() if v > 1)
sub_comp_matched = sum(1 for r in subs if r['cmdbuffer-id'] in comp_cb_counts)

# Check gpu-performance-state-intervals summary (no platform IDs)
pstate_states = Counter(r.get('state', r.get('performance-state', '')) for r in pstate_info['rows'])

report['xml_audit'] = {
    'submissions': {k: subs_info[k] for k in ('bytes', 'tail_ok', 'total_rows', 'proc_rows', 'other_rows', 'fields')},
    'encoders': {k: enc_info[k] for k in ('bytes', 'tail_ok', 'total_rows', 'proc_rows', 'other_rows', 'fields')},
    'gpu_intervals': {k: gpu_info[k] for k in ('bytes', 'tail_ok', 'total_rows', 'proc_rows', 'other_rows', 'fields')},
    'completed': {k: comp_info[k] for k in ('bytes', 'tail_ok', 'total_rows', 'fields')},
    'completed_dup_cb_ids': comp_dups,
    'submissions_with_completed': sub_comp_matched,
    'gpu_channel_state_counts_proc': {f"{k[0]}|{k[1]}": v for k, v in Counter((r['channel-name'], r['state']) for r in grows).items()},
    'dropped_gpu_count': len(dropped_gpu),
    'dropped_gpu_details': [
        {
            'channel': r['channel-name'],
            'state': r['state'],
            'frame': r['frame-number'],
            'in_subs': r['cmdbuffer-id'] in sub_cbs,
            'start_ns': int(r['start']),
            'dur_ns': int(r['duration']),
        }
        for r in dropped_gpu
    ],
    'matched_non_vf_count': len(matched_non_vf),
    'encoder_label_counts': dict(Counter(r['encoder-label'] for r in encs)),
    'perf_state_fields': pstate_info['fields'],
    'perf_state_rows': pstate_info['total_rows'],
    'perf_state_sample_vals': {'|'.join(k): v for k, v in Counter(tuple(r.get(k, '') for k in pstate_info['fields'] if k not in ('start', 'duration', 'timestamp', 'accelerator-id')) for r in pstate_info['rows']).most_common(10)},
}

# 3. Audit join2 against 10-trace flight/nora/route218
f10 = read_csv(S10 / 'data/flight.csv')
n10 = read_csv(S10 / 'data/nora.csv')
cmds = read_csv(M / 'join2/commands.csv')
jencs = read_csv(M / 'join2/encoders.csv')
jparts = read_csv(M / 'join2/parts.csv')
jconc = read_csv(M / 'join2/concurrency.csv')
jsum = read_csv(M / 'join2/summary.csv')

excl_counts = Counter(r['excluded'] for r in cmds)
excl_rows = [r for r in cmds if r['eligible'] != 'True']
sdiffs = [abs(int(r['start_diff_ns'])) for r in cmds]
ediffs = [abs(int(r['end_diff_ns'])) for r in cmds]

# Check 10-trace flight coverage vs join2
f10_t = [Decimal(r['t']) for r in f10]
j_serials = [int(r['serial']) for r in cmds]
j_elig_serials = [int(r['serial']) for r in cmds if r['eligible'] == 'True']

# Check uploads, thermal, skips in 10-trace
win_defs = [
    ('town', Decimal('7.37'), Decimal('9.60')),
    ('dome', Decimal('8.60'), Decimal('9.60')),
    ('zero', Decimal('7.37'), Decimal('8.60')),
    ('east', Decimal('16.30'), Decimal('17.30')),
    ('port', Decimal('6.18'), Decimal('7.18')),
    ('lake', Decimal('14.30'), Decimal('15.30')),
    ('roof', Decimal('17.80'), Decimal('18.80')),
    ('low_partial', Decimal('18.50'), Decimal('19.50')),
]

f10_windows = {}
for name, lo, hi in win_defs:
    rows_w = [(i + 1, f10[i], n10[i]) for i in range(len(f10)) if lo <= Decimal(f10[i]['t']) < hi]
    spans = [(ns(a['gpu_start_s']), ns(a['gpu_end_s'])) for _, a, _ in rows_w]
    durs = [(b - a) / 1e6 for a, b in spans]
    pres = [ns(a['present_s']) for _, a, _ in rows_w if ns(a['present_s']) > 0]
    fps = (len(pres) - 1) * 1e9 / (pres[-1] - pres[0]) if len(pres) >= 2 else None
    ups = sum(int(b['uploads']) for _, _, b in rows_w)
    upb = sum(int(b['charged_bytes']) for _, _, b in rows_w)
    skips = sum(int(a['skips']) for _, a, _ in rows_w)
    # Also check join2 eligible frames in same window
    jrows = [r for r in cmds if r['eligible'] == 'True' and float(lo) <= float(r['t']) < float(hi)]
    # Check float vs Decimal discrepancy
    jrows_dec = [r for r in cmds if r['eligible'] == 'True' and lo <= Decimal(r['t']) < hi]
    # True frame-to-frame GPU busy time for jrows (union of all GPU intervals of jrows / len(jrows))
    j_cbs = {r['cmd'] for r in jrows}
    j_iv = [(int(p['lo']), int(p['hi'])) for p in jparts if p['cmd'] in j_cbs]
    v_iv = [(int(p['lo']), int(p['hi'])) for p in jparts if p['cmd'] in j_cbs and p['channel'] == 'Vertex']
    f_iv = [(int(p['lo']), int(p['hi'])) for p in jparts if p['cmd'] in j_cbs and p['channel'] == 'Fragment']
    # Sum of encoder stage medians from summary.csv
    sum_stage_union = sum(float(s['union_ms']) for s in jsum if s['window'] == name)
    sum_stage_vf = sum(float(s['vertex_ms']) + float(s['fragment_ms']) for s in jsum if s['window'] == name)
    # Per-frame sum of vertex_ms + fragment_ms vs union_ms vs gpu_ms
    enc_by_cb = defaultdict(list)
    for e in jencs:
        if e['cmd'] in j_cbs:
            enc_by_cb[e['cmd']].append(e)
    per_cb_sum_vf = [sum(float(e['vertex_ms']) + float(e['fragment_ms']) for e in enc_by_cb[cb]) for cb in j_cbs]
    per_cb_sum_u = [sum(float(e['union_ms']) for e in enc_by_cb[cb]) for cb in j_cbs]
    # Compute wall span from first to last frame
    wall_ms = (max(hi for _, hi in j_iv) - min(lo for lo, _ in j_iv)) / 1e6 if j_iv else 0
    f10_windows[name] = dict(
        f10_frames=len(rows_w),
        join2_elig_frames=len(jrows),
        float_vs_dec_diff=len(jrows) - len(jrows_dec),
        f10_gpu_median_ms=round(st.median(durs), 3) if durs else None,
        join2_cb_gpu_median_ms=round(st.median(float(r['gpu_ms']) for r in jrows), 3) if jrows else None,
        join2_cb_union_median_ms=round(st.median(float(r['union_ms']) for r in jrows), 3) if jrows else None,
        per_cb_sum_stage_union_median_ms=round(st.median(per_cb_sum_u), 3) if per_cb_sum_u else None,
        per_cb_sum_vf_median_ms=round(st.median(per_cb_sum_vf), 3) if per_cb_sum_vf else None,
        sum_summary_stage_unions_ms=round(sum_stage_union, 3),
        sum_summary_vf_ms=round(sum_stage_vf, 3),
        window_union_busy_per_frame_ms=round(union_intervals(j_iv) / 1e6 / len(jrows), 3) if jrows else None,
        window_vertex_busy_per_frame_ms=round(union_intervals(v_iv) / 1e6 / len(jrows), 3) if jrows else None,
        window_fragment_busy_per_frame_ms=round(union_intervals(f_iv) / 1e6 / len(jrows), 3) if jrows else None,
        window_wall_per_frame_ms=round(wall_ms / len(jrows), 3) if jrows else None,
        f10_display_fps=round(fps, 3) if fps else None,
        f10_display_period_ms=round(1000.0 / fps, 3) if fps else None,
        uploads=ups,
        charged_bytes=upb,
        skips=skips,
    )

# Check vertex_n > 1 or fragment_n > 1 in encoders.csv
multi_v = sum(1 for e in jencs if int(e['vertex_n']) != 1)
multi_f = sum(1 for e in jencs if int(e['fragment_n']) != 1)
v_n_dist = Counter(int(e['vertex_n']) for e in jencs)
f_n_dist = Counter(int(e['fragment_n']) for e in jencs)

# Check idle gap inside single CB (gpu_ms - union_ms)
cb_gaps = [(int(r['frame']), int(r['serial']), float(r['t']), float(r['gpu_ms']), float(r['union_ms']), round(float(r['gpu_ms']) - float(r['union_ms']), 3)) for r in cmds if r['eligible'] == 'True']
cb_gaps_sorted = sorted(cb_gaps, key=lambda x: x[5], reverse=True)

report['join2_audit'] = dict(
    total_f10_rows=len(f10),
    f10_t_range=[f10[0]['t'], f10[-1]['t']],
    f10_thermal=sorted({int(r['thermal']) for r in f10}),
    f10_skips_lead=sum(int(r['skips']) for r in f10 if Decimal(r['t']) < 0),
    f10_skips_formal=sum(int(r['skips']) for r in f10 if Decimal(r['t']) >= 0),
    join2_cmds=len(cmds),
    join2_serial_range=[min(j_serials), max(j_serials)],
    join2_t_range=[cmds[0]['t'], cmds[-1]['t']],
    join2_elig_count=len(j_elig_serials),
    join2_elig_t_range=[cmds[0]['t'], [r['t'] for r in cmds if r['eligible'] == 'True'][-1]],
    excluded_counts=dict(excl_counts),
    excluded_rows=excl_rows,
    start_diff_ns_max=max(sdiffs),
    end_diff_ns_max=max(ediffs),
    end_diff_ns_p99=float(np.percentile(ediffs, 99)),
    vertex_n_dist=dict(v_n_dist),
    fragment_n_dist=dict(f_n_dist),
    top5_cb_internal_gaps=cb_gaps_sorted[:5],
    windows=f10_windows,
)

# 4. Audit rt_counter.py outputs (rt/time_ns.npy, rt/pct.npy) & rt1
T_rt = np.load(M / 'rt/time_ns.npy', mmap_mode='r')
P_rt = np.load(M / 'rt/pct.npy', mmap_mode='r')
dT = np.diff(T_rt)
gt2750 = int(np.sum(dT > 2750))
gt3000 = int(np.sum(dT > 3000))
lt2750 = int(np.sum(dT < 2750))
eq2750 = int(np.sum(dT == 2750))
dT_vals = Counter(int(x) for x in dT[:200000])  # sample first 200k for speed + check full percentiles
# Full exact min/max/percentiles
rt_summary_stats = dict(
    n=int(len(T_rt)),
    t_first_ns=int(T_rt[0]),
    t_last_ns=int(T_rt[-1]),
    span_s=round((int(T_rt[-1]) - int(T_rt[0])) / 1e9, 6),
    pct_min=float(P_rt.min()),
    pct_max=float(P_rt.max()),
    pct_mean=float(P_rt.mean()),
    pct_nonzero_frac=float(np.mean(P_rt > 0)),
    dt_min=int(dT.min()),
    dt_p50=float(np.percentile(dT, 50)),
    dt_p95=float(np.percentile(dT, 95)),
    dt_p999=float(np.percentile(dT, 99.9)),
    dt_max=int(dT.max()),
    dt_eq_2750=eq2750,
    dt_lt_2750=lt2750,
    dt_gt_2750=gt2750,
    dt_gt_3000=gt3000,
    dt_top_in_first_200k=dT_vals.most_common(10),
)

# Find largest gaps in T_rt
big_gap_idx = np.where(dT > 3000)[0]
big_gaps = [(int(T_rt[i]), int(T_rt[i+1]), int(dT[i])) for i in big_gap_idx[:20]]
rt_summary_stats['big_gaps_gt3000_count'] = int(len(big_gap_idx))
rt_summary_stats['big_gaps_sample'] = big_gaps[:10]

# Check overlap of ALL eligible parts in join2/parts.csv!
elig_parts = [p for p in jparts if p['eligible'] == 'True']
# Convert to int
ep = []
for p in elig_parts:
    ep.append(dict(
        frame=int(p['frame']), serial=int(p['serial']), t=float(p['t']),
        cmd=p['cmd'], enc=p['enc'], stage=p['stage'], channel=p['channel'],
        lo=int(p['lo']), hi=int(p['hi']),
    ))

# Same-channel overlap
def same_lane_overlap(items):
    s = sorted(items, key=lambda x: (x['lo'], x['hi']))
    prev_hi = -1
    prev_item = None
    n_ov = 0
    tot_ns = 0
    examples = []
    pair_counts = Counter()
    for it in s:
        if it['lo'] < prev_hi:
            ov = min(prev_hi, it['hi']) - it['lo']
            n_ov += 1
            tot_ns += ov
            pair_counts[(prev_item['stage'], it['stage'], prev_item['frame'] == it['frame'])] += 1
            if len(examples) < 8:
                examples.append(dict(
                    prev_frame=prev_item['frame'], prev_stage=prev_item['stage'],
                    prev_lo=prev_item['lo'], prev_hi=prev_item['hi'],
                    cur_frame=it['frame'], cur_stage=it['stage'],
                    cur_lo=it['lo'], cur_hi=it['hi'], overlap_us=round(ov / 1000, 3),
                ))
        if it['hi'] > prev_hi:
            prev_hi = it['hi']
            prev_item = it
    return dict(count=n_ov, total_ms=round(tot_ns / 1e6, 3), top_pairs={f"{a} -> {b} (same_frame={sf})": c for (a, b, sf), c in pair_counts.most_common(10)}, examples=examples)

same_ov = {
    ch: same_lane_overlap([x for x in ep if x['channel'] == ch])
    for ch in ('Vertex', 'Fragment')
}

# Build merged intervals for Survey and flight.Fragment (and all Fragment, all Vertex) across ALL frames
sf_frag_merged = merge_intervals([(x['lo'], x['hi']) for x in ep if x['stage'] == 'Survey and flight' and x['channel'] == 'Fragment'])
all_frag_merged = merge_intervals([(x['lo'], x['hi']) for x in ep if x['channel'] == 'Fragment'])
all_vert_merged = merge_intervals([(x['lo'], x['hi']) for x in ep if x['channel'] == 'Vertex'])

# For town window (7.37 <= t < 9.60) and east (16.30 <= t < 17.30):
# Measure for each (stage, channel):
#   1) total parts in join2 vs rtparts (n>=2) vs eligible (coverage>=0.99)
#   2) fraction of duration overlapping Survey and flight.Fragment!
#   3) RT Unit Active mean during sub-segments OVERLAPPING Survey and flight.Fragment vs NON-OVERLAPPING sub-segments!
rtparts = read_csv(M / 'rt1/rtparts.csv')
rtparts_by_key = {(int(r['frame']), r['enc'], r['channel']): r for r in rtparts}

def rt_mean_on_spans(spans):
    vals = []
    for u, v in spans:
        a, b = np.searchsorted(T_rt, [u, v])
        if b > a:
            vals.append(P_rt[a:b])
    if not vals:
        return None, 0
    arr = np.concatenate(vals)
    return float(arr.mean()), int(len(arr))

def subtract_merged(lo, hi, merged):
    """Return parts of [lo, hi) inside merged (ov) and outside merged (iso)."""
    import bisect
    starts = [x[0] for x in merged]
    i = max(0, bisect.bisect_left(starts, lo) - 1)
    ov = []
    iso = []
    cur = lo
    while i < len(merged) and merged[i][0] < hi:
        m_lo, m_hi = merged[i]
        a = max(cur, m_lo)
        b = min(hi, m_hi)
        if b > a:
            if a > cur:
                iso.append((cur, a))
            ov.append((a, b))
            cur = b
        i += 1
    if cur < hi:
        iso.append((cur, hi))
    return ov, iso

stage_contamination = {}
for wname, wlo, whi in [('town', 7.37, 9.60), ('east', 16.30, 17.30), ('lake', 14.30, 15.30), ('roof', 17.80, 18.80)]:
    stage_contamination[wname] = {}
    wparts = [x for x in ep if wlo <= x['t'] < whi]
    stages_chans = sorted({(x['stage'], x['channel']) for x in wparts})
    for stage, ch in stages_chans:
        items = [x for x in wparts if x['stage'] == stage and x['channel'] == ch]
        in_rt = [rtparts_by_key[(x['frame'], x['enc'], x['channel'])] for x in items if (x['frame'], x['enc'], x['channel']) in rtparts_by_key]
        elig_rt = [r for r in in_rt if float(r['coverage']) >= 0.99]
        # Overlap with Survey and flight.Fragment (for non-SF.Fragment stages)
        # For SF.Fragment itself, skip self-overlap; check overlap with Vertex
        ov_spans = []
        iso_spans = []
        ov_ns = 0
        tot_ns = 0
        for x in items:
            dur = x['hi'] - x['lo']
            tot_ns += dur
            if not (stage == 'Survey and flight' and ch == 'Fragment'):
                ov, iso = subtract_merged(x['lo'], x['hi'], sf_frag_merged)
                ov_spans.extend(ov)
                iso_spans.extend(iso)
                ov_ns += sum(b - a for a, b in ov)
        ov_mean, ov_n = rt_mean_on_spans(ov_spans) if ov_spans else (None, 0)
        iso_mean, iso_n = rt_mean_on_spans(iso_spans) if iso_spans else (None, 0)
        all_mean, all_n = rt_mean_on_spans([(x['lo'], x['hi']) for x in items])
        stage_contamination[wname][f"{stage}|{ch}"] = dict(
            join2_parts=len(items),
            rtparts_n_ge_2=len(in_rt),
            rt_cov_ge_99=len(elig_rt),
            median_dur_us=round(st.median((x['hi'] - x['lo']) / 1000 for x in items), 2),
            all_samples_mean_rt=round(all_mean, 4) if all_mean is not None else None,
            rt1_elig_median_rt=round(float(np.median([float(r['mean']) for r in elig_rt])), 4) if elig_rt else None,
            overlap_with_SF_Frag_pct=round(100.0 * ov_ns / tot_ns, 2) if tot_ns and not (stage == 'Survey and flight' and ch == 'Fragment') else None,
            rt_mean_when_overlapping_SF_Frag=round(ov_mean, 4) if ov_mean is not None else None,
            n_samples_ov=ov_n,
            rt_mean_when_NOT_overlapping_SF_Frag=round(iso_mean, 4) if iso_mean is not None else None,
            n_samples_iso=iso_n,
        )

# Pick concrete single-frame counterexamples in town!
# Example 1: A town frame where Planar reflection.Vertex overlaps prev frame's Survey and flight.Fragment
# Example 2: A town frame where Edge AA and grade.Fragment overlaps Survey and flight.Fragment (and isolated part has 0% RT!)
# Example 3: A town frame where MetalFX_Sharpen.Vertex has high RT ONLY because prev frame's Survey and flight.Fragment is active!
# Example 4: Articulated aircraft sunlight.Fragment in town / frame 1!
def inspect_frame_context(target_frame, target_stage, target_chan):
    it = next(x for x in ep if x['frame'] == target_frame and x['stage'] == target_stage and x['channel'] == target_chan)
    # Find all other parts overlapping [lo, hi)
    concurrent = []
    for o in ep:
        if o is it:
            continue
        a = max(it['lo'], o['lo'])
        b = min(it['hi'], o['hi'])
        if b > a:
            concurrent.append(dict(
                frame=o['frame'], stage=o['stage'], channel=o['channel'],
                overlap_us=round((b - a) / 1000, 3),
                overlap_frac=round((b - a) / (it['hi'] - it['lo']), 4),
            ))
    ov, iso = subtract_merged(it['lo'], it['hi'], sf_frag_merged)
    ov_m, ov_n = rt_mean_on_spans(ov)
    iso_m, iso_n = rt_mean_on_spans(iso)
    all_m, all_n = rt_mean_on_spans([(it['lo'], it['hi'])])
    rp = rtparts_by_key.get((it['frame'], it['enc'], it['channel']))
    return dict(
        target=it,
        dur_us=round((it['hi'] - it['lo']) / 1000, 3),
        rt1_row=dict(samples=int(rp['samples']), coverage=round(float(rp['coverage']), 5), mean=round(float(rp['mean']), 4), p95=round(float(rp['p95']), 4)) if rp else None,
        all_mean=round(all_m, 4) if all_m is not None else None,
        ov_SF_Frag_mean=round(ov_m, 4) if ov_m is not None else None,
        ov_SF_Frag_samples=ov_n,
        iso_no_SF_Frag_mean=round(iso_m, 4) if iso_m is not None else None,
        iso_no_SF_Frag_samples=iso_n,
        concurrent_parts=concurrent,
    )

# Find good town frame numbers
town_frames = sorted({x['frame'] for x in ep if 7.37 <= x['t'] < 9.60})
mid_town = town_frames[len(town_frames) // 2]
# Also find a town frame where MetalFX_Sharpen.Vertex passed coverage >= 0.99
mfx_town_elig = [int(r['frame']) for r in rtparts if r['stage'] == 'MetalFX_Sharpen' and r['channel'] == 'Vertex' and 7.37 <= float(r['t']) < 9.60 and float(r['coverage']) >= 0.99]
# Find a town frame where Edge AA and grade.Fragment has >0% RT
edge_town = [int(r['frame']) for r in rtparts if r['stage'] == 'Edge AA and grade' and r['channel'] == 'Fragment' and 7.37 <= float(r['t']) < 9.60 and float(r['mean']) > 1.5]
# Find a town frame where Articulated aircraft sunlight.Fragment has high RT
air_town = sorted([r for r in rtparts if r['stage'] == 'Articulated aircraft sunlight' and r['channel'] == 'Fragment' and 7.37 <= float(r['t']) < 9.60], key=lambda r: float(r['mean']), reverse=True)

counterexamples = {
    'town_Planar_Vertex': inspect_frame_context(mid_town, 'Planar reflection', 'Vertex'),
    'town_SF_Vertex': inspect_frame_context(mid_town, 'Survey and flight', 'Vertex'),
    'town_EdgeAA_Fragment': inspect_frame_context(edge_town[0], 'Edge AA and grade', 'Fragment') if edge_town else None,
    'town_MetalFX_Sharpen_Vertex': inspect_frame_context(mfx_town_elig[0], 'MetalFX_Sharpen', 'Vertex') if mfx_town_elig else None,
    'frame1_Aircraft_Fragment': inspect_frame_context(1, 'Articulated aircraft sunlight', 'Fragment'),
    'town_Aircraft_Fragment_top': inspect_frame_context(int(air_town[0]['frame']), 'Articulated aircraft sunlight', 'Fragment') if air_town else None,
}

# Check coverage bug on short intervals: left-edge phase vs true hole
short_rejected = []
for x in ep:
    if not (7.37 <= x['t'] < 9.60):
        continue
    if x['stage'] == 'MetalFX_Sharpen' and x['channel'] == 'Vertex':
        a, b = np.searchsorted(T_rt, [x['lo'], x['hi']])
        if b - a >= 2:
            times = T_rt[a:b]
            gaps = np.diff(times)
            left_gap = int(times[0]) - x['lo']
            prev_t = int(T_rt[a - 1]) if a > 0 else None
            true_left_step = int(times[0]) - prev_t if prev_t is not None else None
            cov = (np.minimum(2750, gaps).sum() + min(x['hi'] - int(times[-1]), 2750)) / (x['hi'] - x['lo'])
            short_rejected.append(dict(
                frame=x['frame'], dur_ns=x['hi'] - x['lo'], n=int(b - a),
                left_offset_ns=left_gap, true_step_before_ns=true_left_step,
                max_interior_gap_ns=int(gaps.max()), rt1_cov=round(float(cov), 5),
                passed=cov >= 0.99,
            ))

report['rt_audit'] = dict(
    counter_stats=rt_summary_stats,
    same_lane_overlap=same_ov,
    stage_contamination=stage_contamination,
    counterexamples=counterexamples,
    short_interval_cov_bias_sample=short_rejected[:10],
    short_interval_passed_vs_total=[sum(x['passed'] for x in short_rejected), len(short_rejected)],
    short_interval_true_holes=sum(1 for x in short_rejected if (x['true_step_before_ns'] or 0) > 2750 or x['max_interior_gap_ns'] > 2750),
)

# 5. Cross-check 10-trace vs 02-f and 09-f (profiling overhead!)
def run_town_stats(run_dir):
    f = read_csv(run_dir / 'data/flight.csv')
    n = read_csv(run_dir / 'data/nora.csv')
    out = {}
    for wname, lo, hi in [('town', Decimal('7.37'), Decimal('9.60')), ('zero', Decimal('7.37'), Decimal('8.60')), ('dome', Decimal('8.60'), Decimal('9.60')), ('east', Decimal('16.30'), Decimal('17.30'))]:
        q = [(a, b) for a, b in zip(f, n) if lo <= Decimal(a['t']) < hi]
        spans = [(ns(a['gpu_start_s']), ns(a['gpu_end_s'])) for a, _ in q]
        durs = [(b - a) / 1e6 for a, b in spans]
        pres = [ns(a['present_s']) for a, _ in q if ns(a['present_s']) > 0]
        fps = (len(pres) - 1) * 1e9 / (pres[-1] - pres[0]) if len(pres) >= 2 else None
        out[wname] = dict(
            n=len(q),
            gpu_median_ms=round(st.median(durs), 3),
            busy_per_frame_ms=round(union_intervals(spans) / 1e6 / len(q), 3),
            display_fps=round(fps, 3) if fps else None,
            uploads=sum(int(b['uploads']) for _, b in q),
            bytes=sum(int(b['charged_bytes']) for _, b in q),
        )
    return out

report['trace_overhead_vs_f'] = {
    '02-f': run_town_stats(D / 'runs/02-f'),
    '09-f': run_town_stats(D / 'runs/09-f'),
    '10-trace': run_town_stats(S10),
}

# 6. Cross-check C2/r2 and E2/phone against each other and raw runs/01..09
c2_win = read_csv(D / 'jobs/C2/r2/windows.csv')
c2_cond = read_csv(D / 'jobs/C2/r2/conditions.csv')
c2_pairs = read_csv(D / 'jobs/C2/r2/pairs.csv')
e2_runs = read_csv(D / 'jobs/E2/phone/runs.csv')
e2_gpu = read_csv(D / 'jobs/E2/phone/gpu.csv')
e2_pairs = read_csv(D / 'jobs/E2/phone/pairs.csv')

# Check E2 busy boundary bias: town vs weighted avg of sub0 and dome
e2_gpu_map = {(r['run'], r['window']): r for r in e2_gpu}
e2_busy_check = {}
for rname in [r['run'] for r in e2_runs]:
    t_row = e2_gpu_map[(rname, 'town')]
    s_row = e2_gpu_map[(rname, 'sub0')]
    d_row = e2_gpu_map[(rname, 'dome')]
    wavg = (int(s_row['n']) * float(s_row['busy']) + int(d_row['n']) * float(d_row['busy'])) / int(t_row['n'])
    # Also compute true entry-clipped busy for town from raw flight.csv
    rf = read_csv(D / 'runs' / rname / 'data/flight.csv')
    idx_town = [i for i, a in enumerate(rf) if Decimal('7.37') <= Decimal(a['t']) < Decimal('9.60')]
    prev_end = ns(rf[idx_town[0] - 1]['gpu_end_s'])
    town_spans = [(ns(rf[i]['gpu_start_s']), ns(rf[i]['gpu_end_s'])) for i in idx_town]
    clipped_spans = [(max(a, prev_end), b) for a, b in town_spans if b > prev_end]
    entry_ov_ms = max(0, prev_end - town_spans[0][0]) / 1e6
    e2_busy_check[rname] = dict(
        e2_town_busy=round(float(t_row['busy']), 4),
        e2_sub_dome_wavg=round(wavg, 4),
        sub_dome_excess_ms=round(wavg - float(t_row['busy']), 4),
        town_entry_overlap_ms=round(entry_ov_ms, 3),
        entry_clipped_town_busy=round(union_intervals(clipped_spans) / 1e6 / len(idx_town), 4),
    )

# Check C2/r2 vs E2/phone consistency on uploads, rows, thermal, pairs
c2_e2_diffs = []
for r in e2_runs:
    rn = r['run']
    cc = next(x for x in c2_cond if x['take'] == rn)
    if str(cc['accepted']) != str(r['excluded'] != 'True'):
        c2_e2_diffs.append(f"accepted mismatch {rn}")
    # Check town rows & uploads
    cw = next(x for x in c2_win if x['take'] == rn and x['window'] == 'town')
    if int(cw['rows']) != int(e2_gpu_map[(rn, 'town')]['n']):
        c2_e2_diffs.append(f"town rows mismatch {rn}")
    if f"[{cw['uploads']}, {cw['bytes']}]" != r['town_uploads']:
        c2_e2_diffs.append(f"town uploads mismatch {rn}")

# Check C2/r2 comparable pairs vs E2/phone zero-block pairs
e2_p_map = {(r['reference'], r['item'], r['window']): r for r in e2_pairs}
c2_p_map = {(r['left'], r['right'], r['window']): r for r in c2_pairs}
pair_agreements = []
for (a, b, w), er in e2_p_map.items():
    w_c2 = 'sub' if w == 'sub0' else w
    cr = c2_p_map.get((a, b, w_c2)) or c2_p_map.get((b, a, w_c2))
    if cr:
        e_ok = (er['blocks'] == '')
        c_ok = (cr['comparable'] == 'True')
        if e_ok != c_ok:
            pair_agreements.append((a, b, w, e_ok, c_ok, er['blocks'], cr['blocks']))

# Check C2/r2 encode_other_median_ms upper-median bug for even lengths
c2_enc_median_diffs = []
for cw in c2_win:
    if cw['window'] != 'town':
        continue
    rf = read_csv(D / 'runs' / cw['take'] / 'data/flight.csv')
    rn = read_csv(D / 'runs' / cw['take'] / 'data/nora.csv')
    encs_nu = [float(a['encode_ms']) for a, b in zip(rf, rn) if Decimal('7.37') <= Decimal(a['t']) < Decimal('9.60') and int(b['uploads']) == 0]
    true_med = st.median(encs_nu)
    c2_med = float(cw['encode_other_median_ms'])
    if abs(true_med - c2_med) > 1e-9:
        c2_enc_median_diffs.append(dict(take=cw['take'], n=len(encs_nu), true_median=round(true_med, 6), c2_upper_median=round(c2_med, 6)))

# Check C2/r2 upload.py end_thermal check & E2/phone RUN glob bug
run_dirs_now = sorted(p.name for p in (D / 'runs').iterdir())
c2_end_thermal_check = []
for p in sorted((D / 'runs').glob('0[1-9]-*')):
    meta = json.loads((p / 'data/nora219.json').read_text())
    rf = read_csv(p / 'data/flight.csv')
    row_heats = sorted({int(r['thermal']) for r in rf})
    if meta['end_thermal'] not in row_heats:
        c2_end_thermal_check.append((p.name, row_heats, meta['end_thermal']))

report['c2_e2_audit'] = dict(
    c2_e2_core_diffs=c2_e2_diffs,
    pair_eligibility_diffs=pair_agreements,
    e2_busy_boundary_bias=e2_busy_check,
    c2_encode_upper_median_diffs=c2_enc_median_diffs,
    c2_end_thermal_missed_on_01_09=c2_end_thermal_check,
    current_runs_dir_entries=run_dirs_now,
)

(OUT / 'audit_metrics.json').write_text(json.dumps(report, indent=2, ensure_ascii=False, default=lambda x: x.item() if hasattr(x, 'item') else str(x)) + '\n')
print('WROTE', OUT / 'audit_metrics.json')
print('SHA C2:', all(report['sha_verify']['C2_r2'].values()), 'E2:', all(report['sha_verify']['E2_phone'].values()))
print('DROPPED GPU ROWS:', report['xml_audit']['dropped_gpu_count'])
print('EXCLUDED CMDS:', report['join2_audit']['excluded_counts'])
print('SAME LANE OVERLAP:', {k: (v['count'], v['total_ms']) for k, v in same_ov.items()})
print('C2/E2 core diffs:', c2_e2_diffs, 'pair diffs:', pair_agreements)
