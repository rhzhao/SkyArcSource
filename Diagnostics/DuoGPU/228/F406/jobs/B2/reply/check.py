"""python3 -B check.py. CPU only; compares with the frozen submission, writes nothing."""
import importlib.util, sys
from pathlib import Path
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent
F = H.parents[4]/'227/OldTown/R2'
def load(p):
    s = importlib.util.spec_from_file_location(p.stem, p); m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m); return m.transform
old, new = load(H.parent/'candidate.py'), load(H/'candidate_r1.py')
T = {n: (F/f'{n}.metal').read_text() for n in ('daylight','clear_dusk','hardware','nocturnal','night')}
def refuses(fn, s, l):
    try: fn(s, l)
    except ValueError: return True
    return False
for n in ('daylight','clear_dusk'):
    assert new(T[n], n) == old(T[n], n) == (H.parent/f'out/{n}.metal').read_text()
for n in ('hardware','nocturnal','night'):
    assert new(T[n], n) is T[n]
for n in ('apple','post','future_lib',''):
    assert new('// other', n) == '// other'
assert refuses(old, '// other', 'future_lib')                      # reviewer finding reproduced
bad = [(T[n], l) for n in ('daylight','clear_dusk') for l in (n+'.metal', n.upper(), ' '+n, 'night')]
bad += [(T['daylight'],'clear_dusk'), (T['clear_dusk'],'daylight'), (T['daylight']+' ','daylight'),
        (new(T['daylight'],'daylight'),'daylight'), ('','daylight'), (None,'night'), (b'x','post'), ('x',None)]
for s, l in bad: assert refuses(new, s, l), l
naive = lambda s, l: s if l not in ('daylight','clear_dusk') else new(s, l)
assert naive(T['daylight'],'daylight.metal') == T['daylight']      # plain passthrough: F would run labelled B2
# Known limit: a changed target with a wrong name is indistinguishable from another library.
assert new(T['daylight']+' ', 'daylight.metal') == T['daylight']+' '
print('OK targets 2 byte-equal, passthrough 7, refused', len(bad), ', naive counterexample 1, known limit 1')
