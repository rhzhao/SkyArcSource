#!/usr/bin/env python3
"""Duo 228 E2 offline audit. One JSON line per absolute .../data argument.

No project imports, output files, or device calls. A false ok means reject this
take. A true ok only means the measurements passed these local checks. Compare
the emitted library SHA to the frozen candidate before interpreting new arms.
"""
import csv
import io
import json
import re
import statistics
import sys
import zlib
from bisect import bisect_right
from pathlib import Path
from typing import NamedTuple

HZ = 100_000_000
MS = HZ // 1000
LIBS = ('apple', 'hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
BASE = (
    '37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
    '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    '390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
    '89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
    '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
)
F227 = {
    2: 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    3: '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
}
CSV_NAMES = ('flight.csv', 'nora.csv', 'route218.csv')
# Midpoints of the five Nora markers at frame indices 150,264,429,504,549.
MARKERS = (6900 * MS, 11550 * MS, 15550 * MS, 17550 * MS)


def check(condition, why):
    if not condition:
        raise ValueError(why)


def unique(pairs):
    d = dict(pairs)
    check(len(d) == len(pairs), 'duplicate JSON field')
    return d


def read(path):
    check(path.is_absolute() and path.is_dir(), 'expected absolute data directory')

    def get(name):
        f = path / name
        check(f.is_file() and not f.is_symlink(), 'missing or linked ' + name)
        return f.read_bytes()

    meta = json.loads(get('nora219.json'), object_pairs_hook=unique)
    check(meta['mode'] == 'nora', 'not a continuous Nora flight')
    streams = []
    for name in CSV_NAMES:
        raw = get(name)
        check(f'{zlib.crc32(raw):08x}' == meta['files_crc32'][name], 'CRC ' + name)
        parser = csv.DictReader(io.StringIO(raw.decode('utf-8'), newline=''), strict=True)
        keys = parser.fieldnames
        check(keys and len(set(keys)) == len(keys), 'bad header ' + name)
        stream = list(parser)
        check(len(stream) == meta['rows'] > 0, 'length mismatch ' + name)
        check(all(None not in r and None not in r.values() for r in stream), 'bad row ' + name)
        streams.append(stream)
    return meta, streams


def tick(value):
    # Parse the fixed-point CSV clock directly, without float cancellation.
    check(re.fullmatch(r'-?[0-9]{1,12}(?:\.[0-9]{1,8})?', value), 'clock ' + repr(value))
    sec, _, frac = value.lstrip('-').partition('.')
    n = int(sec) * HZ + int(frac.ljust(8, '0'))
    return -n if value.startswith('-') else n


def generation(lab):
    # Host lab218.rs v2 generation record. Empty unloaded placeholders count.
    fields = [lab['requested'], lab['actual']]
    for name in LIBS:
        fields.extend(lab['libs'][name][k] for k in ('origin', 'sha256', 'note'))
    fields.extend([lab['resources'], lab['content']])
    value = 0xcbf29ce484222325
    for b in b''.join(s.encode('utf-8') + b'\xff' for s in fields):
        value = ((value ^ b) * 0x100000001b3) % (1 << 64)
    return f'{value:016x}'


def identity(m, out):
    lab, period = m['lab'], m['period']
    arm, actual = lab['requested'], lab['actual']
    out.update(run=m['run'], build=m['build'], model=m['model'], period=period,
               requested=arm, actual=actual, partial=lab['partial'])
    check(m['schema'] == lab['schema'] == 1 and m['selectors'] == 1, 'selector/schema')
    check(re.fullmatch('[0-9]+', str(m['build'])) and int(m['build']) >= 225, 'build')
    check(m['model'] == 'iPhone19,4' and m['gpu'] == 'Apple A20 Pro GPU', 'Duo identity')
    check(m['mode'] == 'nora' and m['quality'] == 1 and period in (0, 1), 'mode/quality/period')
    check(m['interrupted'] is False and m['recovery'] is False and m['end_low_power'] == 0,
          'interruption, recovery or low power')
    check(re.fullmatch('[A-Za-z0-9_-]+', arm) and not arm.upper().startswith('S07'), 'arm')
    caps = lab['rt'].split()
    check(all(k + '=true' in caps for k in ('apple9', 'rt', 'rt_render', 'requested', 'active')),
          'hardware RT inactive')
    check(lab['content'] == '9000037dfb342b05' and lab['resources'] == 'b7223c8befd5f07a',
          'scene differs from frozen Nora')
    check(lab['post'] == '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9',
          'post changed')
    selected = 2 + period
    libs = lab['libs']
    check(set(libs) == set(LIBS), 'library inventory')
    missing = []
    for idx, name in enumerate(LIBS):
        item = libs[name]
        origin, sha, note = item['origin'], item['sha256'], item['note']
        check(item['id'] == idx and item['error'] == '' and type(item['loaded']) is bool,
              'library status ' + name)
        if not item['loaded']:
            check(idx not in (0, selected) and (origin, sha, note) == ('-', '', ''),
                  'unexpected unloaded ' + name)
            continue
        check(re.fullmatch('[0-9a-f]{64}', sha), 'library digest ' + name)
        if note:
            check(arm != 'A' and idx not in (0, selected) and note == 'missing' and origin == 'A',
                  'fallback ' + name)
            missing.append(name)
        else:
            check(origin == ('A' if idx == 0 else arm), 'origin ' + name)
        if origin == 'A':
            check(sha == BASE[idx], 'A source ' + name)
    check(actual == arm + ('*' if missing else '') and lab['partial'] == ('missing' if missing else ''),
          'requested/actual/partial mismatch')
    check(lab['seal_version'] == 2 and lab['seal'] == generation(lab), 'generation mismatch')
    name = LIBS[selected]
    sha = libs[name]['sha256']
    pin = 'A' if arm == 'A' else 'external_required'
    if arm == 'F' and str(m['build']) == '225':
        check(sha == F227[selected], 'F227 source')
        pin = 'F227'
    if arm != 'A':
        check(sha != BASE[selected], 'selected candidate is unchanged A')
    out.update(lib=name, origin=arm, sha=sha, pin=pin, seal=lab['seal'])
    if missing:
        out['fallback_elsewhere'] = missing
    return dict(arm=arm, requested=arm, actual=actual, library_origin=arm,
                library=str(selected), library_sha256=sha, resources=lab['resources'])


class Frame(NamedTuple):
    serial: int
    t: int
    show: int
    gpu: int


def frames(m, streams, route, out):
    heat, power = {m['end_thermal']}, {m['end_battery_state']}
    check(all(type(x) is int and 0 <= x <= 3 for x in (m['end_thermal'], m['end_battery_state'])),
          'end sensors')
    result = []
    submitted = started = shown = lead_zero = skipped = 0
    maximum_step = 0
    settings = dict(period=str(m['period']), quality='1', city='1', rt='1', fx='1',
                    w='1536', h='1081', out_w='2853', out_h='2007', status='4',
                    low_power='0', interrupted='0', weather='0', mist_test='0', full_mirror='0')
    for i, (x, n, r) in enumerate(zip(*streams), 1):
        pos = f' at serial {i}'
        check(n['serial'] == r['serial'] == str(i) and x['id'] == n['id'] and x['t'] == n['t'],
              'serial/trace mismatch' + pos)
        check(n['aircraft'] == 'Arc07' and n['shot'] == '0', 'aircraft/capture' + pos)
        check(all(r[k] == v for k, v in route.items()), 'route arm/library/resources' + pos)
        check(all(x[k] == v for k, v in settings.items()), 'frame config/status' + pos)
        check((n['uploads'], n['charged_bytes'], n['planar']) == (r['uploads'], r['charged'], r['planar'])
              and r['hidden_sea'] == '0' and r['planar'] in ('0', '1'), 'route counters' + pos)
        t, p = tick(x['t']), tick(x['present_s'])
        sub, gs, ge = tick(n['submit_s']), tick(x['gpu_start_s']), tick(x['gpu_end_s'])
        # Recorded t has 10 us precision. Allow the host's ±7 us tolerance at labels.
        labels = {f'{1 + bisect_right(MARKERS, t+d):02d}' for d in (-700, 700)}
        check(x['id'] in labels and x['scene'].startswith('Nora-' + x['id'] + ' '),
              'marker' + pos)
        if result:
            step = t - result[-1].t
            check(0 < step <= HZ, 'route gap or nonmonotone' + pos)
            maximum_step = max(step, maximum_step)
        check(submitted < sub <= gs < ge and started < gs, 'submit/GPU order' + pos)
        submitted, started = sub, gs
        check(n['present_seen'] == '1' and n['displayed'] == str(int(p > 0)), 'callback' + pos)
        if p == 0 and shown == 0 and t < 0:
            lead_zero += 1
        else:
            check(p > shown and p >= ge, 'presentation gap/order' + pos)
            shown = p
        check(x['thermal'] in ('0','1','2','3') and n['battery_state'] in ('0','1','2','3'),
              'invalid sensor' + pos)
        heat.add(int(x['thermal']))
        power.add(int(n['battery_state']))
        check(int(x['skips']) >= 0, 'negative skips' + pos)
        if t >= 0:
            skipped += int(x['skips'])
        result.append(Frame(i, t, p, ge - gs))
    check(result[0].t == -2 * HZ and 20800 * MS <= result[-1].t < 21 * HZ, 'route endpoints')
    formal = [f for f in result if f.t >= 0]
    check(formal and formal[0].t <= 200 * MS, 'formal entry missing')
    out.update(aircraft='Arc07', rows=len(result), pre=len(result)-len(formal), pre_zero=lead_zero,
               heat=sorted(heat), battery=sorted(power), skips=skipped, max_t_gap_ms=maximum_step / MS)
    issues = []
    if len(heat) != 1 or max(heat) >= 2:
        issues.append('thermal change or state >=2')
    if len(power) != 1 or 0 in power:
        issues.append('power changed or unknown')
    if out['partial']:
        issues.append('partial arm')
    out['exclude'] = issues
    return formal


def window(rows, cut):
    # Filter route endpoints before differencing. Never split at Nora labels.
    part = [r for r in rows if cut * MS <= r.t < 21 * HZ]
    stamps = [r.show for r in part]
    check(len(part) >= 3 and stamps[-1] - stamps[0] >= HZ, 'short window')
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    check(min(gaps) > 0, 'presentation order')
    q = statistics.quantiles(gaps, n=100, method='inclusive')
    # A count in (s,s+1s] can decrease only when s reaches a presentation.
    # Consider every such left edge with a full observed second of coverage.
    starts = bisect_right(stamps, stamps[-1] - HZ)
    count, first = min((bisect_right(stamps, stamps[i] + HZ) - i - 1, i) for i in range(starts))
    return dict(cut_ms=cut, frames=len(part), fps=round(len(gaps)*HZ/(stamps[-1]-stamps[0]), 9),
                p95_ms=round(q[94]/MS, 7), p99_ms=round(q[98]/MS, 7), worst=count,
                first_min_serial=part[first].serial, longest_ms=max(gaps)/MS)


def audit(path, out):
    m, streams = read(path)
    route = identity(m, out)
    rows = frames(m, streams, route, out)
    town = [r for r in rows if 7370 * MS <= r.t < 9600 * MS]
    check(len(town) >= 3, 'insufficient old town')
    out.update(town_n=len(town), town_gpu_ms=statistics.median(r.gpu for r in town)/MS,
               town_fps=round((len(town)-1)*HZ/(town[-1].show-town[0].show), 9),
               cuts=[window(rows, cut) for cut in (0, 500, 1000, 2000)])
    out['ok'] = not out['exclude']


def main(args):
    if not args:
        print('usage: python3 independent.py /absolute/path/to/data [...]', file=sys.stderr)
        return 2
    fail = False
    for arg in args:
        out = dict(data=arg, ok=False)
        try:
            audit(Path(arg), out)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error, OverflowError, RecursionError) as error:
            out['error'] = str(error)
        print(json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(',', ':')), flush=True)
        fail |= not out['ok']
    return int(fail)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
