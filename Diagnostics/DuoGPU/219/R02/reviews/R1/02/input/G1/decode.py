"""Read unscaled little-endian RG32Float GP219 sidecars, without a GPU or packages."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
import struct
import sys
import zlib
from collections import Counter
from functools import lru_cache

GROUPS = {
    'curtain': (32, 37, 63), 'window_wall': (1, 2, 4, 5), 'soft_sky_49': (49,),
    'window_3': (3,), 'kovik_59': (59,), 'procedural': (100,), 'terminal': (108,),
    'still_lake': (7,), 'district_river': (31,), 'sea': (118,),
    'flowing_inland': (119,), 'cascade': (120,), 'other': (0,),
}
CODES = {code: group for group, codes in GROUPS.items() for code in codes}
EVENTS = {
    8:'outer_sky', 9:'facade_glass', 10:'emitted', 11:'city_issued',
    12:'city_first_hit', 13:'rechecked', 14:'changed_id', 15:'valid_surface',
    16:'accepted_city', 17:'terrain_issued', 18:'aircraft_hit',
    21:'coated', 22:'mask_gt_025', 23:'night_path',
}
WIN = ('miss', 'aircraft', 'city', 'terrain')
COUNTS = (
    'visible', *EVENTS.values(), 'sky_only_49', 'nested_sky', 'no_ray',
    'recheck_candidates_lower_bound', 'rechecks_ge_15', 'city_displaced',
    'aircraft_displaced', 'winner_miss', 'winner_aircraft', 'winner_city',
    'winner_terrain', 'positive', 'zero_on_ray', 'weight_sum',
    'weight_aircraft', 'weight_city', 'weight_terrain',
)
SHOTS = (150, 264, 429, 504, 549)
SIZES = {1:(1536,1081), 2:(2853,2007)}


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


@lru_cache(maxsize=4096)
def classify(bits):
    tag = bits & 255
    check(bits >> 28 == 13 and tag in CODES, f'bad GP cookie or receiver {bits:#010x}')
    b = {name: (bits >> n) & 1 for n, name in EVENTS.items()}
    emit, issued, first, narrow, changed, valid, accepted, relief, aircraft = (
        b[k] for k in ('emitted', 'city_issued', 'city_first_hit', 'rechecked', 'changed_id',
                       'valid_surface', 'accepted_city', 'terrain_issued', 'aircraft_hit'))
    win = (bits >> 19) & 3
    count = (bits >> 24) & 15
    ok = (first == narrow and changed <= narrow <= issued <= emit
          and accepted <= valid <= first and relief <= emit and aircraft <= emit
          and (not count or narrow) and (not changed or count)
          and (win == 3 and relief or win == (2 if accepted else 1 if aircraft else 0))
          and (not emit or tag != 0)
          and (tag not in (0, 3, 49) or not emit)
          and (tag in (1,2,3,4,5) or not (b['coated'] or b['mask_gt_025'])))
    if b['night_path']:
        ok &= not (b['facade_glass'] or b['outer_sky'] or relief or aircraft)
        ok &= not emit or tag in (7,31,119,120)
    else:
        if tag in (32,37,63,59,108):
            ok &= bool(b['facade_glass'])
        elif tag in (1,2,3,4,5):
            ok &= bool(b['outer_sky'])
            ok &= not b['facade_glass'] or (not b['coated'] and b['mask_gt_025'] and tag != 3)
            ok &= not emit or bool(b['facade_glass'])
        elif tag == 49:
            ok &= bool(b['outer_sky']) and not b['facade_glass']
        else:
            ok &= not b['facade_glass']
        if tag not in (7,31,118,119,120):
            ok &= issued == emit
    if tag == 0:
        ok &= (bits & ~((1<<23) | 0xd0000000)) == 0
    check(ok, f'inconsistent GP event chain {bits:#010x}')
    b.update(visible=1, no_ray=1-emit, sky_only_49=int(tag == 49 and b['outer_sky']),
             nested_sky=b['outer_sky'] & b['facade_glass'],
             recheck_candidates_lower_bound=count, rechecks_ge_15=int(count == 15),
             city_displaced=int(accepted and win != 2), aircraft_displaced=int(aircraft and win != 1))
    if emit:
        b['winner_' + WIN[win]] = 1
    return tag, win, b


def summarize(stream, width, height):
    histogram = Counter()
    crc = 0
    positive, weights = Counter(), Counter()
    for y in range(height):
        row = stream.read(width * 8)
        check(len(row) == width * 8, f'truncated GP row {y}')
        crc = zlib.crc32(row,crc)
        for x, (bits, weight) in enumerate(struct.iter_unpack('<If', row)):
            histogram[bits] += 1
            if weight != 0:
                if not (0 < weight <= 1 and ((bits >> 19) & 3)):
                    raise ValueError(f'bad effective weight {weight} at {x},{y} bits={bits:#x}')
                positive[bits] += 1
                weights[bits] += weight
    check(stream.read(4) == struct.pack('<I',crc), 'missing trailer or corrupt GP payload')
    check(not stream.read(1), 'extra bytes after GP image')
    totals = {code:Counter() for code in CODES}
    for bits, n in histogram.items():
        tag, win, b = classify(bits)
        c = totals[tag]
        for k, v in b.items():
            c[k] += v * n
        c['positive'] += positive[bits]
        c['zero_on_ray'] += b['emitted'] * n - positive[bits]
        c['weight_sum'] += weights[bits]
        if win:
            c['weight_' + WIN[win]] += weights[bits]
    check(sum(c['visible'] for c in totals.values()) == width * height, 'missing receiver')
    return totals


def rows(totals):
    for group, codes in GROUPS.items():
        counts = [(tag, totals[tag]) for tag in codes]
        if len(codes) > 1:
            counts.insert(0, ('all', sum((totals[tag] for tag in codes), Counter())))
        for code, c in counts:
            check(c['emitted'] == sum(c['winner_' + w] for w in WIN), 'winner mismatch')
            yield {'group':group, 'code':code, **{name:c[name] for name in COUNTS},
                   'weight_per_ray': c['weight_sum']/c['emitted'] if c['emitted'] else '',
                   'weight_per_visible': c['weight_sum']/c['visible'] if c['visible'] else ''}


@lru_cache(maxsize=16)
def read_csv(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def parse_header(line):
    fields = line.decode('ascii').split()
    check(len(fields) == 13 and fields[0] == 'GP219v1', 'wrong GP schema')
    _, w,h,serial,i,p,t,lib,sha,resource,nora,cold,run = fields
    check(nora in ('0','1') and cold in ('0','1') and not (int(cold) and int(nora)), 'bad GP mode')
    check(re.fullmatch('[A-Za-z0-9-]{1,48}',run) and re.fullmatch('[0-9a-f]{16}',resource), 'bad GP stamp')
    check((int(w),int(h)) in SIZES.values() and int(serial)>0 and 0 <= int(p) < 4, 'bad GP shape or ID')
    check(lib in ('1','2','3','4') and math.isfinite(float(t)), 'bad GP library or time')
    hashes = json.loads(Path(__file__).with_name('fingerprints.json').read_text())
    check(sha == hashes[lib]['on'], 'not the expected GP on library')
    return dict(run=run, serial=int(serial), shot=int(i), period=int(p), t=t, w=int(w), h=int(h),
                library=lib, library_sha256=sha, resources=resource, nora=int(nora), cold=int(cold))


def validate(path, meta):
    serial, shot, period, clock = (meta[k] for k in ('serial','shot','period','t'))
    extra = path.parent.name == 'GP-East'
    cold = bool(meta['cold'])
    check((path.parent.name == 'warmup') == cold, 'warmup directory mismatch')
    base = path.parent.parent if cold or extra else path.parent
    folder = base if extra else path.parent
    flight, route = read_csv(folder/'flight.csv'), read_csv(base/'route218.csv')
    check(0 < serial <= min(len(flight),len(route)), 'missing frame')
    check(all(x['interrupted']=='0' and x['status']=='4' and x['rt']=='1' for x in flight),
          'invalid command or interrupted run')
    row, arm = flight[serial-1], route[serial-1]
    check(cold or len(flight) == len(route), 'partial flight')
    check(int(row['id']) == shot and int(row['period']) == period and row['t'] == clock,
          'frame stamp mismatch')
    check(row['status']=='4' and row['rt']=='1' and all(row[k]=='0' for k in
          ('interrupted','low_power','mist_test','full_mirror','weather')), 'failed frame or override')
    q = int(row['quality'])
    check((meta['w'],meta['h']) == SIZES[q] == (int(row['w']),int(row['h'])) and
          (row['out_w'],row['out_h'],row['fx']) == ('2853','2007',str(int(q==1))), 'wrong quality or size')
    if period in (0,1):
        check(int(meta['library']) == (1 if q == 2 else 2 + period), 'unexpected specialization')
    check(int(arm['serial']) == serial and all(arm[k] == 'GP' for k in ('requested','actual','arm','library_origin'))
          and all(arm[k] == meta[k] for k in ('library','library_sha256','resources')), 'stale route, arm or resource')
    if meta['nora']:
        trace = read_csv(base/'nora.csv')
        check(len(trace) == len(flight) == 690 and 1 <= shot <= 5, 'incomplete Nora run')
        trace = trace[serial-1]
        check(int(trace['serial']) == serial and trace['t'] == clock and int(trace['id']) == shot
              and trace['aircraft'] == 'Arc07' and int(trace['shot']) == int(not extra)
              and abs(float(clock)-(serial-61)/30.) < .00001, 'wrong Nora snapshot')
        if extra:
            check(550 <= serial < 580 and serial != 565 and shot == 4, 'not an east window pose')
            stem = f'frame-{serial:04}'
        else:
            check(serial == 61 + SHOTS[shot-1], 'wrong Nora capture')
            stem = f'Nora-{shot:02}'
        app = json.loads((base/'nora219.json').read_text())
        check(app['run'] == meta['run'] and app['mode'] == 'nora-photos'
              and app['lab']['resources'] == meta['resources']
              and app['lab']['actual'] == 'GP', 'wrong Nora run')
    else:
        check(not extra and 1 <= shot <= 56 and (shot-1)//14 == period and row['streaming']=='0',
              'wrong survey or unsettled scene')
        stem = f'{shot:02}'
    check(stem == path.stem, 'filename mismatch')
    if not extra:
        with path.with_suffix('.png').open('rb') as f:
            prefix = f.read(24)
        check(prefix[:8] == b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',prefix[16:]) == SIZES[2],
              'missing or wrong full-size capture')
    run_file = base.parent/'run.json'
    if run_file.is_file():
        check(json.loads(run_file.read_text())['run'] == meta['run'], 'run label mismatch')
    log = base.parent/'launch.log'
    if log.is_file():
        check('Duo219 stale' not in log.read_text(errors='replace'), 'stale result logged')
    return dict(meta, quality=q, planar=arm['planar'], streaming=row['streaming'])


def decode(path):
    with path.open('rb') as f:
        meta = validate(path, parse_header(f.readline(512)))
        totals = summarize(f, meta['w'], meta['h'])
    return meta, totals


def select(path, east=False):
    if path.is_file():
        check(not east, '--east requires a run directory')
        return [path]
    if (path/'data').is_dir():
        path = path/'data'
    if east:
        return [path/'Nora-04.gp219' if i == 565 else path/'GP-East'/f'frame-{i:04}.gp219'
                for i in range(550,580)]
    files = sorted(path.glob('*.gp219'))
    check(files and {p.stem for p in files} == {p.stem for p in path.glob('*.png')}, 'incomplete GP/PNG set')
    if (path/'nora.csv').is_file():
        check([p.stem for p in files]==[f'Nora-{n:02}' for n in range(1,6)], 'missing Nora shot')
    else:
        check([p.stem for p in files]==[r['id'] for r in read_csv(path/'flight.csv')], 'missing survey shot')
    return files


def compare(path, meta, reference):
    """Strict same-encoder pair. No color correction or resizing allowed."""
    ref = reference/'data' if (reference/'data').is_dir() else reference
    extra = path.parent.name == 'GP-East'
    gp = path.parent.parent if extra or meta['cold'] else path.parent
    saved = ref/'warmup' if meta['cold'] else ref
    source = gp/'warmup' if meta['cold'] else gp
    index = meta['serial']-1
    a_frames, observations = read_csv(saved/'flight.csv'), read_csv(source/'flight.csv')
    check(len(a_frames)==len(observations),'A and GP replay lengths differ')
    a, b = a_frames[index], observations[index]
    fields='id period scene t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather full_mirror mist_test streaming'.split()
    check(all(a[k] == b[k] for k in fields) and a['status']=='4' and a['interrupted']=='0',
          'A and GP frame inputs differ')
    arm = read_csv(ref/'route218.csv')[index]
    hashes = json.loads(Path(__file__).with_name('fingerprints.json').read_text())
    check(all(arm[k]=='A' for k in ('arm','requested','actual','library_origin')) and
          int(arm['serial'])==meta['serial'] and arm['library']==meta['library'] and
          arm['library_sha256']==hashes[meta['library']]['source'] and
          arm['resources']==meta['resources'] and arm['planar']==meta['planar'], 'A arm or resource mismatch')
    if meta['nora']:
        a_app,b_app=[json.loads((d/'nora219.json').read_text()) for d in (ref,gp)]
        check(all(a_app[k]==b_app[k] for k in ('build','gpu','os','model','mode','quality','period')),
              'A build, device or run mismatch')
        ta,tb=[read_csv(d/'nora.csv')[index] for d in (ref,gp)]
        check(all(ta[k]==tb[k] for k in 'serial id t cx cy cz gear shot aircraft throttle planar'.split()),
              'A camera or aircraft mismatch')
    if extra:
        return 'pose_only'
    check((saved/path.with_suffix('.png').name).read_bytes()==path.with_suffix('.png').read_bytes(),
          'PNG bytes differ: stop and inspect same-input repeat and pixel differences')
    return 'identical_png_bytes'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('path', type=Path)
    ap.add_argument('--east', action='store_true', help='require all 30 diagnostic east window poses')
    ap.add_argument('--reference',type=Path,help='paired A capture directory, require identical encoded PNGs')
    a = ap.parse_args()
    result = []
    identity = None
    for path in select(a.path,a.east):
        meta, totals = decode(path)
        current = tuple(meta[k] for k in ('run','resources','quality','nora','cold'))
        check(identity is None or identity == current, 'mixed captures')
        identity = current
        if a.reference:
            meta['A_result']=compare(path,meta,a.reference)
        result.extend({**meta, **row} for row in rows(totals))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(result[0]))
    writer.writeheader()
    writer.writerows(result)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, struct.error, csv.Error) as exc:
        sys.exit(f'Invalid GP219 capture: {exc}')
