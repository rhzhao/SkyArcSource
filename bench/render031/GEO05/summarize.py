"""Summarise GEO05 outputs of finished Nora trials. Read-only, light CPU.

  python3 -I -B summarize.py <D/nora trial dir> [more dirs...]

Per trial: build line (tables, bytes, ms), whole-run and per-window medians of
draws and triangles, candidate and skipped shares, CPU/GPU audit coverage,
misjudgements, fallbacks and plan time. GEO05 frame k is matched to Nora frame
k-60 only when the CSV has exactly 690 rows (60 pre-roll + 630); otherwise
windows are not reported. Windows use t = frame / 30 s.
"""
import csv
import statistics as st
import sys
from pathlib import Path

WINDOWS = [('west-mrt', 6.18, 7.18), ('green-dome', 8.60, 9.60), ('lake', 14.3, 15.3),
           ('east-bank', 16.3, 17.3), ('overtop', 17.8, 18.8)]


def num(rows, k):
    return [float(r[k]) for r in rows]


def med(v):
    return st.median(v) if v else float('nan')


def p95(v):
    v = sorted(v)
    return v[min(len(v) - 1, int(0.95 * (len(v) - 1) + 0.5))] if v else float('nan')


def block(rows, label):
    if not rows:
        return f'  {label}: no rows'
    orig, cand, skip = num(rows, 'tris_orig'), num(rows, 'tris_cand'), num(rows, 'tris_skipped')
    share = lambda a: sum(a) / max(1.0, sum(orig))
    return (f'  {label}: frames {len(rows)} | tris_orig med {med(orig):.0f} | cand {share(cand):.2%} '
            f'skipped {share(skip):.2%} (med {med(skip):.0f}) | draws orig med {med(num(rows, "draws_orig")):.0f} '
            f'issued med {med(num(rows, "draws_issued")):.0f} max {max(num(rows, "draws_issued")):.0f} | '
            f'plan_us med {med(num(rows, "plan_us")):.0f} p95 {p95(num(rows, "plan_us")):.0f} | '
            f'tiles in/out/part med {med(num(rows, "tiles_inside")):.0f}/{med(num(rows, "tiles_outside")):.0f}/'
            f'{med(num(rows, "tiles_partial")):.0f} box_tests med {med(num(rows, "box_tests")):.0f}')


def trial(d):
    d = Path(d)
    print(d.name)
    for f in sorted(d.glob('geo05-build-*.txt')):
        print('  build', f.read_text().strip())
    frames = sorted(d.glob('geo05-frames-*.csv'))
    if not frames:
        print('  no geo05-frames CSV (off arm, or SKYARC_GEO05_OUT not set)')
    for f in frames:
        rows = list(csv.DictReader(f.open()))
        print(block(rows, 'all'))
        cand = sum(num(rows, 'tris_cand'))
        vt, vf = sum(num(rows, 'verify_tris')), sum(num(rows, 'verify_failed'))
        at, af = sum(num(rows, 'audit_tris')), sum(num(rows, 'audit_failed'))
        probes, unv = sum(num(rows, 'probes')), sum(num(rows, 'unverified_probes'))
        mode = rows[0]['mode'] if rows else '?'
        print(f'  mode {mode} | cpu verify {vt:.0f}/{cand:.0f} cand tris ({vt / max(1, cand):.2%}) failed {vf:.0f} | '
              f'audit {at:.0f} failed {af:.0f} | gpu probes {probes:.0f} unverified {unv:.0f} | '
              f'fallback pages {sum(num(rows, "pages_fallback")):.0f} stale tiles {sum(num(rows, "tiles_stale")):.0f} | '
              f'poisoned frames {sum(num(rows, "poisoned")):.0f}')
        if len(rows) == 690:
            for name, a, b in WINDOWS:
                sel = [r for r in rows if a * 30 <= int(r['frame']) - 60 < b * 30]
                print(block(sel, name))
        else:
            print(f'  {len(rows)} rows, not 690: windows not mapped')
    for f in sorted(d.glob('geo05-summary-*.txt')):
        print('  summary', f.read_text().strip())
    bad = sorted(d.glob('geo05-MISJUDGE-*.txt'))
    print('  MISJUDGE files:', [b.name for b in bad] or 'none')
    log = d / 'log'
    if log.is_file():
        hits = [l for l in log.read_text(errors='replace').splitlines() if 'GEO05' in l and 'MISJUDGE' in l]
        print('  MISJUDGE lines in log:', len(hits))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for a in sys.argv[1:]:
        trial(a)
