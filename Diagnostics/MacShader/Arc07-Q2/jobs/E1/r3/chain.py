"""P1-2, text only: private forward chains of the candidate libraries. Reads files, starts nothing.

python3 -B chain.py            writes chain.tsv and chain.json here, or checks them if they exist

1. Every real daylight file passes and its clear_dusk file is exactly dusk_of(daylight).
2. Every live line of every daylight file is frozen alone. The new rule must refuse each one. The
   rule of native03 is applied to the same text, to show what it let through.
3. The line that the final review named, in the private forward function, is one of those cases.
"""
from pathlib import Path
import hashlib, importlib.util, json, re, sys

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
spec = importlib.util.spec_from_file_location('e1r2_lineage', M / 'jobs/E1/r2/lineage.py')
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)
L.F = M / 'work/host3/graphics/src/apple/bench219/F'
# H, O and G were named by the review. P and W come from the same generator.
SETS = {'H': 'A/r2/H', 'O': 'A/r2/O', 'G': 'A/r2/G', 'P': 'A/r2/P', 'W': 'A/r1'}
SUN = re.compile(r'(?<![0-9])0\.24f')
NAMED = 'float _e2486 = g.sun.w;'


def fault(text, period, base):
    """Python version of content() in the patched mac_period.rs."""
    code, mine = L.lines(text)
    live = [code.count(a) for a, _ in L.LIVE]
    if period == 0 and not all(live): return f'not daylight: live globals {live}'
    if period == 1 and any(live): return f'not clear dusk: live globals {live}'
    own, other = base[period], base[1 - period]
    if period == 0:
        for l in own - other:
            if L.dusk_of(l) not in own and L.dusk_of(l) in mine: return f'frozen line {L.dusk_of(l)}'
        assert not any(SUN.search(l) for l in own)
        for l in mine:
            if SUN.search(l): return f'clear dusk sun in {l}'
    if not (own - other) & mine: return 'no period line of F is left'


def owner(lines, i):
    """Name of the function around line i, for the report only."""
    for l in reversed(lines[:i + 1]):
        m = re.match(r'[\w:<>, ]+?[ *&](\w+)\s*\(', l)
        if m and not l.startswith((' ', '\t')): return m[1]


def frozen(text):
    """(line number, live line, whole text with only this line frozen)"""
    lines = text.split('\n')
    for i, l in enumerate(lines):
        if L.dusk_of(l) != l and not l.strip().startswith('//'):
            yield i, l.strip(), '\n'.join([*lines[:i], L.dusk_of(l), *lines[i + 1:]])


def main():
    base = L.load()
    rows, report = [], {}
    for name, sub in SETS.items():
        pair = [M / 'jobs' / sub / f'{n}.metal' for n, _ in L.BASE]
        day, dusk = (p.read_bytes().decode() for p in pair)
        for k, (p, t) in enumerate(zip(pair, (day, dusk))):
            assert fault(t, k, base) is None, (name, k, fault(t, k, base))
            rows.append((k, L.BASE[k][1], L.sha(t.encode()), L.sha(L.dusk_of(t).encode()), p))
        assert L.dusk_of(day) == dusk, f'{name}: the pair differs in more than the three constants'
        lines, cases, hidden, named, why = day.split('\n'), 0, [], 0, {}
        for i, live, bad in frozen(day):
            e = fault(bad, 0, base)
            assert e, f'{name}:{i + 1}: {live} was not refused'
            why[e.split(' ')[0]] = why.get(e.split(' ')[0], 0) + 1
            cases += 1
            old = L.fault(bad, 0, base) is None
            if old: hidden.append(f'{owner(lines, i)}:{i + 1}')
            # The dusk pairing alone cannot see it either.
            assert L.dusk_of(bad) == dusk
            named += old and live == NAMED
        report[name] = {'day': rows[-2][2], 'dusk': rows[-1][2], 'cases': cases, 'new_rule_refused': cases, 'refusal': why,
                        'old_rule_missed': len(hidden), 'where': hidden, 'named_line_missed_by_old_rule': named}
        print(f'{name}: {cases} single frozen lines, new rule refuses {cases}, native03 rule missed {len(hidden)}, named line {named}')
    assert all(report[n]['named_line_missed_by_old_rule'] for n in 'HOG')
    out = {'chain.tsv': L.HEADER + '\n' + ''.join('\t'.join(map(str, r)) + '\n' for r in rows), 'chain.json': json.dumps(report, indent=1) + '\n'}
    for n, t in out.items():
        p = HERE / n
        if p.exists(): assert p.read_text() == t, f'{n} differs from the delivered one, a library has changed'
        else: p.write_text(t)
    return base


if __name__ == '__main__':
    main()
