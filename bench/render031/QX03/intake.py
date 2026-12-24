"""QX03 · strict intake of Q03/QX03 probe runs (O03 F5). Light CPU, read only.

Usage:
  python3 -I -B intake.py [--same-build] [--allow-empty] [--no-nora] [--out NEW_FILE] RUN_DIR...

RUN_DIR is one Nora run directory (D/nora/Capture02-...), holding the probe files.
Every field is checked; a run is ACCEPT only if nothing below fails:
  files       q03_config.txt + q03_timing.csv present, no q03_error.txt; with Nora
              also ok + raw.csv (frames -60..629 unless the timing selects fewer)
  timing      exact Q03 header; no '-' rows (no_encode / skipped); performance and
              negctl arms: every row status ok (variant empty too, unless
              --allow-empty: Q03's encoder without dispatch may give invalid stamps,
              use null); every raw.csv frame has a total row per variant;
              ns_per_tick finite and in (0.5, 2)
  verify      q03_verify.csv rows: inject none -> pass 1, written == valid,
              queued arms queued + overflow == valid, exercised != MISSING;
              forced overflow (cap < 256 or selftest) -> exercised yes at least once
              per queued arm; inject rows -> detected yes and pass 0 on queued arms;
              ALL rows: sig equal and pass 1 (inject none)
  check       qx03_check.csv sentinel rows: neg none -> pass 1; spoil -> detected
              yes (or untested on zero-ray frames) and pass 0, never NO, >= 1 yes
  audit       qx03_audit.csv: neg none -> pass 1; A' -> reordered_orig_batches 0;
              B, C -> order_exercised yes at least once (else the order never
              changed and the arm proves nothing); swap -> detected yes, never NO
  untested    zero-ray frames (valid 0 in verify / check rows) are listed, not passed
  --same-build  all runs share msl_fnv, device, size, run.json exe and route digests
Exit 0 only if every run is accepted.
"""
from pathlib import Path
import csv
import json
import math
import re
import sys

TIMING_HEAD = 'frame,encode,mode,arm,variant,phase,start_tick,end_tick,ticks,ns_per_tick,ms,status'
QUEUED = {"A'", 'B', 'C'}


def rd(p):
    with open(p, newline='') as f:
        return list(csv.DictReader(f))


def config(run):
    cfg = {}
    for line in (run / 'q03_config.txt').read_text().splitlines():
        if '=' in line and not line.startswith(('pso_simd', 'bytes', 'qx03')):
            k, v = line.split('=', 1)
            cfg[k.strip()] = v.strip()
    return cfg


def intake(run, args):
    why, notes, untested = [], [], set()
    if (run / 'q03_error.txt').exists():
        why.append('q03_error.txt present: ' + (run / 'q03_error.txt').read_text().replace('\n', ' | ')[:300])
    for f in ['q03_config.txt', 'q03_timing.csv']:
        if not (run / f).is_file():
            why.append(f'missing {f}')
    if why:
        return why, notes, untested, {}
    cfg = config(run)
    cap = int(cfg.get('cap', '256'))
    mode = cfg.get('mode', '')
    forced = cap < 256 or mode.split(',')[0].split('_')[0] == 'selftest'
    raw_frames = None
    if not args.no_nora:
        if not (run / 'ok').is_file():
            why.append('no Nora ok marker')
        if (run / 'raw.csv').is_file():
            raw_frames = sorted(int(r['frame']) for r in rd(run / 'raw.csv'))
        else:
            why.append('missing raw.csv')

    head = (run / 'q03_timing.csv').read_text().splitlines()[0]
    if head != TIMING_HEAD:
        why.append(f'timing header changed: {head}')
    rows = rd(run / 'q03_timing.csv')
    arms = {r['arm'] for r in rows}
    variants = sorted({r['variant'] for r in rows if r['variant'] != '-'})
    bad = {}
    for r in rows:
        if r['variant'] == '-':
            why.append(f"frame {r['frame']}: {r['status']}")
            continue
        if r['arm'] in ('performance', 'negctl') and r['status'] != 'ok':
            if r['variant'] == 'empty' and args.allow_empty:
                continue
            bad.setdefault((r['variant'], r['phase'], r['status']), []).append(int(r['frame']))
        try:
            npt = float(r['ns_per_tick'])
        except ValueError:
            npt = float('nan')
        if not (math.isfinite(npt) and 0.5 < npt < 2.0):
            why.append(f"frame {r['frame']}: ns_per_tick {r['ns_per_tick']}")
    for (v, ph, stt), fs in sorted(bad.items()):
        why.append(f'{v} {ph}: status {stt} on {len(fs)} frames (first {fs[:5]})')
    if raw_frames is not None:
        sel = {int(r['frame']) for r in rows}
        want = raw_frames if len(sel) >= len(raw_frames) else sorted(sel)
        if len(sel) < len(raw_frames):
            notes.append(f'timing covers {len(sel)} of {len(raw_frames)} raw frames (G02_SELECT?)')
        for v in variants:
            have = {int(r['frame']) for r in rows if r['variant'] == v and r['phase'] == 'total'}
            miss = [f for f in want if f not in have]
            if miss:
                why.append(f'{v}: {len(miss)} frames without total row (first {miss[:5]})')
    why = why[:40] + ([f'... {len(why) - 40} more'] if len(why) > 40 else [])

    if (run / 'q03_verify.csv').is_file():
        vr = rd(run / 'q03_verify.csv')
        seen_ex = {}
        for r in vr:
            f, v = r['frame'], r['variant']
            if v == 'ALL':
                if r['sig0'] != 'equal':
                    why.append(f'frame {f}: ALL signatures differ')
                if r['inject'] == 'none' and r['pass'] != '1':
                    why.append(f'frame {f}: ALL pass {r["pass"]}')
                continue
            if r['valid'] == '0':
                untested.add(int(f))
            if r['inject'] == 'none':
                if r['pass'] != '1':
                    why.append(f'frame {f} {v}: verify pass {r["pass"]}')
                if r['written'] != r['valid']:
                    why.append(f'frame {f} {v}: written {r["written"]} != valid {r["valid"]}')
            elif v in QUEUED and not (r['detected'] == 'yes' and r['pass'] == '0'):
                why.append(f'frame {f} {v}: inject {r["inject"]} detected {r["detected"]} pass {r["pass"]}')
            if v in QUEUED:
                if int(r['queued']) + int(r['overflow']) != int(r['valid']):
                    why.append(f'frame {f} {v}: queued + overflow != valid')
                if r['overflow_exercised'] == 'MISSING':
                    why.append(f'frame {f} {v}: overflow MISSING')
                seen_ex[v] = seen_ex.get(v, False) or r['overflow_exercised'] == 'yes'
        if forced:
            for v, ok in seen_ex.items():
                if not ok:
                    why.append(f'{v}: forced overflow (cap {cap}) never exercised')

    if (run / 'qx03_check.csv').is_file():
        yes = 0
        spoil = False
        for r in rd(run / 'qx03_check.csv'):
            f, v = r['frame'], r['variant']
            if r['valid'] == '0':
                untested.add(int(f))
            if r['kind'] != 'sentinel':
                continue
            if r['neg'] == 'none':
                if r['pass'] != '1':
                    why.append(f'frame {f} {v}: sentinel pass {r["pass"]} (lost {r["lost"]} dist {r["dist_bits"]} id {r["id_other"]} hm {r["hitmiss"]} spur {r["spurious"]})')
            else:
                spoil = True
                if r['detected'] == 'NO' or (r['detected'] == 'yes' and r['pass'] != '0'):
                    why.append(f'frame {f} {v}: spoil detected {r["detected"]} pass {r["pass"]}')
                yes += r['detected'] == 'yes'
        if spoil and yes == 0:
            why.append('spoil negative control never detected')

    if (run / 'qx03_audit.csv').is_file():
        exercised, swap, yes = {}, False, 0
        for r in rd(run / 'qx03_audit.csv'):
            f, v = r['frame'], r['variant']
            if r['neg'] == 'none':
                if r['pass'] != '1':
                    why.append(f'frame {f} {v}: audit pass {r["pass"]} (bad_slot {r["bad_slot"]} bad_ovf {r["bad_overflow"]} mismatch {r["count_mismatch_batches"]})')
            else:
                swap = True
                if r['detected'] == 'NO':
                    why.append(f'frame {f} {v}: swap not detected')
                yes += r['detected'] == 'yes'
            if v == "A'" and r['reordered_orig_batches'] != '0':
                why.append(f'frame {f} A\': reordered vs original order')
            if v in ('B', 'C'):
                exercised[v] = exercised.get(v, False) or r['order_exercised'] == 'yes'
        for v, ok in exercised.items():
            if not ok:
                why.append(f'{v}: order never differs from the previous rung (B vs A\' / C vs B)')
        if swap and yes == 0:
            why.append('swap negative control never detected')

    if 'performance' in arms and any(v == 'empty' for v in variants):
        notes.append('empty control present: prefer null (valid stamps)')
    meta = {'msl_fnv': cfg.get('msl_bytes', '') + ':' + next((l.split('msl_fnv=')[1] for l in (run / 'q03_config.txt').read_text().splitlines() if 'msl_fnv=' in l), ''),
            'device': cfg.get('device'), 'size': cfg.get('size'), 'mode': mode, 'arms': sorted(arms), 'variants': variants}
    if (run / 'run.json').is_file():
        j = json.loads((run / 'run.json').read_text())
        meta.update(exe=j.get('exe'), route=j.get('route'))
    return why, notes, untested, meta


def main():
    argv = sys.argv[1:]

    class A:
        same_build = '--same-build' in argv
        allow_empty = '--allow-empty' in argv
        no_nora = '--no-nora' in argv
    out = None
    if '--out' in argv:
        out = Path(argv[argv.index('--out') + 1])
    runs = [Path(a) for i, a in enumerate(argv) if not a.startswith('--') and (i == 0 or argv[i - 1] != '--out')]
    if not runs:
        print(__doc__)
        return 2
    lines, rejected, metas = [], 0, {}
    for run in runs:
        why, notes, untested, meta = intake(run, A)
        metas[run] = meta
        state = 'REJECT' if why else 'ACCEPT'
        rejected += bool(why)
        lines.append(f'{state} {run.name} mode={meta.get("mode")} arms={meta.get("arms")} variants={meta.get("variants")}')
        lines += [f'   - {w}' for w in why]
        lines += [f'   note: {n}' for n in notes]
        if untested:
            u = sorted(untested)
            lines.append(f'   untested (zero-ray) frames: {len(u)} [{u[0]}..{u[-1]}]')
    if A.same_build and len(runs) > 1:
        for key in ['msl_fnv', 'device', 'size', 'exe', 'route']:
            vals = {str(m.get(key)) for m in metas.values()}
            if len(vals) > 1:
                rejected += 1
                lines.append(f'REJECT same-build: {key} differs {sorted(vals)}')
    lines.append(f'{len(runs) - min(rejected, len(runs))} accepted / {len(runs)} runs; rejected={rejected}')
    text = '\n'.join(lines) + '\n'
    print(text, end='')
    if out:
        with open(out, 'x') as f:
            f.write(text)
    return 1 if rejected else 0


if __name__ == '__main__':
    sys.exit(main())
