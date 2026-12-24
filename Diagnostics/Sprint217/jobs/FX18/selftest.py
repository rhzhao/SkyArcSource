"""In-memory fixtures for the time parser, no actual device timings."""
import io, json
from copy import deepcopy
from audit import S, GRIDS, MASKS, M, inspect, timing, block

ref = S/'run/BBXvsXBB-photo-2-grid00hot'
cfg = json.loads((ref/'inputs.json').read_text())
log = (ref/'log').read_text().split('SEA 21 ')[0]
class Memory:
    def __init__(self,name,files):
        self.name,self.files = name,files
    def __truediv__(self,name): return Memory(name,self.files)
    def is_file(self): return self.name in self.files
    def read_text(self): return self.files[self.name]
    def open(self,*args,**kwargs): return io.StringIO(self.read_text())
    def iterdir(self): return iter(())

def fixture(m):
    key = f'grid{m}time'
    data = dict(log=log.replace('BOUND=00','BOUND='+m),ok=str(cfg['started']+20))
    data['inputs.json'] = json.dumps(dict(cfg,spec=f'BBXvsXBB:time:2:21:{key}'))
    data['verified.json'] = json.dumps(dict(candidate='BBXvsXBB',mode='time',mask=m,slots=16,grids=GRIDS,binary=cfg['binary']))
    for f in ('raw.csv','bound217.csv','diff.csv'):
        data[f] = (ref/f).read_text().splitlines()[0]+'\n'
    n = 0
    for rep,order in enumerate(['ABBA','BAAB']*2):
        for slot,arm in enumerate(order):
            select = m[int(arm=='B')]
            common = f'21,3600,0,0,hardware,2,{rep},{slot},{arm},'
            data['log'] += f'SEA 21 3600 {arm} {slot} skip=false\n'
            data['bound217.csv'] += common+f'{m},{select},{n+1},{n+8},1,0\n'
            for frame in range(3,11):
                n += 1
                data['raw.csv'] += common+f'{frame},{n},1,{20-int(select)},0.25,1234,false,1,0\n'
    data['log'] += '211 21 serial=128 5s\ntest result: ok. 1 passed\n'
    return Memory('BBXvsXBB-time-2-'+key,data)

def read(r): return inspect(r,cfg['sources'],{})
def result(bs): return [r for r in timing(bs) if r[1]=='21']
bs = [b for m in MASKS for b in read(fixture(m))[-1]]
assert len(bs)==16 and all(not b['invalid'] for b in bs)
assert all(len(r)==27 and r[10]=='signal_only' and r[12:19]==[20,19,1,5,M('.6'),1,1] for r in result(bs))
assert all(r[10]=='insufficient' for r in result(bs[:-2]))
for change,expected in [({'gain':1},'noise_or_mixed'),({'heat':'0'},'insufficient')]:
    altered=deepcopy(bs)
    altered[-1].update(change)
    assert all(r[10]==expected for r in result(altered))
for key,old,new in [('bound217.csv',',01,0,1,8,',',01,1,1,8,'),('raw.csv',',A,3,1,',',A,4,1,'),
                    ('raw.csv',',false,1,0',',true,1,0'),('log','M217_BOUND=01','M217_BOUND=10')]:
    run=fixture('01')
    run.files[key]=run.files[key].replace(old,new,1)
    try: read(run)
    except ValueError: continue
    raise AssertionError(key)
run=fixture('10')
del run.files['verified.json']
assert read(run)[0]['status']=='awaiting_verification'
frame=deepcopy(bs[4]['data'])
for r in frame[:8]: r[12]='22'
assert block('grid01time','21','01',0,frame)['invalid']=='drift'
frame[0][11]='0'
assert block('grid01time','21','01',0,frame)['invalid']=='heat+drift'
print('Synthetic fixtures only. Four masks, both orders, 10 sign, 10% drift boundary, heat, insufficient controls, equal noise, unverified, stale slot, frame, pending and wrong log checks passed.')
