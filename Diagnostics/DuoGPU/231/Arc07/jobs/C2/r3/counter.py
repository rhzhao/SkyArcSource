"""Review counterexamples against the kept old code and the r3 code. No device, inputs read-only."""
import ast, csv, importlib.util, json, statistics as st, tempfile
from pathlib import Path
import selftest_lib as lib
HERE = Path(__file__).resolve().parent
def mod(name, p):
    s = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
old, new = mod('old_upload', HERE.parent / 'upload.py'), mod('new_upload', HERE / 'upload.py')
# Run the actual source lines: old expressions from r2/audit.py, new function from r3/audit.py.
r2, r3 = (HERE.parent / 'r2/audit.py').read_text(), (HERE / 'audit.py').read_text()
def grab(text, start):
    line, = [l.strip() for l in text.splitlines() if l.strip().startswith(start)]; return line
old_pulse = grab(r2, 'pulses = ')
fn, = [n for n in ast.parse(r3).body if isinstance(n, ast.FunctionDef) and n.name == 'pending']
ns = {}; exec(compile(ast.Module([fn], []), 'audit.pending', 'exec'), ns); pending = ns['pending']
assert 'enc[len(enc) // 2]' in r2 and 'st.median(enc)' in r3
out = {}
v = [1., 2., 3., 10.]; out['median [1,2,3,10]'] = dict(old=sorted(v)[len(v) // 2], new=st.median(v)); assert out['median [1,2,3,10]'] == dict(old=3., new=2.5)
v = [5.]; assert sorted(v)[0] == st.median(v)
def both(states, i0):
    """Rows 10 ticks apart; window starts at row i0 and covers three rows."""
    rows = [dict(t=k * 10, s=s) for k, s in enumerate(states)]; q = rows[i0:i0 + 3]; chain = rows[i0 - 1:i0 + 3]
    e = dict(chain=chain, q=q, u=type('U', (), dict(HZ=1))); exec(old_pulse, e)
    return dict(old=e['pulses'], new=pending(rows, i0 * 10, i0 * 10 + 30))
cases = {'carried 1|1,0,1': ([0, 1, 1, 0, 1], 2, [20, 40][::-1], ([40], True)), 'new at edge 0|1,1,0': ([0, 0, 1, 1, 0], 2, [20], ([20], False)),
         'carried all 1|1,1,1': ([0, 1, 1, 1, 1], 2, [20], ([], True)), 'ends at edge 1|0,0,1': ([0, 1, 0, 0, 1], 2, [40], ([40], False))}
for k, (s, i, a, b) in cases.items():
    r = both(s, i); assert r['old'] == a and r['new'] == b, (k, r); out['pending ' + k] = dict(old=a, new=b[0], new_carried=b[1])
rows = [dict(t=k * 10, s=s) for k, s in enumerate([1, 0, 1])]; assert pending(rows, 0, 30) == ([20], None); out['pending without predecessor'] = dict(new=[20], new_carried=None)
def scan(m, d, base):
    a = m.analyse(d); return dict(warnings=a['warnings'], blocks=m.pair(m.analyse(base), a)['windows']['sub']['blocks'])
with tempfile.TemporaryDirectory(dir=HERE / 'tmp') as td:
    td = Path(td); base = lib.make(td, 'base'); same = lib.make(td, 'same')
    for d in (base, same): (d.parent / 'before.json').write_text('{"connection":"wired"}')
    assert scan(new, same, base) == dict(warnings=[], blocks=[])
    for name, meta, want in (('end thermal 1 to 2', dict(end_thermal=2), ['end thermal change', 'thermal >= 2']), ('end thermal 1 to 0', dict(end_thermal=0), ['end thermal change']),
            ('end battery 3 to 1', dict(end_battery_state=1), ['end battery change']), ('end low power', dict(end_low_power=1), ['low power']), ('end thermal missing', dict(end_thermal=None), ['end thermal unknown'])):
        d = lib.make(td, name.replace(' ', '-'), meta=meta); (d.parent / 'before.json').write_text('{"connection":"wired"}')
        a, b = scan(old, d, base), scan(new, d, base)
        assert a == dict(warnings=[], blocks=[]) and b['warnings'] == want and set(want) <= set(b['blocks']), (name, a, b); out[name] = dict(old=a, new=b)
(HERE / 'counter.json').write_text(json.dumps(out, indent=1) + '\n'); print('COUNTEREXAMPLES', len(out))
