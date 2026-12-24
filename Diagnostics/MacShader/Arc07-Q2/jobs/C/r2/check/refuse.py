"""The guards outside the shader must refuse a wrong period, library, host, tag or step list. No compiler needed."""
import sys
from pathlib import Path
sys.dont_write_bytecode = True; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gen, tags
day, dusk = gen.frozen('daylight'), gen.frozen('clear_dusk'); bad = 0
def refuse(name, f):
    global bad
    try: f()
    except ValueError: print('PASS refused', name)
    else: bad += 1; print('FAIL accepted', name)
for p in (2, -1, True, '0', None): refuse(f'period {p!r}', lambda: tags.config('C2', p, 'native04'))
refuse('X host', lambda: tags.config('C2', 0, 'x01')); refuse('unknown tag', lambda: tags.config('C1', 0, 'native04'))
refuse('dusk text as daylight', lambda: gen.transform(dusk, 'daylight')); refuse('daylight text as dusk', lambda: gen.transform(day, 'clear_dusk'))
refuse('one changed byte', lambda: gen.transform(day.replace('0.81', '0.83', 1), 'daylight')); refuse('unknown library', lambda: gen.transform(day, 'sunset'))
live = day.replace('bool period_has(\n    uint bit,\n    constant Globals& g\n) {\n    return false;', 'bool period_has(\n    uint bit,\n    constant Globals& g\n) {\n    return (bit != 0u);')
assert live != day; refuse('live period switch', lambda: gen.periods(live))
refuse('pave without sea', lambda: gen.transform(day, 'daylight', ('sky', 'pave'))); refuse('helper with main', lambda: gen.transform(day, 'daylight', gen.MAIN + ('help',)))
for t in (*tags.ARMS, *tags.NULL):
    for p in (0, 1): tags.config(t, p, 'native04')
print('REFUSE ALL PASS' if not bad else f'REFUSE {bad} FAILED'); sys.exit(bool(bad))
