#!/usr/bin/env python3
"""Compare independent post-step traces. Only Python's standard library is used."""
import argparse
import csv
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = struct.Struct("<8sIIII")
STEP = struct.Struct("<I96d")
WIDTH = 96
HZ = 120
# Aggregate limits follow SkyArcWeb 0.7.4 tests/parity.mjs.
DERIVED = [('position_m', 'm', 0.2), ('velocity_mps', 'm/s', 0.08),
           ('rate_radps', 'rad/s', 0.01), ('attitude_deg', 'deg', 0.08)]
DISCRETE = (27, 31, 32, 33, 59, 60, 63, 88, 89, 95)


def require(cond, message):
    if not cond:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    data = path.read_bytes()
    require(sha(data) == expected, f'{path}: SHA-256 mismatch')
    return data


def read_specs():
    with (ROOT / 'fixtures/channels.csv').open() as f:
        rows = list(csv.DictReader(f))
    require([int(r['index']) for r in rows] == list(range(WIDTH)), 'channel order')
    specs = [(r['key'], r['unit'], float(r['abs_limit'])) for r in rows]
    require(len(set(r[0] for r in specs)) == WIDTH, 'duplicate channel')
    require(all(math.isfinite(t) and t >= 0 for _, _, t in specs), 'invalid tolerance')
    require(all(specs[j][2] == 0 for j in DISCRETE), 'events must match exactly')
    return specs + DERIVED


def trace(data, count, route, tag):
    require(len(data) == HEADER.size + STEP.size * count, f'{tag}: wrong length')
    require(HEADER.unpack_from(data) == (b'SKY08R01', HZ, WIDTH, count, route),
            f'{tag}: incompatible header')
    for tick, record in enumerate(STEP.iter_unpack(memoryview(data)[HEADER.size:]), 1):
        require(tick == record[0], f'{tag}: tick {tick} out of order')
        row = record[1:]
        require(all(map(math.isfinite, row)), f'{tag}: NaN or infinity at tick {tick}')
        require(0.999 <= math.hypot(*row[9:13]) <= 1.001, f'{tag}: quaternion at {tick}')
        require(all(row[i] in (0, 1) for i in DISCRETE[:-1]), f'{tag}: flag at {tick}')
        require(row[95] in range(6), f'{tag}: terminal code at {tick}')
        yield row


def differences(web, native):
    """Use shortest signed-angle differences and the same hemisphere for q and -q."""
    a, b = web[9:13], native[9:13]
    sign = -1 if sum(x*y for x, y in zip(a, b)) < 0 else 1
    norm_a, norm_b = math.hypot(*a), math.hypot(*b)
    u = [x/norm_a for x in a]
    v = [sign*y/norm_b for y in b]
    attitude = math.degrees(4 * math.atan2(math.dist(u, v),
                            math.hypot(*(x+y for x, y in zip(u, v)))))
    err = [abs(w-n) for w, n in zip(web, native)]
    if sign < 0:
        err[9:13] = [abs(x+y) for x, y in zip(a, b)]
    for i in (84, 85, 86):
        err[i] = abs(math.remainder(web[i]-native[i], math.tau))
    err += [math.hypot(*err[i:i+3]) for i in (0, 3, 6)]
    err.append(attitude)
    return err


def summarize(name, web, native, count, route, specs, writer=None):
    ref = trace(web, count, route, name + '/web')
    new = trace(native, count, route, name + '/rust')
    maxima = [-1.0] * len(specs)
    first = [None] * len(specs)
    first_over = [None] * len(specs)
    peak = [None] * len(specs)
    squares = [0.0] * len(specs)
    violation_steps = 0
    low, high, height_tick, spray_steps = math.inf, -math.inf, None, 0
    highest_bank = 0
    if writer:
        writer.writerow(['tick', 't_s', 'web_y', 'rust_y', 'web_speed', 'rust_speed',
                         'web_bank_deg', 'rust_bank_deg', 'web_g', 'rust_g',
                         'web_left', 'rust_left', 'web_right', 'rust_right',
                         'web_wheels', 'rust_wheels', 'web_end', 'rust_end',
                         *[r[0] for r in DERIVED], 'changed_fields', 'failed_fields'])
    for tick, (w, n) in enumerate(zip(ref, new), 1):
        errors = differences(w, n)
        failed = []
        for j, err in enumerate(errors):
            if err > maxima[j]:
                maxima[j] = err
                peak[j] = (tick, w[j], n[j]) if j < WIDTH else (tick, None, None)
            if err == 0:
                continue
            if not math.isfinite(err):
                raise ValueError(f'{name}: overflow at {tick}')
            if first[j] is None:
                first[j] = tick
            squares[j] += err*err
            if err >= specs[j][2]:
                failed.append(specs[j][0])
                if first_over[j] is None:
                    first_over[j] = tick
        violation_steps += bool(failed)
        if n[1] < low:
            low, height_tick = n[1], tick
        high = max(high, n[1])
        highest_bank = max(highest_bank, abs(math.degrees(n[84])))
        spray_steps += n[90] > 0
        if writer:
            writer.writerow([tick, round(tick/HZ, 8), w[1], n[1], w[82], n[82],
                             math.degrees(w[84]), math.degrees(n[84]), w[17], n[17],
                             w[91], n[91], w[92], n[92], int(w[27]), int(n[27]),
                             int(w[95]), int(n[95]), *errors[WIDTH:],
                             sum(e != 0 for e in errors[:WIDTH]), '|'.join(failed)])
    fields = []
    for j, (key, unit, limit) in enumerate(specs):
        at, web_value, native_value = peak[j]
        fields.append(dict(case=name, index=j, key=key, unit=unit, limit=limit,
                           max_abs=maxima[j], rms=math.sqrt(squares[j]/count),
                           first_delta=first[j], first_over=first_over[j],
                           peak_tick=at if maxima[j] > 0 else None,
                           web_at_peak=web_value if maxima[j] > 0 else None,
                           rust_at_peak=native_value if maxima[j] > 0 else None))
    def earliest(cells):
        return min((v for v in cells if v is not None), default=None)
    return dict(name=name, route=route, frames=count, passed=violation_steps == 0,
                first_delta=earliest(first[:WIDTH]), first_core_delta=earliest(first[:76]),
                first_position_delta=first[96], first_over=earliest(first_over),
                failed_steps=violation_steps, min_y=low, min_y_tick=height_tick,
                max_y=high, max_bank_deg=highest_bank, spray_steps=spray_steps,
                web_end=int(w[95]), rust_end=int(n[95]), fields=fields,
                web_sha256=sha(web), rust_sha256=sha(native))


def inputs_and_reference(out):
    root = ROOT / 'fixtures'
    manifest = json.loads((root / 'web/manifest.json').read_bytes())
    capture = json.loads((root / 'web/capture.json').read_bytes())
    require(manifest['web'] == '0.7.4' and manifest['source'] == 'Chrome', 'wrong baseline')
    cases = manifest['cases']
    names = [c['name'] for c in cases]
    for folder, ext in [(root/'inputs', 'csv'), (root/'web', 'bin'), (out, 'bin')]:
        require(sorted(f.stem for f in folder.glob('*.'+ext)) == names, f'{folder}: case list')
    require([(c['name'], c['sha256']) for c in cases] ==
            [(c['name'], c['web']) for c in capture['audit']], 'browser provenance mismatch')
    for key, digest in manifest['world'].items():
        checked(root / 'world' / key, digest)
    for line in (ROOT / 'vendor/SHA256SUMS').read_text().splitlines():
        digest, file = line.split()
        checked(ROOT / file, digest)
        key = file.replace('vendor/agy/', 'core/').replace('vendor/web-simd/', 'core/portable/')
        require(manifest['files'][key] == digest, f'core differs from web: {file}')
    for case in cases:
        name, count = case['name'], case['frames']
        csv_data = checked(root/'inputs'/(name+'.csv'), case['input'])
        version, route, steps, *_ = csv_data.decode().splitlines()[0].split(',')
        require(version == 'skyarc-1' and int(steps) == count and count > 0, name + ': duration')
        web = checked(root/'web'/(name+'.bin'), case['sha256'])
        native = (out/(name+'.bin')).read_bytes()
        yield name, web, native, count, int(route)


def run(out, dest, dashboard=True):
    specs = read_specs()
    (dest/'steps').mkdir(parents=True, exist_ok=True)
    reports, traces = [], {}
    for name, web, native, count, route in inputs_and_reference(out):
        with (dest/'steps'/(name+'.csv')).open('w', newline='') as f:
            r = summarize(name, web, native, count, route, specs, csv.writer(f))
        reports.append(r)
        traces[name] = (web, native)
        stats = r['fields']
        print(f"{'PASS' if r['passed'] else 'FAIL'} {name:14} {count:4} "
              f"pos={stats[96]['max_abs']:.7g} m  angle={stats[99]['max_abs']:.7g} deg  "
              f"first={r['first_delta'] or '-'}  over={r['first_over'] or '-'}")
        for field in stats:
            if field['first_over']:
                print(f"  {field['key']} at {field['first_over']}, max {field['max_abs']:.6g}")
    require(len(reports) > 0, 'empty suite')
    with (dest/'fields.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(reports[0]['fields'][0]))
        writer.writeheader()
        for r in reports:
            writer.writerows(r['fields'])
    total = sum(c['frames'] for c in reports)
    passed = sum(c['passed'] for c in reports)
    data = dict(version='0.8.0', baseline='SkyArcWeb 0.7.4', hz=HZ, width=WIDTH, total=total,
                passed=passed, cases=reports)
    (dest/'summary.json').write_text(json.dumps(data, allow_nan=False, indent=1)+'\n')
    if dashboard:
        from dashboard import build
        build(data, traces, dest/'index.html')
    print(f"{passed}/{len(reports)} scenarios. {total:,} ticks. {total*WIDTH:,} field comparisons.")
    return passed == len(reports)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, default=ROOT/'out')
    p.add_argument('--reports', type=Path, default=ROOT/'reports')
    p.add_argument('--no-dashboard', action='store_true')
    args = p.parse_args()
    try:
        sys.exit(0 if run(args.out, args.reports, not args.no_dashboard) else 1)
    except (ValueError, OSError, KeyError, struct.error) as e:
        sys.exit(f'Comparison failed: {e}')
