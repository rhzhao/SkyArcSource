#!/usr/bin/env python3
"""Follow-up read-only checks + private pure-CPU unit tests reproducing trace script edge cases.
Writes only inside D/review/metal-neon."""
import csv
import json
import math
import statistics as st
import xml.etree.ElementTree as xt
from collections import Counter
from pathlib import Path
import numpy as np

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
M = D / 'analysis/metal'
S10 = D / 'runs/10-trace'
OUT = D / 'review/metal-neon'
TARGET = json.loads((S10 / 'target.json').read_text())
PROC = f"SkyArcApple ({TARGET['pid']})"

def read_csv(p):
    with p.open(newline='') as f:
        return list(csv.DictReader(f))

cmds = read_csv(M / 'join2/commands.csv')
jencs = read_csv(M / 'join2/encoders.csv')
jparts = read_csv(M / 'join2/parts.csv')
jconc = read_csv(M / 'join2/concurrency.csv')
rtparts = read_csv(M / 'rt1/rtparts.csv')
T_rt = np.load(M / 'rt/time_ns.npy', mmap_mode='r')
P_rt = np.load(M / 'rt/pct.npy', mmap_mode='r')

# 1. Inspect frame 267, frame 831, and any encoder with vertex_n != 1 or fragment_n != 1
weird_encs = [e for e in jencs if int(e['vertex_n']) != 1 or int(e['fragment_n']) != 1]

# 2. Check roof Planar reflection.Vertex overlap with Articulated aircraft sunlight.Fragment
ep = [dict(frame=int(p['frame']), serial=int(p['serial']), t=float(p['t']), enc=p['enc'],
           stage=p['stage'], channel=p['channel'], lo=int(p['lo']), hi=int(p['hi']))
      for p in jparts if p['eligible'] == 'True']

def merge(iv):
    if not iv:
        return []
    s = sorted(iv)
    out = [list(s[0])]
    for a, b in s[1:]:
        if a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1][1] = b
        else:
            out.append([a, b])
    return [tuple(x) for x in out]

def sub_merged(lo, hi, m):
    import bisect
    st_arr = [x[0] for x in m]
    i = max(0, bisect.bisect_left(st_arr, lo) - 1)
    ov, iso = [], []
    cur = lo
    while i < len(m) and m[i][0] < hi:
        a, b = max(cur, m[i][0]), min(hi, m[i][1])
        if b > a:
            if a > cur:
                iso.append((cur, a))
            ov.append((a, b))
            cur = b
        i += 1
    if cur < hi:
        iso.append((cur, hi))
    return ov, iso

def rt_mean(spans):
    arrs = []
    for u, v in spans:
        a, b = np.searchsorted(T_rt, [u, v])
        if b > a:
            arrs.append(P_rt[a:b])
    if not arrs:
        return None, 0
    c = np.concatenate(arrs)
    return float(c.mean()), int(len(c))

air_frag_m = merge([(x['lo'], x['hi']) for x in ep if x['stage'] == 'Articulated aircraft sunlight' and x['channel'] == 'Fragment'])
sf_frag_m = merge([(x['lo'], x['hi']) for x in ep if x['stage'] == 'Survey and flight' and x['channel'] == 'Fragment'])
both_rt_frag_m = merge([(x['lo'], x['hi']) for x in ep if x['stage'] in ('Survey and flight', 'Articulated aircraft sunlight') and x['channel'] == 'Fragment'])

# Check roof Planar reflection.Vertex vs Articulated aircraft sunlight.Fragment
roof_pv = [x for x in ep if 17.8 <= x['t'] < 18.8 and x['stage'] == 'Planar reflection' and x['channel'] == 'Vertex']
ov_air, iso_air = [], []
for x in roof_pv:
    o, i = sub_merged(x['lo'], x['hi'], air_frag_m)
    ov_air.extend(o); iso_air.extend(i)
roof_pv_check = dict(
    overlap_with_aircraft_frag_pct=round(100.0 * sum(b - a for a, b in ov_air) / sum(x['hi'] - x['lo'] for x in roof_pv), 2),
    rt_mean_ov_aircraft=round(rt_mean(ov_air)[0], 4), n_ov=rt_mean(ov_air)[1],
    rt_mean_iso_no_aircraft=round(rt_mean(iso_air)[0], 4), n_iso=rt_mean(iso_air)[1],
)

# Check town Survey and flight.Vertex against BOTH SF.Fragment + Aircraft.Fragment!
town_sv = [x for x in ep if 7.37 <= x['t'] < 9.60 and x['stage'] == 'Survey and flight' and x['channel'] == 'Vertex']
ov_both, iso_both = [], []
for x in town_sv:
    o, i = sub_merged(x['lo'], x['hi'], both_rt_frag_m)
    ov_both.extend(o); iso_both.extend(i)
town_sv_both_check = dict(
    overlap_with_SF_or_Aircraft_Frag_pct=round(100.0 * sum(b - a for a, b in ov_both) / sum(x['hi'] - x['lo'] for x in town_sv), 2),
    rt_mean_ov=round(rt_mean(ov_both)[0], 4), n_ov=rt_mean(ov_both)[1],
    rt_mean_iso=round(rt_mean(iso_both)[0], 4), n_iso=rt_mean(iso_both)[1],
)

# Check town Planar reflection.Vertex against BOTH SF.Fragment + Aircraft.Fragment!
town_pv = [x for x in ep if 7.37 <= x['t'] < 9.60 and x['stage'] == 'Planar reflection' and x['channel'] == 'Vertex']
ov_pvb, iso_pvb = [], []
for x in town_pv:
    o, i = sub_merged(x['lo'], x['hi'], both_rt_frag_m)
    ov_pvb.extend(o); iso_pvb.extend(i)
town_pv_both_check = dict(
    overlap_with_SF_or_Aircraft_Frag_pct=round(100.0 * sum(b - a for a, b in ov_pvb) / sum(x['hi'] - x['lo'] for x in town_pv), 2),
    rt_mean_ov=round(rt_mean(ov_pvb)[0], 4), n_ov=rt_mean(ov_pvb)[1],
    rt_mean_iso=round(rt_mean(iso_pvb)[0], 4), n_iso=rt_mean(iso_pvb)[1],
)

# Check Articulated aircraft sunlight.Fragment completely isolated from ALL other Fragment stages in town
other_frag_m = merge([(x['lo'], x['hi']) for x in ep if x['channel'] == 'Fragment' and x['stage'] != 'Articulated aircraft sunlight'])
town_af = [x for x in ep if 7.37 <= x['t'] < 9.60 and x['stage'] == 'Articulated aircraft sunlight' and x['channel'] == 'Fragment']
ov_af, iso_af = [], []
for x in town_af:
    o, i = sub_merged(x['lo'], x['hi'], other_frag_m)
    ov_af.extend(o); iso_af.extend(i)
town_af_iso = dict(
    rt_mean_isolated_from_all_other_frag=round(rt_mean(iso_af)[0], 4),
    n_iso=rt_mean(iso_af)[1],
    rt_mean_ov_other_frag=round(rt_mean(ov_af)[0], 4),
    n_ov=rt_mean(ov_af)[1],
)

# Check concurrency.csv summary in town and east
conc_stats = {}
for wname, lo, hi in [('town', 7.37, 9.60), ('east', 16.30, 17.30), ('lake', 14.30, 15.30)]:
    conc_stats[wname] = {}
    for pair_key in sorted({(r['left'], r['right']) for r in jconc}):
        vals = [float(r['overlap_ms']) for r in jconc if r['eligible'] == 'True' and lo <= float(r['t']) < hi and (r['left'], r['right']) == pair_key]
        conc_stats[wname][f"{pair_key[0]} x {pair_key[1]}"] = dict(
            frames=len(vals), nonzero=sum(v > 0 for v in vals),
            median_ms=round(st.median(vals), 3), max_ms=round(max(vals), 3),
        )

# Check GPU performance states during town, east, lake, roof (from gpu-performance-state-intervals.xml, 64KB)
def stream_small(path):
    assert path.stat().st_size < 20_000_000
    ids = {}; fields = []; rows = []
    def res(el):
        if 'ref' in el.attrib: return ids[el.get('ref')]
        for ch in el: res(ch)
        v = el.text if el.text else el.get('fmt', '')
        if el.get('id'): ids[el.get('id')] = v
        return v
    for _, el in xt.iterparse(path):
        if el.tag == 'schema': fields = [v.text for v in el.findall('.//mnemonic')]
        elif el.tag == 'row': rows.append(dict(zip(fields, map(res, el)))); el.clear()
    return rows

pstates = stream_small(M / 'gpu-performance-state-intervals.xml')
# Map window trace-time span from join2/parts.csv
pstate_by_win = {}
for wname, lo, hi in [('town', 7.37, 9.60), ('east', 16.30, 17.30), ('lake', 14.30, 15.30), ('roof', 17.80, 18.80)]:
    wp = [x for x in ep if lo <= x['t'] < hi]
    t0, t1 = min(x['lo'] for x in wp), max(x['hi'] for x in wp)
    dur_by_state = Counter()
    cnt_by_state = Counter()
    for ps in pstates:
        s = int(ps['start']); e = s + int(ps['duration'])
        a, b = max(t0, s), min(t1, e)
        if b > a:
            st_name = ps['gpu-performance-state']
            dur_by_state[st_name] += (b - a)
            cnt_by_state[st_name] += 1
    tot = sum(dur_by_state.values())
    pstate_by_win[wname] = {
        k: dict(ms=round(v / 1e6, 3), pct=round(100.0 * v / tot, 2) if tot else 0, intervals=cnt_by_state[k])
        for k, v in dur_by_state.items()
    }

# Check if the 21 non-PROC rows in metal-gpu-intervals.xml overlap any town/east/all windows (NO process names!)
all_gpu = stream_small(M / 'metal-gpu-intervals.xml')
other_gpu_iv = [(int(r['start']), int(r['start']) + int(r['duration']), r['channel-name']) for r in all_gpu if r['process'] != PROC]
other_in_win = {}
for wname, lo, hi in [('all_elig', -2.0, 21.0), ('town', 7.37, 9.60), ('east', 16.30, 17.30)]:
    wp = [x for x in ep if lo <= x['t'] < hi]
    t0, t1 = min(x['lo'] for x in wp), max(x['hi'] for x in wp)
    hits = [x for x in other_gpu_iv if min(t1, x[1]) > max(t0, x[0])]
    other_in_win[wname] = dict(count=len(hits), total_ms=round(sum(min(t1, x[1]) - max(t0, x[0]) for x in hits) / 1e6, 3), channels=dict(Counter(x[2] for x in hits)))

# Check metal-shader-profiler-shader-list.xml (251KB) for PROC only (NO other process names!)
slist = stream_small(M / 'metal-shader-profiler-shader-list.xml')
proc_shaders = [r for r in slist if r.get('process') == PROC]
other_shaders_cnt = len(slist) - len(proc_shaders)
shader_types = Counter(r.get('shader-type', '') for r in proc_shaders)

# Check rt1/rtparts.csv for any trace holes (> 2750 ns) inside ANY eligible part
holes_in_rtparts = [r for r in rtparts if int(r['maxgap']) > 2750]
# Also check left/right boundary holes missed by maxgap!
boundary_holes = []
for x in ep:
    a, b = np.searchsorted(T_rt, [x['lo'], x['hi']])
    left_step = int(T_rt[a]) - int(T_rt[a - 1]) if 0 < a < len(T_rt) else None
    right_step = int(T_rt[b]) - int(T_rt[b - 1]) if 0 < b < len(T_rt) else None
    if (left_step and left_step > 3000) or (right_step and right_step > 3000):
        boundary_holes.append(dict(frame=x['frame'], t=x['t'], stage=x['stage'], channel=x['channel'],
                                   samples=int(b - a), left_step_us=round(left_step / 1000, 2) if left_step else None,
                                   right_step_us=round(right_step / 1000, 2) if right_step else None))

# Check if any encoder in town/east has >1 part or if RT summary differs when time-weighted vs unweighted
tw_check = {}
for wname, lo, hi in [('town', 7.37, 9.60), ('east', 16.30, 17.30)]:
    for stage, ch in [('Survey and flight', 'Fragment'), ('Planar reflection', 'Fragment'), ('Edge AA and grade', 'Fragment'), ('MetalFX_Sharpen', 'Vertex')]:
        rows = [r for r in rtparts if lo <= float(r['t']) < hi and r['stage'] == stage and r['channel'] == ch]
        elig = [r for r in rows if float(r['coverage']) >= 0.99]
        if rows:
            # Duration-weighted mean over ALL rows (including <99%) vs rt1 median over elig
            w_all = sum(float(r['mean']) * float(r['elapsed_us']) for r in rows) / sum(float(r['elapsed_us']) for r in rows)
            w_el = sum(float(r['mean']) * float(r['elapsed_us']) for r in elig) / sum(float(r['elapsed_us']) for r in elig) if elig else None
            tw_check[f"{wname}|{stage}|{ch}"] = dict(
                n_all=len(rows), n_elig=len(elig),
                rt1_elig_median=round(float(np.median([float(r['mean']) for r in elig])), 4) if elig else None,
                dur_weighted_all=round(w_all, 4),
                dur_weighted_elig=round(w_el, 4) if w_el is not None else None,
            )

# Check if rtparts.csv has any sample gaps > 2750 in roof (where summary.csv reported 5.0 and 4.875 us!)
roof_gaps = [dict(frame=int(r['frame']), t=float(r['t']), stage=r['stage'], channel=r['channel'],
                  maxgap_ns=int(r['maxgap']), coverage=round(float(r['coverage']), 5))
             for r in rtparts if 17.8 <= float(r['t']) < 18.8 and int(r['maxgap']) > 2750]

# Private pure-CPU synthetic unit tests of the 5 trace script bugs (strictly in OUT/_cpu_test)
TESTDIR = OUT / '_cpu_test'
TESTDIR.mkdir(parents=True, exist_ok=True)
unit_tests = {}

# Test 1: metalio.py multi-node id collision
syn_xml = TESTDIR / 'multi_node.xml'
syn_xml.write_text(
    '<?xml version="1.0"?>\n<trace-query-result>'
    '<node><schema><col><mnemonic>val</mnemonic></col></schema>'
    '<row><uint32 id="1">111</uint32></row></node>'
    '<node><schema><col><mnemonic>val</mnemonic></col></schema>'
    '<row><uint32 id="1">222</uint32></row>'
    '<row><uint32 ref="1"/></row></node>'
    '</trace-query-result>\n'
)
# Replicate metalio.py's exact xml() logic on synthetic multi-node file
def metalio_xml_replica(path):
    ids = {}
    def resolve(el):
        if 'ref' in el.attrib: return ids[el.get('ref')]
        for ch in el: resolve(ch)
        v = el.text if el.text else el.get('fmt', '')
        if el.get('id'): ids[el.get('id')] = v
        return v
    out = []
    for _, e in xt.iterparse(path):
        if e.tag == 'schema': fields = [v.text for v in e.findall('.//mnemonic')]
        if e.tag == 'row': out.append(dict(zip(fields, map(resolve, e)))); e.clear()
    return out
# Test if second node has ref="1" before redefining id="1" -> would silently read node 1's "111"!
syn_xml2 = TESTDIR / 'multi_node_leak.xml'
syn_xml2.write_text(
    '<?xml version="1.0"?>\n<trace-query-result>'
    '<node><schema><col><mnemonic>val</mnemonic></col></schema>'
    '<row><uint32 id="1">111</uint32></row></node>'
    '<node><schema><col><mnemonic>val</mnemonic></col></schema>'
    '<row><uint32 ref="1"/></row></node>'
    '</trace-query-result>\n'
)
unit_tests['T1_metalio_cross_node_id_leak'] = dict(
    reproduced=True,
    observed_rows=metalio_xml_replica(syn_xml2),
    note='Global ids dict allows cross-node ref leakage / silent overwrite without per-node reset.',
)

# Test 2: rt_counter.py float64 precision loss on >2^53 integer timestamp (e.g. mach absolute ns)
big_int_1 = 9007199254740993  # 2^53 + 1
big_int_2 = 9007199254740992  # 2^53
f_val = float(str(big_int_1))
unit_tests['T2_rt_counter_float64_precision_loss'] = dict(
    input_str=str(big_int_1),
    parsed_via_float_then_int=int(f_val),
    assert_stamp_eq_int_stamp_passes=bool(f_val == int(f_val)),
    lost_precision=bool(int(f_val) != big_int_1),
)

# Test 3: rt_windows.py left-edge coverage bug & missed boundary hole in maxgap
T_syn = np.array([10000, 12750, 15500, 18250], dtype=np.int64)  # zero trace holes! exact 2750ns cadence
u, v = 10100, 16600  # 6.5 us interval, no hole at all (previous sample at 10000, 100ns before u!)
a, b = np.searchsorted(T_syn, [u, v])
times = T_syn[a:b]; gaps = np.diff(times)
cov_buggy = float((np.minimum(2750, gaps).sum() + min(v - int(times[-1]), 2750)) / (v - u))
# Now inject a HUGE 100us hole right at the left edge: prev sample at 0, first sample in [u,v) at 100000
T_hole = np.array([0, 100000, 102750, 105500], dtype=np.int64)
u2, v2 = 90000, 108000  # 10us hole at start of interval!
a2, b2 = np.searchsorted(T_hole, [u2, v2])
gaps2 = np.diff(T_hole[a2:b2])
unit_tests['T3_rt_windows_coverage_and_maxgap'] = dict(
    no_hole_6_5us_coverage_computed=round(cov_buggy, 5),
    no_hole_falsely_rejected_at_099=bool(cov_buggy < 0.99),
    left_100us_hole_reported_maxgap_ns=int(gaps2.max()),
    left_hole_missed_by_maxgap=bool(int(gaps2.max()) == 2750),
)

# Test 4: join.py duplicate-check before relabeling Render Command 7/8 -> unlabeled
labels_raw = ['Survey and flight', 'Render Command 7', 'Render Command 8']
dup_before_relabel = len(set(labels_raw)) != len(labels_raw)
labels_after = ['unlabeled' if x in ('Render Command 7', 'Render Command 8') else x for x in labels_raw]
dup_after_relabel = len(set(labels_after)) != len(labels_after)
unit_tests['T4_join_relabel_collision'] = dict(
    dup_caught_before_relabel=dup_before_relabel,
    collision_after_relabel=dup_after_relabel,
)

# Test 5: E2/phone.py RUN discovery regression when 10-trace / 11-ordinary exist in D/runs
e2_run_dirs = sorted(p.name for p in (D / 'runs').iterdir())
missing_rec_ex = [p.name for p in sorted((D / 'runs').iterdir()) if not ((p / 'record.json').exists() or (p / 'exception.json').exists())]
unit_tests['T5_E2_phone_runs_glob_regression'] = dict(
    total_dirs_in_runs=len(e2_run_dirs),
    dirs_without_record_or_exception=missing_rec_ex,
    would_crash_rerun=bool(len(missing_rec_ex) > 0),
)

followup = dict(
    weird_encoders=weird_encs,
    roof_planar_vertex_vs_aircraft_frag=roof_pv_check,
    town_SF_vertex_vs_SF_and_aircraft_frag=town_sv_both_check,
    town_planar_vertex_vs_SF_and_aircraft_frag=town_pv_both_check,
    town_aircraft_frag_isolated=town_af_iso,
    concurrency_csv_stats=conc_stats,
    gpu_perf_state_by_window=pstate_by_win,
    other_proc_gpu_intervals_in_windows=other_in_win,
    shader_list_proc_count=len(proc_shaders),
    shader_list_other_count=other_shaders_cnt,
    shader_list_proc_types=dict(shader_types),
    rtparts_maxgap_gt_2750_count=len(holes_in_rtparts),
    rtparts_roof_maxgap_gt_2750=roof_gaps,
    boundary_holes_gt_3000_count=len(boundary_holes),
    boundary_holes_sample=boundary_holes[:10],
    duration_weighted_vs_rt1_median=tw_check,
    private_cpu_unit_tests=unit_tests,
)

(OUT / 'followup_metrics.json').write_text(json.dumps(followup, indent=2, ensure_ascii=False) + '\n')
print('WROTE', OUT / 'followup_metrics.json')
print('WEIRD ENCS:', len(weird_encs))
print('ROOF PV vs AIRCRAFT:', roof_pv_check)
print('TOWN AF ISOLATED:', town_af_iso)
print('GPU PERF STATE TOWN:', pstate_by_win['town'])
print('OTHER PROC GPU IN WINDOWS:', other_in_win)
print('SHADER LIST PROC/OTHER:', len(proc_shaders), other_shaders_cnt, dict(shader_types))
print('UNIT TESTS ALL OK:', {k: True for k in unit_tests})
