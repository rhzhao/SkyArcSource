"""Reproduce archived checks and inject faults only in memory. Run from jobs/E2."""
import contextlib
import copy
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import random
from unittest.mock import patch
import independent as e

ROOT = Path('/Volumes/SkyArcStorage')
OLD = ROOT / 'Diagnostics/DuoGPU/227/OldTown'
ARCHIVE = ROOT / 'Deliveries/DuoGPU227/SHA256SUMS'
DATA = sorted((OLD/'runs').glob('r3-*/data'))
e.check(len(DATA) == 4, 'four archived legs')
catalog = {b:a for a,b in (line.split('  ',1) for line in ARCHIVE.read_text().splitlines())}
files = [p/name for p in DATA for name in (*e.CSV_NAMES, 'nora219.json')]
files += [OLD/'results/windows.csv', OLD/'R2/pins.json', OLD/'R2/daylight.metal',
          OLD/'R2/clear_dusk.metal']
for f in files:
    e.check(hashlib.sha256(f.read_bytes()).hexdigest() == catalog[str(f)], str(f))
print('archive_sha256_checks',len(files))
ref = list(csv.DictReader((OLD/'results/windows.csv').read_text().splitlines()))
e.check(len(ref) == 16, 'reference length')
checks = 0
for data in DATA:
    ob = {}
    e.audit(data, ob)
    e.check(ob['ok'], ob)
    for cut in ob['cuts']:
        compare, = [row for row in ref if row['name']==data.parent.name
                    and int(row['cut_ms'])==cut['cut_ms']]
        for k in ('frames', 'worst', 'first_min_serial', 'longest_ms', 'p95_ms', 'p99_ms', 'fps'):
            e.check(math.isclose(cut[k], float(compare[k]), abs_tol=0.000000001, rel_tol=0), k)
            checks += 1
    for key, other in [('rows','rows'), ('pre','preroll'), ('town_gpu_ms','town_gpu'), ('town_fps','town_fps')]:
        e.check(math.isclose(ob[key], float(compare[other]), abs_tol=0.000000001, rel_tol=0), key)
        checks += 1
    for key in ('heat', 'battery'):
        e.check(ob[key] == json.loads(compare[key]), key)
        checks += 1
    e.check(ob['actual'] == compare['arm'], 'actual')
    checks += 1
    print(data.parent.name, 'raw',ob['rows'],'formal',ob['cuts'][0]['frames'],
          't>=1', ob['cuts'][2], 'town_gpu_ms',ob['town_gpu_ms'])
print('reference_checks', checks)

# Check exact endpoint rules and against a dense, exhaustive oracle at 1/8 s.
def fixture(values):
    return [e.Frame(i+1, stamp*e.HZ//8, (stamp+1)*e.HZ//8, 10)
            for i,stamp in enumerate(values)]
rng = random.Random(228)
oracle_checks = 0
for i in range(300):
    stamps = sorted({0, 120} | set(rng.sample(range(1,120), rng.randint(5,100))))
    cut = rng.choice((0,500,1000,2000))
    selected = [t for t in stamps if t >= cut//125]
    if len(selected)<3 or selected[-1]-selected[0]<8:
        continue
    exhaustive = min(sum(i < t <= i+8 for t in selected)
                     for i in range(selected[0], selected[-1]-7))
    w=e.window(fixture(stamps), cut)
    e.check(exhaustive == w['worst'] and w['frames']==len(selected), 'sliding oracle')
    oracle_checks += 1
print('dense_oracle_checks', oracle_checks)
e.check(e.window(fixture([0,4,8,12,16]),0)['worst']==2,'right-closed')
e.check(e.window(fixture([0,8,16,25]),0)['worst']==0,'empty full second')
boundary=e.window(fixture([0,8,12,16,20,24,168]),1000)
e.check((boundary['frames'],boundary['fps'],boundary['longest_ms'])==(5,2,500),'two endpoints')
print('boundary_checks',3)

# A failed argument must not consume the next valid flight.
buffer=io.StringIO()
with contextlib.redirect_stdout(buffer):
    status=e.main(['relative', str(DATA[0]),str(OLD/'runs/r2-F/data')])
e.check(status == 1 and [json.loads(s)['ok'] for s in buffer.getvalue().splitlines()] ==
        [False,True,False], 'line framing')
print('mixed_batch_order','ok')

raw = e.read(DATA[1])
negative = 0
def reject(change, fragment):
    global negative
    m, streams = raw
    m = copy.deepcopy(m)
    f,n,r = [rows.copy() for rows in streams]
    for rows in f,n,r:
        rows[-1]=rows[-1].copy()
    change(m,f,n,r)
    out={}
    try:
        with patch.object(e, 'read', return_value=(m,(f,n,r))):
            e.audit(DATA[1], out)
    except ValueError as ex:
        e.check(fragment in str(ex), (str(ex), fragment))
    else:
        e.check(not out['ok'] and fragment in str(out['exclude']), (fragment,out))
    negative+=1

reject(lambda m,f,n,r:n[-1].update(serial='1'),'serial')
reject(lambda m,f,n,r:r[-1].update(library='3'),'route arm')
reject(lambda m,f,n,r:r[-1].update(library_sha256='f'*64),'route arm')
reject(lambda m,f,n,r:r[-1].update(actual='A'),'route arm')
reject(lambda m,f,n,r:r[-1].update(library_origin='A'),'route arm')
reject(lambda m,f,n,r:m['lab'].update(actual='A'),'actual')
reject(lambda m,f,n,r:m['lab'].update(seal='0'*16),'generation')
reject(lambda m,f,n,r:n[-1].update(aircraft='INVALID'),'aircraft')
reject(lambda m,f,n,r:f[-1].update(present_s=f[-2]['present_s']),'presentation')
reject(lambda m,f,n,r:f[-1].update(present_s='0'),'callback')
reject(lambda m,f,n,r:n[-1].update(present_seen='0'),'callback')
reject(lambda m,f,n,r:n[-1].update(submit_s=n[-2]['submit_s']),'submit')
reject(lambda m,f,n,r:f[-1].update(gpu_end_s='NaN'),'clock')
reject(lambda m,f,n,r:f[-1].update(interrupted='1'),'config')
reject(lambda m,f,n,r:f[-1].update(period='1'),'config')
reject(lambda m,f,n,r:f[-1].update(thermal='2'),'thermal')
reject(lambda m,f,n,r:m.update(end_thermal=0),'thermal')
reject(lambda m,f,n,r:m.update(end_battery_state=0),'power')
reject(lambda m,f,n,r:m.update(model='INVALID'),'Duo')
reject(lambda m,f,n,r:(f[-1].update(t='22.00000'),n[-1].update(t='22.00000')),'route gap')
reject(lambda m,f,n,r:f[-1].update(scene='INVALID'),'marker')
orig_get=Path.read_bytes
def altered(path):
    return orig_get(path) + (b' ' if path.name=='flight.csv' else b'')
try:
    with patch.object(Path,'read_bytes',altered):
        e.read(DATA[1])
except ValueError as ex:
    e.check(str(ex)=='CRC flight.csv', ex)
    negative+=1
else:
    raise AssertionError('CRC')
print('faults_rejected', negative)

# Metadata wiring only. No synthetic rows are assigned a performance score.
m = copy.deepcopy(raw[0])
m['period'] = 1
out = {}
route = e.identity(m, out)
e.check(route['library'] == '3' and route['library_sha256'] == e.F227[3], 'dusk identity')
lab = m['lab']
lab['libs']['hardware'].update(origin='A', sha256=e.BASE[1], note='missing')
lab.update(actual='F*', partial='missing')
lab['seal'] = e.generation(lab)
route = e.identity(m, out)
e.check(route['actual'] == 'F*' and out['fallback_elsewhere']==['hardware'], 'partial identity')
lab['libs']['clear_dusk'].update(origin='A', sha256=e.BASE[3], note='missing')
lab['seal'] = e.generation(lab)
try:
    e.identity(m, {})
except ValueError as ex:
    e.check(str(ex)=='fallback clear_dusk', ex)
else:
    raise AssertionError('selected fallback')
print('metadata_only_dusk_and_partial_checks',3)
