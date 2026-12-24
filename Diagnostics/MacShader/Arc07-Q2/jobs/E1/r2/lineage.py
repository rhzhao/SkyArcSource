"""Writes the library list that the host requires in MAC_LINEAGE. Reads only, no compiler.

python3 -B lineage.py [--out FILE] [more .metal files or folders]
Always listed: both F, the B2 constants, and every library in jobs/{A,B,C,D}/r1.
R2 libraries are still moving, so name their folders. File names must start with
daylight or clear_dusk, other files in a named folder are skipped.
The period is the author's declaration, the file name. The code must agree with it,
and one mismatch writes nothing. Python version of the rules in src/mac_period.rs.
"""
from pathlib import Path
import hashlib, re, sys

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
F = M / 'work/host2/graphics/src/apple/bench219/F'
BASE = [('daylight', 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'),
        ('clear_dusk', '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc')]
LIVE = [('g.sun.w', '0.24f'), ('g.climate.x', '0.0f'), ('g.atmosphere.x', '0.0f')]
HEADER = 'period\tbase_sha256\tsha256\tdusk_sha256\tpath'
sha = lambda b: hashlib.sha256(b).hexdigest()


def dusk_of(text):
    for a, b in LIVE:
        text = text.replace(a, b)
    return text


def lines(text):
    text = re.sub(r'//[^\n]*|/\*.*?\*/', lambda m: '' if m[0][1] == '/' else ' ', text, flags=re.S)
    return text, {l.strip() for l in text.split('\n')} - {''}


def load():
    raw = [(F / f'{n}.metal').read_bytes() for n, _ in BASE]
    for r, (n, want) in zip(raw, BASE):
        assert sha(r) == want, n
    return [lines(r.decode())[1] for r in raw]


def fault(text, period, base):
    """None, or why this code cannot be of this period."""
    code, mine = lines(text)
    live = [code.count(a) for a, _ in LIVE]
    if period == 0 and not all(live): return f'not daylight: live globals {live}'
    if period == 1 and any(live): return f'not clear dusk: live globals {live}'
    own, other = base[period], base[1 - period]
    if period == 0:
        for l in own - other - mine:
            if dusk_of(l) not in own and dusk_of(l) in mine: return f'frozen line {dusk_of(l)}'
    if not (own - other) & mine: return 'no period line of F is left'


def period_of(path):
    name = path.name
    hit = [i for i, (n, _) in enumerate(BASE) if re.match(n + r'(?![a-z0-9_])', name)]
    if len(hit) != 1:
        raise SystemExit(f'{path}: the name must start with daylight or clear_dusk')
    return hit[0]


def main():
    args = sys.argv[1:]
    out = HERE / 'lineage.tsv'
    if args[:1] == ['--out']:
        out, args = Path(args[1]), args[2:]
    files = [F / f'{n}.metal' for n, _ in BASE]
    files += sorted((D / 'jobs/B2/constants/out').glob('*.metal'))
    for r in [M / f'jobs/{g}/r1' for g in 'ABCD'] + [Path(a).resolve() for a in args]:
        if r.is_file(): files.append(r)
        elif r.is_dir(): files += sorted(p for p in r.rglob('*.metal') if 'tmp' not in p.relative_to(r).parts
                                         and p.name.startswith(('daylight', 'clear_dusk')))
        else: raise SystemExit(f'{r}: missing')
    base, rows, bad = load(), {}, []
    for p in files:
        raw = p.read_bytes()
        text, k = raw.decode(), period_of(p)
        why = fault(text, k, base)
        if why: bad.append(f'{p}: {why}')
        # Equal bytes have one row. Equal bytes under two periods cannot pass fault().
        rows.setdefault(sha(raw), (k, BASE[k][1], sha(raw), sha(dusk_of(text).encode()), p))
    if bad:
        raise SystemExit('nothing written\n' + '\n'.join(bad))
    text = HEADER + '\n' + ''.join('\t'.join(map(str, r)) + '\n' for r in rows.values())
    out.write_text(text)
    pairs = sum(r[0] == 0 and r[3] in rows for r in rows.values())
    print(f'{out}\nsha256 {sha(text.encode())}\n{len(files)} files, {len(rows)} rows: '
          f'{sum(r[0] == 0 for r in rows.values())} daylight, {sum(r[0] == 1 for r in rows.values())} clear dusk. '
          f'{pairs} daylight rows have their exact clear dusk twin listed.')


if __name__ == '__main__':
    main()
