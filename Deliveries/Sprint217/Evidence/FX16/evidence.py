"""Read-only FX03 capture admission. No imports from the timing harness."""
import csv
import hashlib
import io
import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

D = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
STOCK = D / 'stock'
RUNS = D / 'jobs/FX03/runs'
HERE = D / 'jobs/FX16'
K = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
IDS = (27, 20, 21, 28, 16, 17, 18, 19, 26, 23, 24)
ID_STR = ','.join(map(str, IDS))
ORDERS = ('ABBA', 'BAAB')
PATTERN = re.compile(r'(AA|B)-(ABBA|BAAB)-' + ID_STR.replace(',', '_') +
                     r'-flight(0|[1-9][0-9]*)-time')
SECONDS = (9, 8, 6, 5, 8, 5, 7, 5, 5, 5, 5, 5, 5, 12)
GRID = tuple((leg, i) for leg in IDS for i in
             range(0 if 16 <= leg <= 19 else -60, 30 * SECONDS[(leg-1) % 14]))
SERIALS = {leg: max(j for j, (l, _) in enumerate(GRID, 1) if l == leg) for leg in IDS}
HEADER = 'id,ms,weather,vis,lib,quality,rep,slot,arm,frame,serial,heat,gpu_ms,encode_ms,allocated,pending,sea,skip'
DIFF = b'id,ms,weather,vis,lib,quality,pair,n,gt8,gt32,peak,x,y,alpha\n'
PINS = dict(binary='10d0bdcc262f82c99ae29f86840a1d530f8e56be766ad0ed888a016a685d2fa8',
            route='f2113093268d3284f35eac6fdb260ff97ca33cd7120797907987bd63936527a3',
            protocol='195820d27c7f34086fd7aeef61342891c92674636f7fe443c5e08860e245073b',
            scene='1141bf99cfb76ee0a78ab98dd9acd8d6ec6745649a39b9cacf75f8e17e131d3b',
            geometry='100af08474ea89b926519c6cec3a433b67f2d503378f7fb5ec7e26e506168335',
            runner='8ba7f9f368432172dc051346c43b5bc50d92b11d9e0f1f94bf1acd372c3c6f4d')
SUMS = {'AA': (STOCK / 'A1.sha256',
               '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'),
        'M03stable': (STOCK / 'proof/M03stable/SHA256SUMS',
                      'f5e8354e147647c4874cdb1325f52a67e3660409a91940034ed9836710b740df')}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items), 'duplicate JSON key')
    return obj


def reference():
    """Recheck small live artifacts. Binary digest is attested by the pinned fly.py."""
    paths = {'route': STOCK / 'frozen/graphics/src/apple/route.rs',
             'protocol': K / 'replay.rs', 'runner': RUNS.parent / 'fly.py',
             'scene': STOCK / 'lab/graphics/src/apple/scene.rs',
             'geometry': STOCK / 'lab/graphics/src/apple/geometry.rs'}
    for k, path in paths.items():
        require(sha(path.read_bytes()) == PINS[k], f'input pin changed: {path}')
    libs = {}
    for key, (path, expected) in SUMS.items():
        data = path.read_bytes()
        require(sha(data) == expected, f'library list changed: {path}')
        expected_files = {n: h for h, n in map(str.split, data.decode().splitlines())}
        files = {p.name: sha(p.read_bytes()) for p in (STOCK/'proof'/key).glob('*.metal')}
        require(files == expected_files and len(files) == 7, f'library changed: {key}')
        libs[key] = files
    return libs


class Frame(NamedTuple):
    ns: int
    heat: int
    pending: bool
    skip: int


@dataclass
class Block:
    key: str
    pair: str
    order: str
    start: float
    end: float
    slots: tuple
    record: dict


def expected_meta(path, match, libs):
    pair, order, seq = match.groups()
    require(order == ORDERS[(int(seq) + int(pair == 'B')) % 2], 'stock_flights order')
    src, sea = ('AA', '00') if pair == 'AA' else ('M03stable', '01')
    env = []
    for s, arm in enumerate(order):
        dst = str(path / f'{s}{arm}')
        env.append(dict(TMPDIR=dst, M211_DST=dst, M211_SRC=str(STOCK / 'proof' / src),
                        SKYARC_MOBILE_BUDGET='1', M211_IDS=ID_STR, M211_MODE='stream',
                        M211_QUALITY='2', M211_FLIGHT=arm, M211_SEA=sea))
    return dict(spec=f'{pair}:{order}:{ID_STR}:flight{seq}', block=path.name,
                pair=pair, order=order, ids=list(IDS), base='AA', src=src, sea=sea,
                probe=False, frames_per_slot=len(GRID), **PINS, slots=env,
                control=libs['AA'], frozen=libs['AA'], sources=libs[src],
                aircraft='Arc07', build=217, size=[2853, 2007], cwd=str(STOCK/'lab/graphics'),
                command=[str(STOCK/'replay'), 'apple::review::flight_211', '--exact',
                         '--ignored', '--nocapture', '--test-threads=1'])


def check_meta(meta, expected):
    require(set(meta) == set(expected) | {'started'}, 'manifest fields')
    for k, value in expected.items():
        require(json.dumps(meta[k], sort_keys=True) == json.dumps(value, sort_keys=True),
                f'wrong manifest {k}')


def read_frames(data, arm, sea):
    rows = csv.reader(io.StringIO(data.decode('ascii')), strict=True)
    require(next(rows, None) == HEADER.split(','), 'raw header')
    frames = []
    for serial, (leg, i) in enumerate(GRID, 1):
        row = next(rows, None)
        expected = [str(leg), str(round(i*1000/30)), '0', '0', 'hardware', '2',
                    '0', '0', arm, '0', str(serial)]
        require(row and len(row) == 18 and row[:11] == expected, f'pose/arm/q2 #{serial}')
        heat, gpu, cpu, allocated, pending, flag, skip = row[11:]
        require(re.fullmatch(r'-?[0-9]+', heat) and re.fullmatch(r'[0-9]+\.[0-9]{6}', gpu)
                and re.fullmatch(r'[0-9]+\.[0-9]{6}', cpu) and allocated.isdigit()
                and pending in ('true', 'false') and flag == sea and skip in ('0', sea),
                f'frame fields #{serial}')
        ns = int(gpu.replace('.', ''))
        require(ns > 0 and math.isfinite(float(gpu)) and math.isfinite(float(cpu)),
                f'invalid timing #{serial}')
        frames.append(Frame(ns, int(heat), pending == 'true', int(skip)))
    require(next(rows, None) is None, 'extra frame')
    return tuple(frames)


def check_log(log, frames, sea):
    require(log.count('211 Apple M5 Pro 2853x2007 init=') == 1
            and log.count('SkyArc A1 Metal hardware RT • 5038538 triangles') == 1
            and log.count('211 loaded hardware ') == 1 and 'reference override' not in log
            and log.count('test apple::review::flight_211 ...') == 1, 'host/RT log')
    times = re.findall(r'^test result: ok\. 1 passed; 0 failed; .*finished in ([0-9.]+)s$',
                       log, flags=re.M)
    require(len(times) == 1 and float(times[0]) > 0, 'process log')
    serials = re.findall(r'^211 (\d+) serial=(\d+) ', log, flags=re.M)
    require(serials == [(str(i), str(j)) for i, j in SERIALS.items()], 'log/grid')
    actual = [line for line in log.splitlines() if line.startswith('SEA ')]
    target = [] if sea == '0' else [
        f"SEA {leg} {round(i*1000/30)} B 0 skip={'true' if f.skip else 'false'}"
        for (leg, i), f in zip(GRID, frames)]
    require(actual == target, 'SEA log/raw mismatch')
    return float(times[0])


def load_block(path, match, libs, record):
    require(path.resolve() == path and path.is_dir(), 'aliased block')
    def read(rel):
        p = path / rel
        require(p.resolve() == p and p.is_file() and p.stat().st_nlink == 1,
                f'linked or absent file: {rel}')
        return p.read_bytes()

    ok_bytes = read('ok')
    record['ok_sha256'] = sha(ok_bytes)
    ok = json.loads(ok_bytes, object_pairs_hook=unique)
    require(isinstance(ok, dict) and set(ok) == {'ended', 'sha256'}, 'invalid ok')
    pair, order, seq = match.groups()
    files = ['inputs.json'] + [f'{s}{arm}/{name}' for s, arm in enumerate(order)
                              for name in ('raw.csv', 'log', 'diff.csv')]
    hashes = ok['sha256']
    require(isinstance(hashes, dict) and set(hashes) == set(files), 'ok coverage')
    def verified(rel):
        data = read(rel)
        require(sha(data) == hashes[rel], f'wrong SHA256: {rel}')
        return data

    meta = json.loads(verified('inputs.json'), object_pairs_hook=unique)
    check_meta(meta, expected_meta(path, match, libs))
    start, end = meta['started'], ok['ended']
    require(all(type(t) in (int, float) and math.isfinite(t) for t in (start, end))
            and 0 < start < end, 'time interval')
    slots = []
    prev = start
    for s, arm in enumerate(order):
        slot = f'{s}{arm}'
        sea = meta['sea'][int(arm == 'B')]
        require({f.name for f in (path/slot).iterdir() if not f.name.startswith('.')}
                == {'raw.csv', 'log', 'diff.csv'}, f'unexpected probe/file: {slot}')
        require(verified(slot+'/diff.csv') == DIFF, 'photo data')
        frames = read_frames(verified(slot+'/raw.csv'), arm, sea)
        elapsed = check_log(verified(slot+'/log').decode(), frames, sea)
        # Original live FX03 store only. Each exclusive serial process creates
        # its diff header first and finishes raw before the log closes.
        created, raw, finished = [(path/slot/name).stat().st_mtime
                                  for name in ('diff.csv', 'raw.csv', 'log')]
        require(prev <= created <= raw <= finished <= end and finished-created+.1 >= elapsed,
                f'non-serial or copied timestamps: {slot}')
        prev = finished
        slots.append(frames)
    require(read('ok') == ok_bytes, 'ok changed while reading')
    pair = 'AA' if pair == 'AA' else 'AB'
    key = pair + seq
    record.update(key=key, started=start, ended=end, sha256=hashes)
    return Block(key, pair, order, start, end, tuple(slots), record)


def distinct(blocks):
    """Quarantine ALL participants, independently of enumeration order."""
    used = defaultdict(list)
    conflicts = defaultdict(set)
    for b in blocks:
        used['id', b.key].append((b.key, 'id'))
        for j, slot in enumerate(b.slots):
            for filename in ('log', 'raw.csv'):
                digest = b.record['sha256'][f'{j}{b.order[j]}/{filename}']
                used[filename, digest].append((b.key, str(j)))
            # Ignore labels and all metadata. Catch renamed arms and copied
            # measured legs even when pre-roll, CPU or pending was rewritten.
            vectors = defaultdict(list)
            for (leg, i), f in zip(GRID, slot):
                if i >= 0:
                    vectors[leg].append(str(f.ns))
            for leg, times in vectors.items():
                digest = sha(','.join(times).encode())
                used['timing', digest].append((b.key, f'{j}/{leg}'))
        for other in blocks:
            if b is not other and b.start < other.end and other.start < b.end:
                conflicts[b.key].add('overlap:'+other.key)
    for (kind, _), group in used.items():
        if len(group) > 1:
            where = ','.join(f'{b}/{s}' for b, s in group)
            for key, _ in group:
                conflicts[key].add('duplicate_'+kind+':'+where)
    for b in blocks:
        if b.key in conflicts:
            b.record.update(state='rejected', reason=sorted(conflicts[b.key]))
        else:
            b.record.update(state='included')
    return sorted((b for b in blocks if b.key not in conflicts), key=lambda b: b.start)


def capture():
    libs = reference()
    blocks, records = [], []
    for path in sorted(RUNS.iterdir()):
        if path.name.startswith('.'):
            continue
        rec = dict(path=str(path))
        records.append(rec)
        match = PATTERN.fullmatch(path.name)
        if not match:
            rec.update(state='out_of_scope', reason='not stock_flights city AA/B flightN time')
        elif not (path/'ok').is_file():
            rec.update(state='unfinished', reason='no ok')
        else:
            try:
                blocks.append(load_block(path, match, libs, rec))
            except (ValueError, TypeError, KeyError, OSError, OverflowError, csv.Error) as exc:
                rec.update(state='rejected', reason=str(exc))
    return distinct(blocks), dict(runs=records, pins=PINS, libraries=libs,
                                  stock_flights_sha256=sha((K/'stock_flights.py').read_bytes()))
