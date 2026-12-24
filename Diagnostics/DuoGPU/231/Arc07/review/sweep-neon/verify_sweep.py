#!/usr/bin/env python3
"""Independent CPU audit of tools/trace3, analysis/metal/{rt2a,swept2}, and jobs/B1/trace.
Read-only on inputs; outputs only to D/review/sweep-neon.
Never loads giant raw XML files into memory; never prints other process names or device IDs.
"""
import csv
import hashlib
import json
import math
import os
import statistics as st
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import numpy as np

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
M = D / 'analysis/metal'
R = D / 'runs/10-trace'
T3 = D / 'tools/trace3'
B1 = D / 'jobs/B1/trace'
OUT = D / 'review/sweep-neon'

TARGET_PID = json.loads((R / 'target.json').read_text())['pid']
TARGET_PROC = f'SkyArcApple ({TARGET_PID})'


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def parse_xml_stream(path: Path, expected_schema: str):
    """Independent per-node streaming XML parser."""
    node = None
    ids = {}
    fields = None
    nodes = 0
    for ev, el in ET.iterparse(path, events=('start', 'end')):
        if ev == 'start':
            if el.tag == 'node':
                assert node is None
                node = el
                ids = {}
                fields = None
                nodes += 1
            continue
        if el.tag == 'schema':
            assert el.get('name') == expected_schema
            fields = [x.text for x in el.findall('.//mnemonic')]
        elif el.tag == 'row':
            def res(x):
                if 'ref' in x.attrib:
                    return ids[x.get('ref')]
                for ch in x:
                    res(ch)
                v = x.text if (x.text and x.text.strip()) else x.get('fmt', '')
                if x.get('id') is not None:
                    ids[x.get('id')] = v
                return v
            yield dict(zip(fields, (res(c) for c in el)))
            node.remove(el)
            el.clear()
        elif el.tag == 'node':
            node = None
            el.clear()
    assert nodes > 0 and node is None


def merge_intervals(spans):
    out = []
    for a, b in sorted(spans):
        assert a < b
        if out and a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1][1] = b
        else:
            out.append([a, b])
    return out


def union_len(spans):
    return sum(b - a for a, b in merge_intervals(spans))


def audit_pins_and_rt2a():
    res = {}
    pins_path = T3 / 'pins.sha256'
    res['pins_sha256'] = sha256_file(pins_path)
    res['pins_prefix_match'] = res['pins_sha256'].startswith('c610df8b08105c')
    entries = []
    for line in pins_path.read_text().splitlines():
        if not line.strip():
            continue
        h, rel = line.split(None, 1)
        got = sha256_file(D / rel)
        entries.append(dict(file=rel, match=(got == h)))
    res['pins_entries_ok'] = all(e['match'] for e in entries)
    res['pins_count'] = len(entries)

    origin = json.loads((M / 'rt2a/origin.json').read_text())
    xml_path = M / 'gpu-counter-value.xml'
    xml_sha = sha256_file(xml_path)
    res['counter_xml_sha_match'] = (xml_sha == origin['sha256'])

    t = np.load(M / 'rt2a/time_ns.npy', mmap_mode='r')
    p = np.load(M / 'rt2a/pct.npy', mmap_mode='r')
    t_old = np.load(M / 'rt/time_ns.npy', mmap_mode='r')
    p_old = np.load(M / 'rt/pct.npy', mmap_mode='r')
    res['rt2a_dtype_t'] = str(t.dtype)
    res['rt2a_dtype_p'] = str(p.dtype)
    res['rt2a_len'] = int(len(t))
    res['rt2a_eq_rt_old'] = bool(np.array_equal(t, t_old) and np.array_equal(p, p_old))

    diffs = np.diff(t)
    holes_idx = np.flatnonzero(diffs > 2750)
    res['holes_count'] = int(len(holes_idx))
    res['missing_ns'] = int((diffs[holes_idx] - 2750).sum())
    res['longest_interval_ns'] = int(diffs.max())
    res['first_hole_ns'] = int(t[holes_idx[0]])
    res['rt2a_start_ns'] = int(t[0])
    res['rt2a_stop_ns'] = int(t[-1])

    # Spot-check head 5 rows and tail 5 rows of gpu-counter-value.xml without loading full file
    head_lines = []
    with xml_path.open('rb') as f:
        for _ in range(10):
            ln = f.readline()
            if not ln:
                break
            head_lines.append(ln.decode('utf-8', errors='replace'))
    # Extract first <row> ... up to 5 rows
    rows_head = []
    head_ids = {}
    buf = ''.join(head_lines)
    idx = buf.find('<row>')
    if idx >= 0:
        for line in buf[idx:].splitlines():
            if line.startswith('<row>'):
                el = ET.fromstring(line)
                vals = []
                for c in el:
                    if 'ref' in c.attrib:
                        vals.append(head_ids[c.attrib['ref']])
                    else:
                        head_ids[c.attrib['id']] = c.text
                        vals.append(c.text)
                rows_head.append((int(vals[0]), float(vals[2])))
                if len(rows_head) >= 5:
                    break
    head_matches = all(
        int(t[k]) == rows_head[k][0] and float(p[k]) == rows_head[k][1]
        for k in range(len(rows_head))
    )
    # Tail bytes check
    with xml_path.open('rb') as f:
        f.seek(max(0, xml_path.stat().st_size - 2048))
        tail_txt = f.read().decode('utf-8', errors='replace')
    tail_rows = []
    for line in tail_txt.splitlines():
        if line.startswith('<row>') and line.endswith('</row>'):
            el = ET.fromstring(line)
            # Some cells may be ref; timestamp (el[0]) is always new id, pct (el[2]) may be id or ref
            ts = int(el[0].text) if el[0].text else None
            val = float(el[2].text) if el[2].text else None
            tail_rows.append((ts, val))
    tail_last_ts_match = (tail_rows[-1][0] == int(t[-1])) if tail_rows else False
    res['head_spot_check_n'] = len(rows_head)
    res['head_spot_check_ok'] = head_matches
    res['tail_ends_clean'] = tail_txt.rstrip().endswith('</node></trace-query-result>')
    res['tail_last_ts_match'] = tail_last_ts_match
    return res, t, p


def audit_swept2(t_arr, p_arr):
    res = {}
    g = list(parse_xml_stream(M / 'metal-gpu-intervals.xml', 'metal-gpu-intervals'))
    enc = [x for x in parse_xml_stream(M / 'metal-application-encoders-list.xml', 'metal-application-encoders-list')
           if x['process'] == TARGET_PROC]
    cmds_rows = list(csv.DictReader((M / 'join2/commands.csv').open()))
    cmds = {r['cmd']: r for r in cmds_rows}
    em = {x['encoder-id']: x for x in enc}

    res['raw_intervals'] = len(g)
    res['target_encoders'] = len(enc)
    res['raw_channels'] = dict(Counter(x['channel-name'] for x in g))
    res['raw_states'] = dict(Counter(x['state'] for x in g))

    # Check metal-gpu-state-intervals.xml channels (only 3.4 MB, no process names disclosed)
    st_ch = Counter()
    for x in parse_xml_stream(M / 'metal-gpu-state-intervals.xml', 'metal-gpu-state-intervals'):
        st_ch[x.get('channel-name', '')] += 1
    res['gpu_state_intervals_channels'] = dict(st_ch)

    # Check gpu-performance-state-info & intervals
    perf_info = list(parse_xml_stream(M / 'gpu-performance-state-info.xml', 'gpu-performance-state-info'))
    perf_int = list(parse_xml_stream(M / 'gpu-performance-state-intervals.xml', 'gpu-performance-state-intervals'))
    res['perf_state_consistent_enabled'] = [x.get('consistent-state-enabled') for x in perf_info]
    res['perf_state_switches'] = len(perf_int)
    res['perf_state_first_ns'] = min(int(x['start']) for x in perf_int) if perf_int else None

    # Check interval max_hi vs rt2a stop
    all_hi = [int(x['start']) + int(x['duration']) for x in g]
    res['gpu_intervals_min_lo'] = min(int(x['start']) for x in g)
    res['gpu_intervals_max_hi'] = max(all_hi)
    res['rt2a_stop_minus_gpu_max_hi_ns'] = int(t_arr[-1]) - res['gpu_intervals_max_hi']

    # Reconcile same-channel Fragment overlap: ALL raw vs mapped vs eligible
    def same_channel_overlap_ns(rows_list):
        ev = defaultdict(list)
        for idx, (a, b) in enumerate(rows_list):
            ev[a].append(1)
            ev[b].append(-1)
        active = 0
        prev = None
        tot = 0
        for x in sorted(ev):
            if active > 1 and prev is not None:
                tot += x - prev
            active += sum(ev[x])
            prev = x
        return tot

    frag_all = [(int(x['start']), int(x['start']) + int(x['duration'])) for x in g if x['channel-name'] == 'Fragment']
    frag_mapped = [(int(x['start']), int(x['start']) + int(x['duration']))
                   for x in g if x['channel-name'] == 'Fragment' and x['process'] == TARGET_PROC and x['encoder-id'] in em]
    frag_elig = [(int(x['start']), int(x['start']) + int(x['duration']))
                 for x in g if x['channel-name'] == 'Fragment' and x['process'] == TARGET_PROC and x['encoder-id'] in em
                 and cmds[x['cmdbuffer-id']]['eligible'] == 'True']
    res['same_channel_frag_overlap_ns'] = dict(
        all_raw_14256=same_channel_overlap_ns(frag_all),
        mapped_14219=same_channel_overlap_ns(frag_mapped),
        eligible_829=same_channel_overlap_ns(frag_elig),
    )

    # Check swept2/frames.csv for cross-command sameF_ns attribution bug
    frames_csv = list(csv.DictReader((M / 'swept2/frames.csv').open()))
    parts_csv = list(csv.DictReader((M / 'swept2/parts.csv').open()))
    # Sum any_same_ns per cmd across all Fragment parts of cmd
    own_sameF = defaultdict(int)
    for r in parts_csv:
        if r['channel'] == 'Fragment':
            # Note: parts of same cmd can overlap each other on Fragment! So compute union instead
            pass

    # Independent sweep on all 14,256 intervals to check jobs[q]['sameF'] vs actual cmd's own Fragment overlap
    spans = []
    meta = {}
    for i, x in enumerate(g):
        a = int(x['start'])
        b = a + int(x['duration'])
        spans.append((a, b))
        if x['process'] == TARGET_PROC and x['encoder-id'] in em:
            meta[i] = (x['cmdbuffer-id'], em[x['encoder-id']]['encoder-label'], x['channel-name'])

    edges = defaultdict(list)
    for i, (a, b) in enumerate(spans):
        edges[a].append((1, i))
        edges[b].append((-1, i))
    active = set()
    prev = None
    cmd_sameF_reported = defaultdict(int)
    cmd_sameF_own = defaultdict(int)
    cmd_sameF_foreign_only = defaultdict(int)
    cmd_parallel_reported = defaultdict(int)
    cmd_parallel_own_both = defaultdict(int)
    foreign_examples = []
    for x in sorted(edges):
        if active and prev is not None:
            dt = x - prev
            act_F = [i for i in active if g[i]['channel-name'] == 'Fragment']
            act_V = [i for i in active if g[i]['channel-name'] == 'Vertex']
            mapped_cmds = {meta[i][0] for i in active if i in meta}
            for q in mapped_cmds:
                q_has_F = any(i in meta and meta[i][0] == q and meta[i][2] == 'Fragment' for i in active)
                q_has_V = any(i in meta and meta[i][0] == q and meta[i][2] == 'Vertex' for i in active)
                if len(act_F) > 1:
                    cmd_sameF_reported[q] += dt
                    if q_has_F:
                        cmd_sameF_own[q] += dt
                    else:
                        cmd_sameF_foreign_only[q] += dt
                        if len(foreign_examples) < 5 and cmds[q]['eligible'] == 'True':
                            foreign_examples.append(dict(
                                serial=cmds[q]['serial'], t=cmds[q]['t'], a=prev, b=x, dt=dt,
                                q_channels=('V' if q_has_V else '') + ('F' if q_has_F else ''),
                                active_F_cmds=sorted({cmds[meta[i][0]]['serial'] for i in act_F if i in meta})
                            ))
                if act_F and act_V:
                    cmd_parallel_reported[q] += dt
                    if q_has_F and q_has_V:
                        cmd_parallel_own_both[q] += dt
        for v, i in sorted(edges[x]):
            if v < 0:
                active.remove(i)
            else:
                active.add(i)
        prev = x

    # Compare against swept2/frames.csv
    sameF_csv_mismatch = 0
    foreign_affected_cmds = 0
    max_foreign_sameF = (0, None)
    for fr in frames_csv:
        q = fr['cmd']
        if int(fr['sameF_ns']) != cmd_sameF_reported[q]:
            sameF_csv_mismatch += 1
        if cmd_sameF_foreign_only[q] > 0:
            foreign_affected_cmds += 1
            if cmd_sameF_foreign_only[q] > max_foreign_sameF[0]:
                max_foreign_sameF = (cmd_sameF_foreign_only[q], dict(
                    serial=fr['serial'], t=fr['t'], reported_sameF_ns=int(fr['sameF_ns']),
                    own_sameF_ns=cmd_sameF_own[q], foreign_only_sameF_ns=cmd_sameF_foreign_only[q]
                ))

    res['frames_sameF_recompute_mismatch'] = sameF_csv_mismatch
    res['frames_sameF_foreign_only_affected_cmds'] = foreign_affected_cmds
    res['frames_sameF_foreign_only_total_ns'] = sum(cmd_sameF_foreign_only.values())
    res['frames_sameF_own_total_ns'] = sum(cmd_sameF_own.values())
    res['frames_sameF_max_foreign_example'] = max_foreign_sameF[1]
    res['frames_sameF_foreign_examples'] = foreign_examples[:3]

    # Check concurrency.csv sub0 + dome vs town boundary overlap
    conc = {r['window']: r for r in csv.DictReader((M / 'swept2/concurrency.csv').open())}
    res['sub0_plus_dome_minus_town_union_ns'] = (
        int(conc['sub0']['union_ns']) + int(conc['dome']['union_ns']) - int(conc['town']['union_ns'])
    )
    res['town_union_ms_per_frame'] = int(conc['town']['union_ns']) / int(conc['town']['frames']) / 1e6
    res['sub0_union_ms_per_frame'] = int(conc['sub0']['union_ns']) / int(conc['sub0']['frames']) / 1e6
    res['dome_union_ms_per_frame'] = int(conc['dome']['union_ns']) / int(conc['dome']['frames']) / 1e6

    # Check float vs Decimal window cut across all 8 windows
    windows = dict(town=('7.37','9.6'), east=('16.3','17.3'), port=('6.18','7.18'), lake=('14.3','15.3'),
                   roof=('17.8','18.8'), dome=('8.6','9.6'), sub0=('7.37','8.60'), low_partial=('18.5','19.5'))
    win_cut_diffs = 0
    for w, (lo, hi) in windows.items():
        s_flt = {r['serial'] for r in cmds_rows if r['eligible'] == 'True' and float(lo) <= float(r['t']) < float(hi)}
        s_dec = {r['serial'] for r in cmds_rows if r['eligible'] == 'True' and Decimal(lo) <= Decimal(r['t']) < Decimal(hi)}
        if s_flt != s_dec:
            win_cut_diffs += 1
    res['window_float_vs_decimal_diffs'] = win_cut_diffs

    # Check fragment-slices.csv: low_partial cutoff, roof holes, and town Survey single phase bias
    slices = list(csv.DictReader((M / 'swept2/fragment-slices.csv').open()))
    low_failed = []
    roof_holes = []
    for sl in slices:
        if sl['eligible'] != 'True':
            continue
        tf = float(sl['t'])
        if 18.5 <= tf < 19.5 and 'missing' in sl['filter']:
            low_failed.append(sl)
        if 17.8 <= tf < 18.8 and int(sl['largest_gap_ns']) > 0:
            roof_holes.append(dict(
                serial=sl['serial'], t=sl['t'], stage=sl['stage'], cond=sl['condition'],
                ns=int(sl['ns']), gap=int(sl['largest_gap_ns']), retain=sl['retain'], filter=sl['filter']
            ))

    low_failed_serials = sorted({int(x['serial']) for x in low_failed})
    low_past_rt_stop = sorted({
        int(x['serial']) for x in slices
        if x['eligible'] == 'True' and 18.5 <= float(x['t']) < 19.5 and int(x['hi']) > int(t_arr[-1])
    })
    res['low_partial_missing_serials'] = low_failed_serials
    res['low_partial_past_rt_stop_serials'] = low_past_rt_stop
    res['low_partial_missing_serial_count'] = len(low_failed_serials)
    res['roof_hole_slices_count'] = len(roof_holes)
    res['roof_hole_retained_slices'] = [x for x in roof_holes if x['retain'] == 'True']

    # Check Survey and flight Fragment single vs opposite phase within each frame in town
    # Map (cmd) -> (lo, hi) of Survey and flight Fragment
    sf_span = {}
    for x in g:
        if x['process'] == TARGET_PROC and x['encoder-id'] in em and x['channel-name'] == 'Fragment':
            if em[x['encoder-id']]['encoder-label'] == 'Survey and flight':
                sf_span[x['cmdbuffer-id']] = (int(x['start']), int(x['start']) + int(x['duration']))

    single_rel_mids = []
    opp_rel_mids = []
    used_single_cmds = set()
    all_town_cmds = set()
    sf_dur_by_cmd = {}
    # Also check direct math.fsum vs guard_sum float64 precision on town Survey single retained
    max_cumsum_err = 0.0
    for sl in slices:
        if sl['eligible'] != 'True' or sl['stage'] != 'Survey and flight':
            continue
        tf = float(sl['t'])
        if not (7.37 <= tf < 9.6):
            continue
        cmd = sl['cmd']
        all_town_cmds.add(cmd)
        s0, s1 = sf_span[cmd]
        sf_dur_by_cmd[cmd] = s1 - s0
        a, b = int(sl['lo']), int(sl['hi'])
        rel_mid = ((a + b) / 2.0 - s0) / (s1 - s0)
        if sl['retain'] == 'True':
            if sl['condition'] == 'single':
                used_single_cmds.add(cmd)
                single_rel_mids.append((rel_mid, b - a, float(sl['guard_pct'])))
                # Direct recompute inner samples
                i0 = int(np.searchsorted(t_arr, a + 2750, 'left'))
                j0 = int(np.searchsorted(t_arr, b - 2750, 'right'))
                direct_sum = math.fsum(float(v) for v in p_arr[i0:j0])
                err = abs(direct_sum - float(sl['guard_sum']))
                if err > max_cumsum_err:
                    max_cumsum_err = err
            elif sl['condition'] == 'opposite':
                opp_rel_mids.append((rel_mid, b - a, float(sl['guard_pct'])))

    res['town_sf_single_used_cmds'] = len(used_single_cmds)
    res['town_sf_single_unused_cmds'] = len(all_town_cmds - used_single_cmds)
    res['town_sf_dur_ms_used_single_med'] = st.median([sf_dur_by_cmd[c] / 1e6 for c in used_single_cmds])
    res['town_sf_dur_ms_unused_single_med'] = st.median([sf_dur_by_cmd[c] / 1e6 for c in (all_town_cmds - used_single_cmds)])
    res['town_sf_single_rel_pos_quantiles'] = [
        round(float(np.quantile([x[0] for x in single_rel_mids], q)), 4)
        for q in (0.1, 0.25, 0.5, 0.75, 0.9)
    ]
    res['town_sf_single_first_half_ns_share'] = round(
        sum(x[1] for x in single_rel_mids if x[0] < 0.5) / sum(x[1] for x in single_rel_mids), 4
    )
    res['town_sf_single_last_quarter_ns_share'] = round(
        sum(x[1] for x in single_rel_mids if x[0] >= 0.75) / sum(x[1] for x in single_rel_mids), 4
    )
    res['town_sf_max_cumsum_abs_err'] = max_cumsum_err

    # Check if any eligible frame has encoder in groups[cmd] with logged_ns == 0
    zero_logged_elig = [
        dict(serial=r['serial'], stage=r['stage'], channel=r['channel'])
        for r in parts_csv if r['eligible'] == 'True' and int(r['logged_ns']) == 0
    ]
    res['eligible_zero_logged_parts'] = zero_logged_elig

    # Check preemption around 13,738,126,458 ns
    near_preempt = []
    for x in g:
        a = int(x['start'])
        b = a + int(x['duration'])
        if 13737800000 <= a <= 13739600000:
            is_target = (x['process'] == TARGET_PROC)
            stg = em[x['encoder-id']]['encoder-label'] if (is_target and x['encoder-id'] in em) else 'NON_TARGET'
            near_preempt.append(dict(
                target=is_target, stage=stg, ch=x['channel-name'], lo=a, hi=b, dur=b-a
            ))
    res['preemption_event_timeline'] = near_preempt

    return res


def audit_b1_trace():
    res = {}
    samples = list(csv.DictReader((B1 / 'results/samples.csv').open()))
    res['total_samples'] = len(samples)

    # Check exact integer truncation formula on every sample
    trunc_ok = 0
    containment_ok = 0
    for r in samples:
        a, b, d = int(r['start_ns']), int(r['end_ns']), int(r['duration_ns'])
        plo, phi, pd = int(r['part_lo_ns']), int(r['part_hi_ns']), int(r['part_ns'])
        if plo <= a < b <= phi and b - a == d and phi - plo == pd:
            containment_ok += 1
        p_int = int(Decimal(r['pct_of_kick']) * 10**9)
        if d * 10**11 // pd == p_int:
            trunc_ok += 1
    res['containment_ok'] = containment_ok
    res['trunc_formula_ok'] = trunc_ok

    # Deep dive: WHY are facade_fs (>=1ms) and land_fs (>=1ms) so long?
    # Inspect nesting, overlap, and exact relative position of samples inside Survey and flight Fragment in old & east!
    by_serial_sf = defaultdict(list)
    for r in samples:
        if r['stage'] == 'Survey and flight' and r['channel'] == 'Fragment':
            by_serial_sf[int(r['serial'])].append(r)

    def analyze_enclosure(serial_range, shader_name):
        long_rows = []
        short_rows = []
        for s in serial_range:
            grp = by_serial_sf.get(s, [])
            target = [x for x in grp if x['shader'] == shader_name]
            if not target:
                continue
            x = target[0]
            a, b, d = int(x['start_ns']), int(x['end_ns']), int(x['duration_ns'])
            plo, phi = int(x['part_lo_ns']), int(x['part_hi_ns'])
            others = [y for y in grp if y['shader'] != shader_name]
            nested_names = sorted({y['shader'].split(' (')[0] for y in others if a <= int(y['start_ns']) and int(y['end_ns']) <= b})
            overlap_names = sorted({y['shader'].split(' (')[0] for y in others if int(y['start_ns']) < b and int(y['end_ns']) > a})
            nested_sum = sum(int(y['duration_ns']) for y in others if a <= int(y['start_ns']) and int(y['end_ns']) <= b)
            entry = dict(
                serial=s, t=x['t'], dur_ns=d, part_ns=phi - plo,
                rel_start=round((a - plo) / (phi - plo), 4),
                rel_end=round((b - plo) / (phi - plo), 4),
                nested_count=len(nested_names), nested_shaders=nested_names,
                overlap_count=len(overlap_names), nested_sum_ns=nested_sum
            )
            if d >= 1_000_000:
                long_rows.append(entry)
            else:
                short_rows.append(entry)
        return dict(
            long_n=len(long_rows),
            short_n=len(short_rows),
            long_all_have_nested=all(x['nested_count'] > 0 for x in long_rows),
            long_min_nested_count=min((x['nested_count'] for x in long_rows), default=0),
            long_median_nested_count=st.median([x['nested_count'] for x in long_rows]) if long_rows else 0,
            long_rel_start_med=round(st.median([x['rel_start'] for x in long_rows]), 4) if long_rows else None,
            long_rel_end_med=round(st.median([x['rel_end'] for x in long_rows]), 4) if long_rows else None,
            short_rel_start_med=round(st.median([x['rel_start'] for x in short_rows]), 4) if short_rows else None,
            short_rel_end_med=round(st.median([x['rel_end'] for x in short_rows]), 4) if short_rows else None,
            short_has_nested_n=sum(x['nested_count'] > 0 for x in short_rows),
            examples_long=long_rows[:3],
            examples_short=short_rows[:2],
        )

    res['old_facade_enclosure'] = analyze_enclosure(range(350, 424), 'facade_fs (1)')
    res['east_facade_enclosure'] = analyze_enclosure(range(690, 742), 'facade_fs (1)')
    res['east_land_enclosure'] = analyze_enclosure(range(690, 742), 'land_fs (38)')

    # Check serial 399 vs 401 exact timeline inside Survey and flight Fragment!
    for s in (399, 401):
        grp = sorted(by_serial_sf[s], key=lambda r: int(r['start_ns']))
        plo = int(grp[0]['part_lo_ns'])
        phi = int(grp[0]['part_hi_ns'])
        res[f'serial_{s}_timeline'] = [
            dict(
                shader=r['shader'].split(' (')[0],
                off_start_us=round((int(r['start_ns']) - plo) / 1e3, 2),
                off_end_us=round((int(r['end_ns']) - plo) / 1e3, 2),
                dur_us=round(int(r['duration_ns']) / 1e3, 2),
            )
            for r in grp
        ]
        res[f'serial_{s}_part_ms'] = round((phi - plo) / 1e6, 3)

    # Check whether facade_fs is ONLY absent on 792-844 or also earlier
    missing_all = [
        s for s in range(234, 844) if s != 289
        and not any(r['shader'] == 'facade_fs (1)' for r in by_serial_sf.get(s, []))
    ]
    res['interior_missing_facade_fs_count'] = len(missing_all)
    res['interior_missing_facade_fs_min_max'] = (min(missing_all), max(missing_all)) if missing_all else None

    # Check if B1 report.md discloses device identifiers (generic regex only, never literal IDs)
    import re
    b1_txt = (B1 / 'report.md').read_text()
    res['b1_report_has_model_id_pattern'] = bool(re.search(r'iPhone\d+,\d+', b1_txt))
    res['b1_report_has_gpu_name_pattern'] = bool(re.search(r'Apple A\d+', b1_txt))
    return res


def run_adversarial_unit_tests():
    """Run minimal self-contained CPU unit tests against tools/trace3 modules."""
    sys.path.insert(0, str(T3))
    import reader
    import counter
    import overlap

    tests = {}

    # UT1: reader.py per-node ids reset (regression check for old metalio bug)
    xml_two_nodes = (
        '<?xml version="1.0"?><trace-query-result>'
        '<node><schema name="t"><col><mnemonic>a</mnemonic></col></schema>'
        '<row><string id="1">first</string></row></node>'
        '<node><schema name="t"><col><mnemonic>a</mnemonic></col></schema>'
        '<row><string id="1">second</string></row></node>'
        '</trace-query-result>'
    )
    with tempfile.TemporaryDirectory(dir=str(OUT / 'tmp')) as td:
        p = Path(td) / 'two.xml'
        p.write_text(xml_two_nodes)
        rows = list(reader.collection(p, 't'))
        tests['UT1_reader_per_node_reset_fixed'] = (rows == [{'a': 'first'}, {'a': 'second'}])

        # UT2: reader.py whitespace text bug in resolve()
        xml_ws = (
            '<?xml version="1.0"?><trace-query-result>'
            '<node><schema name="t"><col><mnemonic>process</mnemonic></col></schema>'
            '<row><process id="1" fmt="SkyArcApple (47470)">\n  <pid id="2">47470</pid>\n</process></row>'
            '</node></trace-query-result>'
        )
        p2 = Path(td) / 'ws.xml'
        p2.write_text(xml_ws)
        rows_ws = list(reader.collection(p2, 't'))
        tests['UT2_reader_whitespace_clobbers_fmt'] = (rows_ws[0]['process'] != 'SkyArcApple (47470)')
        tests['UT2_got_repr'] = repr(rows_ws[0]['process'])

        # UT3: counter.py int64 lossless > 2^53 (regression check for old rt_counter float64 bug)
        big_t1 = (1 << 53) + 1
        big_t2 = (1 << 53) + 2751
        xml_big = (
            '<?xml version="1.0"?><trace-query-result><node>'
            '<schema name="gpu-counter-value">'
            '<col><mnemonic>timestamp</mnemonic><engineering-type>event-time</engineering-type></col>'
            '<col><mnemonic>counter-id</mnemonic><engineering-type>uint32</engineering-type></col>'
            '<col><mnemonic>value</mnemonic><engineering-type>fixed-decimal</engineering-type></col>'
            '<col><mnemonic>accelerator-id</mnemonic><engineering-type>uint64</engineering-type></col>'
            '<col><mnemonic>sample-index</mnemonic><engineering-type>uint32</engineering-type></col>'
            '<col><mnemonic>ring-buffer-index</mnemonic><engineering-type>uint32</engineering-type></col>'
            '</schema>'
            f'<row><event-time id="1">{big_t1}</event-time><uint32 id="2">0</uint32><fixed-decimal id="3">50.0</fixed-decimal><uint64 id="4">99</uint64><uint32 id="5">0</uint32><uint32 id="6">0</uint32></row>\n'
            f'<row><event-time id="7">{big_t2}</event-time><uint32 ref="2"/><fixed-decimal id="8">75.0</fixed-decimal><uint64 ref="4"/><uint32 id="9">1</uint32><uint32 ref="6"/></row>\n'
            '</node></trace-query-result>'
        )
        p3 = Path(td) / 'big.xml'
        p3.write_text(xml_big)
        ts, pct, _ = counter.stream(p3, 99)
        tests['UT3_counter_int64_gt_2p53_exact'] = (int(ts[0]) == big_t1 and int(ts[1]) == big_t2)

        # UT4: counter.py uint64 >= 2^63 accelerator-id raises OverflowError (fail-closed)
        big_accel = (1 << 63) + 5
        xml_u64 = xml_big.replace('<uint64 id="4">99</uint64>', f'<uint64 id="4">{big_accel}</uint64>')
        p4 = Path(td) / 'u64.xml'
        p4.write_text(xml_u64)
        try:
            counter.stream(p4, big_accel)
            tests['UT4_counter_u64_highbit_overflow'] = False
        except OverflowError:
            tests['UT4_counter_u64_highbit_overflow'] = True

    # UT5: overlap.CounterRead allows 9.9 us hole inside 1 ms slice under >=99% rule
    # Build ticks every 2750 ns from 0 to 1_100_000, delete 3 ticks (creating a 4*2750 = 11000 ns step -> 8250 ns hole < 1% of 1 ms)
    base_t = np.arange(0, 1_100_000, 2750, dtype=np.int64)
    keep = np.ones(len(base_t), dtype=bool)
    keep[200:203] = False  # 3 missing ticks -> 8250 ns hole
    t_hole = base_t[keep]
    p_hole = np.full(len(t_hole), 50.0, dtype=np.float64)
    cr = overlap.CounterRead(t_hole, p_hole, 2750)
    st_hole = cr.stats(10_000, 1_010_000)  # 1 ms slice
    tests['UT5_overlap_99pct_passes_8250ns_hole'] = bool(st_hole['density_ok'] and st_hole['largest_gap_ns'] == 8250)

    # UT6: overlap.CounterRead short slice (22 us, 0 holes) rejected as lt8, NOT missing
    st_short = cr.stats(10_000, 32_000)  # 22 us, 0 holes
    tests['UT6_overlap_short_0hole_filter'] = dict(
        density_ok=st_short['density_ok'], inner_n=st_short['inner_n'],
        largest_gap_ns=st_short['largest_gap_ns'], filter=st_short['filter']
    )

    # UT7: overlap.py label() before duplicate check (regression check for old join.py bug)
    names = [overlap.label('Render Command 7'), overlap.label('Render Command 8')]
    tests['UT7_overlap_rename_before_dedup_fixed'] = (len(set(names)) < len(names))

    # UT8: overlap.py & counter.py reject python3 -O, reader.py does not
    env = dict(os.environ, TMPDIR=str(OUT / 'tmp'), PYTHONDONTWRITEBYTECODE='1')
    o_checks = {}
    for mod in ('reader', 'counter', 'overlap'):
        cp = subprocess.run(
            ['python3', '-B', '-O', '-c', f'import sys; sys.path.insert(0, "{T3}"); import {mod}'],
            env=env, capture_output=True, text=True
        )
        o_checks[mod] = (cp.returncode != 0)
    tests['UT8_dash_O_rejected'] = o_checks

    return tests


def main():
    report = {}
    report['pins_and_rt2a'], t_arr, p_arr = audit_pins_and_rt2a()
    report['swept2'] = audit_swept2(t_arr, p_arr)
    report['b1_trace'] = audit_b1_trace()
    report['unit_tests'] = run_adversarial_unit_tests()

    out_json = OUT / 'audit_evidence.json'
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
