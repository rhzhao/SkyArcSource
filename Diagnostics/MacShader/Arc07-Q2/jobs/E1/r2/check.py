"""Offline, read-only, separate from the Rust router. Python version of the host's own checks.

check.py plan <MAC_MULTI text> [log with MAC_PAGE lines]   predict every page before a run
check.py run <run folder>                                  recheck the CSV files of an E1/r2 host
"""
from pathlib import Path
import csv, hashlib, re, sys

M = Path(__file__).resolve().parents[3]
ENTRY = re.compile(r'([a-z0-9_-]{1,32})\t([0-9a-fA-F]{1,32})\t([0-9a-fA-F]{1,32})\t([0-9a-f]{64})\tfacade_fs\t(/[^\t\r\n]*)')


def load(text):
    rows = []
    for line in text.removesuffix('\n').split('\n'):
        m = ENTRY.fullmatch(line)
        assert m and m[1] not in ('f', 'single'), f'bad row {line!r}'
        allow, any_ = int(m[2], 16), int(m[3], 16)
        assert allow and any_ & ~allow == 0, f'bad masks {line!r}'
        rows.append((m[1], allow, any_, m[4], m[5]))
    assert 1 <= len(rows) <= 3 and len({r[0] for r in rows}) == len(rows) == len({r[1:3] for r in rows})
    return rows


def route(rows, mask, uniform):
    hit = [i for i, r in enumerate(rows, 1) if not mask & ~r[1] and (not r[2] or mask & r[2])]
    if not mask: return 0, 'invalid'
    if not uniform: return 0, 'mixed'
    return (hit[0], 'slot') if len(hit) == 1 else (0, 'overlap' if hit else 'uncovered')


def plan(path, log):
    rows = load(Path(path).read_text())
    for name, _, _, want, lib in rows:
        raw = Path(lib).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == want, f'{name}: digest differs'
        assert b'function_constant' not in raw and b'facade_fs(' in raw, name
    seen = {}
    for l in Path(log).read_text().splitlines():
        if l.startswith('MAC_PAGE,'):
            c = l.split(',')
            seen[int(c[1])] = (int(c[6], 16), c[7] == 'true', int(c[2]))
    assert sorted(seen) == list(range(1, 23)), 'need 22 MAC_PAGE rows'
    prev = None
    flips = 0
    for p, (mask, uniform, nv) in sorted(seen.items()):
        slot, why = route(rows, mask, uniform)
        flips += prev is not None and prev != slot
        prev = slot
        print(f'{p:2} slot {slot} {rows[slot - 1][0] if slot else "F":10} {why:10} vertices {nv:7} mask {mask:x}')
    print(f'page switches {flips}')


def steady(observed):
    """Fixed timing: two discarded frames per point and no upload. A sequence has neither rule."""
    timed = [r for r in observed if r['role'] == 'time']
    warm = {}
    for r in observed: warm[r['serial']] = warm.get(r['serial'], 0) + (r['role'] == 'warm')
    points = [int(r['serial']) for r in observed]
    sequence = bool(timed) and len(points) > 1 and all(b == a + 1 for a, b in zip(points, points[1:]))
    for r in observed:
        assert int(r['read_blits']) == (r['role'] == 'read'), r['serial']
        assert int(r['heat_before']) >= 0 and int(r['heat']) >= 0
    if not sequence:
        for r in timed:
            assert warm[r['serial']] >= 2, f'{r["serial"]}: fewer than 2 warm frames'
            assert int(r['uploads']) == int(r['charged']) == 0, f'{r["serial"]}: a timed frame uploaded'
    return 'sequence' if sequence else 'fixed'


def run(folder):
    d = Path(folder)
    read = lambda n: list(csv.DictReader((d / n).open()))
    multi, draws, frames, observed = read('multi.csv'), read('draws.csv'), read('routes.csv'), read('observed.csv')
    key = lambda r: (int(r['serial']), int(r['rep']))
    text = (d / 'multi-plan.tsv').read_text() if (d / 'multi-plan.tsv').exists() else None
    rows = load(text) if text else None
    group = {}
    for r in multi: group.setdefault(key(r), []).append(r)
    drawn = {}
    for r in draws: drawn.setdefault((*key(r), int(r['page'])), []).append(r)
    assert set(group) == {key(f) for f in frames} and len(frames) == len(group)
    assert [(key(f), f['role']) for f in frames] == [(key(o), o['role']) for o in observed]
    defer = any(r['bound'] == '0' for r in multi)
    used = {}
    for f in frames:
        pages = group[key(f)]
        assert [int(r['page']) for r in pages] == list(range(1, 23)), key(f)
        last = lastdraw = None
        for r in pages:
            slot, mine = int(r['slot']), drawn.pop((*key(f), int(r['page'])), [])
            assert len(mine) == int(r['draws']) and all(int(x['alternate']) == (slot != 0) for x in mine)
            assert sum(int(x['end_index']) - int(x['first_index']) for x in mine) == int(r['indices'])
            assert r['role'] == f['role'] and all(x['role'] == f['role'] for x in mine)
            if rows and f['mode'] != 'F':
                assert (slot, r['reason']) == route(rows, int(r['mask'], 16), r['uniform'] == '1'), r
                if slot: assert (r['name'], r['digest']) == (rows[slot - 1][0], rows[slot - 1][3]), r
            bound = int(r['bound'])
            assert bound == (bool(mine) or not defer), r
            assert int(r['bind_switch']) == bool(bound and last is not None and last != slot)
            assert int(r['draw_switch']) == (bool(mine) and lastdraw is not None and lastdraw != slot)
            if bound: last = slot
            if mine: lastdraw = slot
            used[r['name']] = used.get(r['name'], 0) + len(mine)
        assert sum(int(r['bound']) for r in pages) == int(f['facade_binds'])
        assert sum(int(r['draws']) for r in pages if int(r['slot'])) == int(f['active_draws'])
        if rows: assert f['shader'] == hashlib.sha256(text.encode()).hexdigest()
    assert not drawn, 'draws without a page row'
    print(f'{len(frames)} frames agree, {steady(observed)} points, binds {"at first draw" if defer else "per page"}. Draws by library: {used}')


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) in (2, 3) and a[0] == 'plan': plan(a[1], a[2] if len(a) == 3 else M / 'logs/prep01.log')
    elif len(a) == 2 and a[0] == 'run': run(a[1])
    else: sys.exit(__doc__)
