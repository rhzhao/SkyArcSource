"""AN9 local audit. Run with python3 -B from the job directory. Read only already completed CSV runs."""
from pathlib import Path
import hashlib, csv, json, statistics as st, datetime as dt, collections as c
root=Path(__file__).resolve().parent
stock=root.parents[1]/'stock'
runs=stock/'run'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def armkey(n):return dict(BB='M03stable',AA='AA').get(n,n)
libs={k:{p.name:sha(p) for p in (stock/'proof'/k).glob('*.metal')} for k in ('AA','M03stable','MixM2','MixBelow','Reef217')}
index=root/'inventory-final.json'
if not index.is_file():
    selected={}
    for run in sorted(runs.iterdir()):
        if not (run/'ok').is_file():continue
        if any(x in run.name for x in ['Reef217','MixBelow','MixM2']) or run.name.startswith(('BBXvsXBB-time-','AA-time-')):
            selected[run.name]={n:sha(run/n) for n in ['ok','log','raw.csv','inputs.json','diff.csv']}
    index.write_text(json.dumps(dict(asof=dt.datetime.now().astimezone().isoformat(),runs=selected),indent=2))
inv=json.loads(index.read_text())
print('As of',inv['asof'])

control=c.defaultdict(list)
trials=[]
def quant(a,p):
    a=sorted(a); x=(len(a)-1)*p; i=int(x); return a[i]+(x-i)*(a[min(len(a)-1,i+1)]-a[i])
def show(x):return '-' if x is None else f'{x:.6f}'
def med(a):return st.median(a) if a else None
def ag(rows,arm,val):return [float(x[val]) for x in rows if x['arm']==arm]
for batch,digests in inv['runs'].items():
    path=runs/batch
    assert all(sha(path/n)==h for n,h in digests.items())
    meta=json.loads((path/'inputs.json').read_text())
    assert meta['aircraft']=='Arc07'
    spec,mode,q,ids,*suffix=meta['spec'].split(':')
    l,r=spec.split('XvsX') if 'XvsX' in spec else ('AA',spec)
    assert l==meta['base'] and libs[armkey(l)]==meta['control'] and libs[armkey(r)]==meta['sources']
    isctrl=l==r
    if isctrl and (meta['left_sea']!=meta['right_sea'] or meta['control']!=meta['sources']):raise ValueError(batch)
    data=read(path/'raw.csv')
    log=(path/'log').read_text()
    assert '1 passed' in log and ('2853x2007' if q=='2' else '1536x1081') in log
    assert '5038538 triangles' in log and 'M5 Pro' in log
    assert set(ids.split(','))=={x['id'] for x in data}
    def key(t):
        return tuple(t[n] for n in ['id','ms','weather','vis','lib','quality'])
    def group(t):
        p=(int(t['id'])-1)//14
        lib=t['lib']
        assert t['quality']==q and lib==('hardware' if q=='2' else ('daylight','clear_dusk','hardware','nocturnal')[p])
        return p,lib
    if not isctrl: print('\n',batch,meta['binary'][:12],len(data),'SEA',meta['left_sea'],meta['right_sea'])
    bypose=c.defaultdict(list)
    for i,t in enumerate(data,1):
        assert int(t['serial'])==i and t['pending']=='false' and t['weather']==t['vis']=='0'
        assert int(t['sea'])==meta['left_sea' if t['arm']=='A' else 'right_sea']
        assert int(t['skip'])<=int(t['sea'])
        bypose[key(t)].append(t)
    if mode!='time':
        diff=read(path/'diff.csv')
        for pair in ['AA','BB','AB','AB2']:
            rows=[t for t in diff if t['pair']==pair]
            print(' totals',pair,'n gt8 gt32 alpha peak',*[sum(int(t[v]) for t in rows) for v in ('n','gt8','gt32','alpha')],max(int(t['peak']) for t in rows))
        assert len(diff)==len(data)==4*len(bypose)
        groups=c.defaultdict(list)
        for t in diff:
            assert key(t) in bypose and ''.join(x['arm'] for x in bypose[key(t)])=='ABBA'
            groups[group(t)].append(t)
            if any(int(t[n]) for n in ('n','alpha','gt8','gt32','peak')): print('  NONZERO',*t.values())
        for (p,lib),g in sorted(groups.items()):
            ids=sorted({x['id'] for x in g})
            pairs=c.Counter((key(x),x['pair']) for x in g)
            assert set(pairs.values())=={1} and set(x['pair'] for x in g)=={'AA','BB','AB','AB2'}
            assert all((k,pair) in pairs for k in {key(x) for x in g} for pair in ('AA','BB','AB','AB2'))
            ms=sorted(int(x['ms']) for x in g)
            print(' ',p,lib,','.join(ids),len(g)//4,'poses',ms[0],ms[-1], 'ms', 'RGB n AA/BB/AB/AB2',*[sum(int(x['n']) for x in g if x['pair']==pr) for pr in ('AA','BB','AB','AB2')], 'peak',max(int(x['peak']) for x in g),'skip slots',sum(int(t['skip']) for t in data if t['id'] in ids))
        continue
    for k,v in bypose.items():
        p,lib=group(v[0])
        assert len(v)==128 and all(float(t['gpu_ms'])>0 for t in v)
        case=(*k,meta['binary'],l,meta['control'][lib+'.metal'],meta['left_sea'])
        blocks=[]
        for j in range(4):
            block=v[32*j:32*(j+1)]
            order=('ABBA','BAAB')[j%2]
            assert [(int(t['rep']),int(t['slot']),t['arm'],int(t['frame'])) for t in block]==[(j,i,a,f) for i,a in enumerate(order) for f in range(3,11)]
            heat={x['heat'] for x in block}
            slots=[med([float(t['gpu_ms']) for t in block[i:i+8]]) for i in range(0,32,8)]
            a,b=[med([y for u,y in zip(order,slots) if u==x]) for x in 'AB']
            drift=max(abs(slots[i]-slots[3-i])/min(slots[i],slots[3-i]) for i in (0,1))
            valid=(len(heat)==1 and drift<.10)
            h='/'.join(sorted(heat))
            rec=dict(job=batch,rep=j,heat=h,valid=valid,drift=drift,order=order,a=a,b=b,gain=a-b,frames=block)
            if valid and isctrl:control[case+(h,)].append(rec)
            if not isctrl:blocks.append(rec)
        if not isctrl:trials.append((batch,p,case,blocks))
for batch,p,case,bb in trials:
    good=[b for b in bb if b['valid']]
    heats={b['heat'] for b in good}
    ctr=control[case+(next(iter(heats)),)] if len(heats)==1 else []
    print('\n',batch,case[0],p,case[4],'rep:heat:drift%:pair_ms:valid',*[f"{x['rep']}:{x['heat']}:{x['drift']*100:.3f}:{x['gain']:+.6f}:{int(x['valid'])}" for x in bb])
    if not good: continue
    a,b,g=[med([x[k] for x in good]) for k in ['a','b','gain']]
    noise=max((abs(x['gain']) for x in ctr), default=None)
    print(' valid',len(good),'AA',len(ctr),'AAmax',show(noise),'threshold',show(max(noise,.03*a,.5) if noise is not None else None),'ctrl',sorted({x['job'] for x in ctr}))
    print(' A B paired(A-B) percent ABBA BAAB',*[show(v) for v in [a,b,g,g*100/a]+[med([x['gain'] for x in good if x['order']==o]) for o in ('ABBA','BAAB')]])
    frames=[t for x in good for t in x['frames']]
    for arm in 'AB':
        gpu=ag(frames,arm,'gpu_ms');cpu=ag(frames,arm,'encode_ms')
        print(' ',arm,len(gpu),'GPU95/99 cpu50/95',*[show(y) for y in [quant(gpu,.95),quant(gpu,.99),med(cpu),quant(cpu,.95)]], 'skips',int(sum(ag(frames,arm,'skip'))))
