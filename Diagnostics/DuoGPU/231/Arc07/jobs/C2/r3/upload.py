#!/usr/bin/env python3
"""SkyArc C2: offline upload / window / GPU-overlap accounting for Nora takes.

    python3 -B upload.py DATA [DATA ...] [--json NEW_FILE] [--window name:start:end]

DATA is one take's data directory (flight.csv, nora.csv, route218.csv, nora219.json).
Read-only on inputs, standard library only, no project imports or device calls.
Exit 0: every take was parsed. 1: at least one take was rejected. 2: usage error.
Parsing is not acceptance: read each window's `zero` and each pair's `blocks`.

Accounting rules
  * nora.csv and route218.csv repeat the same counters. They must agree, and are billed once.
  * Windows are half-open on flight time t. Named windows overlap (town = sub + dome), so
    never add them. PARTITION is disjoint and is checked against the whole take.
  * charged_bytes is the terrain budget charge, including 16 B per tree that Metal does
    not allocate. It is not bus traffic or an allocation size.
  * GPU spans of neighbouring commands overlap. `busy_ms` is their union, `twice_ms` is
    what a plain sum would bill again.
  * A frame that lost its drawable writes no row, so its uploads are lost too. Zero uploads
    are proven only with skips = 0 for every row in the window and the first row after it.
"""
import argparse
import csv
import io
import json
import re
import statistics as st
import sys
import zlib
from itertools import combinations
from pathlib import Path

HZ = 10**8
MS = HZ // 1000
BIN = HZ // 10
END = 21 * HZ
FILES = ('flight.csv', 'nora.csv', 'route218.csv')
WINDOWS = {
    'town': (737, 960), 'sub': (737, 860), 'dome': (860, 960), 'east': (1630, 1730),
    'open02': (0, 20), 'open05': (20, 50), 'full': (0, 2100), 'from05': (50, 2100),
    'steady': (100, 2100), 'from2': (200, 2100), 'lead': (-200, 0),
}
PARTITION = {
    'lead': (-200, 0), 'before': (0, 737), 'sub': (737, 860), 'dome': (860, 960),
    'middle': (960, 1630), 'east': (1630, 1730), 'after': (1730, 2100),
}
PAIRED = ('town', 'sub', 'dome', 'east')


class Bad(Exception):
    pass


def need(ok, why):
    if not ok:
        raise Bad(why)


def tick(text):
    need(re.fullmatch(r'-?\d{1,12}(\.\d{1,8})?', text or ''), f'clock {text!r}')
    whole, _, part = text.lstrip('-').partition('.')
    n = int(whole) * HZ + int(part.ljust(8, '0'))
    return -n if text[0] == '-' else n


def count(text):
    need(re.fullmatch(r'\d{1,18}', text or ''), f'counter {text!r}')
    return int(text)


def table(raw, name):
    r = csv.DictReader(io.StringIO(raw.decode('utf-8'), newline=''), strict=True)
    rows = list(r)
    need(r.fieldnames and len(set(r.fieldnames)) == len(r.fieldnames), 'header ' + name)
    need(rows and all(None not in x and None not in x.values() for x in rows), 'rows ' + name)
    return rows


def load(folder):
    folder = Path(folder)
    need(folder.is_dir(), 'not a directory')
    raw = {}
    for name in ('nora219.json',) + FILES:
        need((folder / name).is_file(), 'missing ' + name)
        raw[name] = (folder / name).read_bytes()
    meta = json.loads(raw['nora219.json'])
    crc = {n: f'{zlib.crc32(raw[n]):08x}' for n in FILES}
    for n in FILES:
        need(meta['files_crc32'].get(n) == crc[n], 'CRC ' + n)
    flight, nora, route = (table(raw[n], n) for n in FILES)
    need(len(flight) == len(nora) == len(route) == meta['rows'], 'row counts differ')
    rows = []
    for i, (f, n, r) in enumerate(zip(flight, nora, route), 1):
        need(n['serial'] == r['serial'] == str(i), f'serial at row {i}')
        t = tick(f['t'])
        need(t == tick(n['t']) and (not rows or t > rows[-1]['t']), f'flight clock at row {i}')
        up, size = count(n['uploads']), count(n['charged_bytes'])
        need((up, size) == (count(r['uploads']), count(r['charged'])), f'upload tables differ at row {i}')
        need((up == 0) == (size == 0), f'count without bytes at row {i}')
        a, b = tick(f['gpu_start_s']), tick(f['gpu_end_s'])
        rows.append(dict(
            serial=i, t=t, up=up, size=size, skips=count(f['skips']), pending=f['streaming'] != '0',
            heat=int(f['thermal']), low=int(f['low_power']), battery=int(n['battery_state']),
            alloc=count(f['allocated_bytes']), aircraft=n['aircraft'], shot=n['shot'],
            gpu=(a, b) if f['status'] == '4' and 0 < a < b else None))
    return folder, meta, rows, crc


def union(spans):
    total = 0
    edge = None
    for a, b in sorted(spans):
        if edge is None or a > edge:
            total += b - a
            edge = b
        elif b > edge:
            total += b - edge
            edge = b
    return total


def window(rows, start, end):
    """None means not observed, never zero."""
    q = [r for r in rows if start <= r['t'] < end]
    tail = next((r for r in rows if r['t'] >= end), None)
    head = rows[0]['t'] <= start or any(r['t'] < start for r in rows)
    # The route stops at 21 s, so its last row has no successor.
    whole = bool(q) and head and (tail is not None or end >= END and q[-1]['t'] >= END - HZ // 5)
    if not whole:
        return dict(start=start / HZ, end=end / HZ, covered=False, rows=len(q), uploads=None,
                    bytes=None, zero=None, gpu_ms=None)
    lost = sum(r['skips'] for r in q) + (tail['skips'] if tail else 0)
    up, size = sum(r['up'] for r in q), sum(r['size'] for r in q)
    prior = [r for r in rows if r['t'] < start]
    last = next((r for r in reversed(prior) if r['up']), None)
    out = dict(
        start=start / HZ, end=end / HZ, covered=True, rows=len(q), uploads=up, bytes=size,
        events=[dict(serial=r['serial'], t=r['t'] / HZ, uploads=r['up'], bytes=r['size']) for r in q if r['up']],
        lost_drawables=lost, zero=False if up else (True if not lost else None),
        pending_rows=sum(r['pending'] for r in q),
        prior_uploads=sum(r['up'] for r in prior), prior_bytes=sum(r['size'] for r in prior),
        since_upload_ms=(q[0]['t'] - last['t']) / MS if last else None,
        alloc_range=[min(r['alloc'] for r in q), max(r['alloc'] for r in q)],
        heat=sorted({r['heat'] for r in q}), gpu_ms=None)
    if all(r['gpu'] for r in q):
        spans = [r['gpu'] for r in q]
        busy, plain = union(spans), sum(b - a for a, b in spans)
        bins = [[] for _ in range(-((start - end) // BIN))]
        for r in q:
            bins[(r['t'] - start) // BIN].append((r['gpu'][1] - r['gpu'][0]) / MS)
        edge = [r['gpu'] for r in prior[-1:]] if prior and prior[-1]['gpu'] else []
        out.update(
            gpu_ms=st.median((b - a) / MS for a, b in spans), sum_ms=plain / MS, busy_ms=busy / MS,
            twice_ms=(plain - busy) / MS, pairs=len(q) - 1,
            overlapped=sum(a[1] > b[0] for a, b in zip(spans, spans[1:])),
            entry_overlap=bool(edge and edge[0][1] > spans[0][0]),
            bins=[st.median(b) if b else None for b in bins], bin_rows=[len(b) for b in bins])
    return out


def side(folder, name):
    try:
        v = json.loads((folder.parent / name).read_text())
        return dict(at=v.get('at'), connection=v.get('connection'))
    except (OSError, ValueError, AttributeError):
        return None


def analyse(path, extra=None):
    folder, meta, rows, crc = load(path)
    heat = []
    for r in rows:
        if not heat or heat[-1]['state'] != r['heat']:
            heat.append(dict(t=r['t'] / HZ, state=r['heat']))
    lab = meta.get('lab', {})
    parts = {k: window(rows, a * 10**6, b * 10**6) for k, (a, b) in PARTITION.items()}
    whole = dict(uploads=sum(r['up'] for r in rows), bytes=sum(r['size'] for r in rows))
    if all(p['covered'] for p in parts.values()):
        for k in whole:
            need(sum(p[k] for p in parts.values()) == whole[k], 'partition does not add up')
    spec = dict(WINDOWS, **(extra or {}))
    first = [r for r in rows if r['t'] >= 0][:60]
    warn = []
    if meta.get('interrupted') is not False: warn.append('interrupted')
    if len(heat) > 1: warn.append('thermal change')
    # Final readings are taken after the last row (rows are refreshed about every 0.5 s).
    end = {k: meta.get('end_' + k) for k in ('thermal', 'battery_state', 'low_power')}
    for k, v in end.items():
        if type(v) is not int or v < 0:
            warn.append(f'end {k} unknown')
            end[k] = None
    if end['thermal'] is not None and end['thermal'] != rows[-1]['heat']: warn.append('end thermal change')
    if end['battery_state'] is not None and end['battery_state'] != rows[-1]['battery']: warn.append('end battery change')
    if max([r['heat'] for r in rows] + [end['thermal'] or 0]) >= 2: warn.append('thermal >= 2')
    if any(r['low'] for r in rows) or end['low_power']: warn.append('low power')
    if {r['aircraft'] for r in rows} != {'Arc07'}: warn.append('aircraft')
    if meta.get('mode') != 'nora': warn.append('fixed replay, not flight timing')
    elif any(r['shot'] != '0' for r in rows): warn.append('capture in flight')
    if rows[0]['t'] != -2 * HZ or not END - HZ // 5 <= rows[-1]['t'] < END: warn.append('incomplete route')
    return dict(
        ok=True, path=str(folder.resolve()), run=meta.get('run'), mode=meta.get('mode'), build=str(meta.get('build')),
        arm=lab.get('actual'), period=meta.get('period'), quality=meta.get('quality'),
        world=[lab.get('content'), lab.get('resources')], rows=len(rows), crc=crc,
        heat=heat, end=end, battery=sorted({r['battery'] for r in rows}), before=side(folder, 'before.json'),
        after=side(folder, 'after.json'), warnings=warn, total=whole,
        first60=dict(uploads=sum(r['up'] for r in first), bytes=sum(r['size'] for r in first)) if len(first) == 60 else None,
        lost_drawables=[dict(before_t=r['t'] / HZ, n=r['skips']) for r in rows if r['skips']],
        partition={k: dict(uploads=v['uploads'], bytes=v['bytes']) for k, v in parts.items()},
        windows={k: window(rows, a * 10**6, b * 10**6) for k, (a, b) in spec.items()})


def pair(x, y, names=PAIRED):
    """GPU differences are left minus right: positive means the right take was shorter."""
    common = [k for k in ('mode', 'build', 'period', 'quality', 'world', 'battery') if x[k] != y[k]]
    if x['mode'] != 'nora' or y['mode'] != 'nora': common.append('not flight timing')
    if any(len(v['heat']) != 1 for v in (x, y)) or x['heat'][0]['state'] != y['heat'][0]['state']: common.append('thermal')
    links = [(v['before'] or {}).get('connection') for v in (x, y)]
    if None in links: common.append('connection unknown')
    elif links[0] != links[1]: common.append('connection')
    for v in (x, y):
        common += [w for w in v['warnings'] if w not in common and w not in ('thermal change', 'fixed replay, not flight timing')]
    out = {}
    for name in names:
        a, b = x['windows'][name], y['windows'][name]
        blocks = list(common)
        if not (a['covered'] and b['covered']):
            out[name] = dict(blocks=blocks + ['not covered'], comparable=False, both_zero=None)
            continue
        if a['uploads'] != b['uploads']: blocks.append('upload count')
        if a['bytes'] != b['bytes']: blocks.append('charged bytes')
        notes = []
        if [(e['uploads'], e['bytes']) for e in a['events']] != [(e['uploads'], e['bytes']) for e in b['events']]: notes.append('upload grouping')
        if (a['prior_uploads'], a['prior_bytes']) != (b['prior_uploads'], b['prior_bytes']): notes.append('earlier uploads, residency may differ')
        if a['lost_drawables'] or b['lost_drawables']: blocks.append('lost drawable')
        both = True if a['zero'] and b['zero'] else (False if False in (a['zero'], b['zero']) else None)
        item = dict(blocks=blocks, notes=notes, comparable=not blocks, both_zero=both, uploads=[a['uploads'], b['uploads']], bytes=[a['bytes'], b['bytes']])
        if a['gpu_ms'] is not None and b['gpu_ms'] is not None:
            d = [p - q for p, q in zip(a['bins'], b['bins']) if None not in (p, q)]
            item.update(median_diff_ms=a['gpu_ms'] - b['gpu_ms'], paired_bin_ms=st.median(d) if d else None,
                        bins=len(d), bins_missing=len(a['bins']) - len(d), bins_positive=sum(v > 0 for v in d))
        out[name] = item
    return dict(left=x['run'], right=y['run'], arms=[x['arm'], y['arm']], windows=out)


def custom(text):
    m = re.fullmatch(r'([A-Za-z][A-Za-z0-9_]*):(-?\d+(?:\.\d\d?)?):(-?\d+(?:\.\d\d?)?)', text)
    if not m or m[1] in WINDOWS:
        raise argparse.ArgumentTypeError('use new_name:start:end, seconds with at most 2 decimals')
    a, b = (tick(v) // 10**6 for v in m.groups()[1:])
    if not -200 <= a < b <= 2100:
        raise argparse.ArgumentTypeError('window outside [-2,21)')
    return m[1], (a, b)


def run(paths, extra=None):
    takes, seen = [], {}
    for p in paths:
        try:
            r = analyse(p, extra)
            key = r['crc']['flight.csv'], r['run']
            need(key not in seen, f'same take as {seen.get(key)}, not billed twice')
            seen[key] = str(p)
        except (Bad, OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error) as e:
            r = dict(ok=False, path=str(p), error=f'{type(e).__name__}: {e}')
        takes.append(r)
    good = [t for t in takes if t['ok']]
    names = PAIRED + tuple(extra or ())
    return dict(schema=1, takes=takes, pairs=[pair(a, b, names) for a, b in combinations(good, 2)])


def show(v, digits=2):
    return '-' if v is None else f'{v:.{digits}f}' if isinstance(v, float) else str(v)


def main(argv=None):
    ap = argparse.ArgumentParser(description='SkyArc upload and window accounting')
    ap.add_argument('data', nargs='+')
    ap.add_argument('--json', type=Path, help='write full result, never overwrites')
    ap.add_argument('--window', type=custom, action='append', default=[], metavar='name:start:end')
    a = ap.parse_args(argv)
    extra = dict(a.window)
    result = run(a.data, extra)
    names = PAIRED + tuple(extra)
    for r in result['takes']:
        if not r['ok']:
            print('REJECTED', r['path'], r['error'])
            continue
        print(f"\n{r['run']}  build={r['build']} arm={r['arm']} heat={'>'.join(str(h['state']) for h in r['heat'])} end={show(r['end']['thermal'])}"
              f" total={r['total']['uploads']}/{r['total']['bytes']}B warnings={r['warnings'] or '-'}")
        for k in names:
            w = r['windows'][k]
            print(f"  {k:6} uploads={show(w['uploads'])} bytes={show(w['bytes'])} zero_proven={w['zero']}"
                  f" pending={show(w.get('pending_rows'))}/{w['rows']} gpu={show(w['gpu_ms'], 3)}ms"
                  f" overlap={show(w.get('overlapped'))}/{show(w.get('pairs'))}"
                  f" sum={show(w.get('sum_ms'))} busy={show(w.get('busy_ms'))}ms")
    if result['pairs']:
        print('\nPAIRS, left minus right, positive = right is shorter. Blocked differences are diagnostic only.')
    for p in result['pairs']:
        print(f"{p['left']} - {p['right']}")
        for k, w in p['windows'].items():
            print(f"  {k:6} {'comparable' if w['comparable'] else 'BLOCKED ' + ', '.join(w['blocks'])};"
                  f"{' notes=' + ', '.join(w['notes']) if w.get('notes') else ''} both_zero={w['both_zero']} median={show(w.get('median_diff_ms'), 3)}"
                  f" paired_bins={show(w.get('paired_bin_ms'), 3)}ms ({show(w.get('bins_positive'))}/{show(w.get('bins'))} positive)")
    if a.json:
        with a.json.open('x') as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
            f.write('\n')
    return 0 if all(t['ok'] for t in result['takes']) else 1


if __name__ == '__main__':
    sys.exit(main())
