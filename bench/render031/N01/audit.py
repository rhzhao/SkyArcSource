"""Offline N01 review. Python 3 standard library, without -O. No test execution."""
from pathlib import Path
from collections import Counter, defaultdict
from statistics import median as med, mean
from itertools import combinations
from math import ceil, sqrt
import csv, hashlib, json, struct, ctypes, sys

D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
K=Path(__file__).resolve().parent.parent
C=D/'cal'
if not __debug__ or len(sys.argv)!=2 or not sys.argv[1].isalnum():
    raise SystemExit('Use python3 -B audit.py NEW_ALPHANUMERIC_DIRECTORY')
O=D/'jobs/N01'/sys.argv[1]
O.mkdir()
def read(p):
    with p.open() as f: return list(csv.DictReader(f))
def dump(name,rows):
    with (O/(name+'.csv')).open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def pct(a,k): return sorted(a)[ceil(len(a)*k/100)-1]
def count(a): return '|'.join('%s=%s'%i for i in sorted(Counter(a).items()))
def ns(s):
    sec,f=s.split('.')
    assert len(f)==9
    return int(sec)*10**9+int(f)
def key(r): return r['test']+'_'+r['n']
def groups(xs,fn):
    g=defaultdict(list)
    for x in xs:g[fn(x)].append(x)
    return g

# Derive the fixture analytically, no replay. Spread permutation is bijective,
# each offset pattern (bits 1..8) has 8 hit cells x 64 jitter positions.
N=2**18
cells=[c for c in range(4096) if (c%64+c//64)%2==0]
assert all(c//2==i for i,c in enumerate(cells))
assert 2654435761%2==1 and Counter((c>>1)%256 for c in cells)==Counter({i:8 for i in range(256)})
spread=[sqrt(4+(.089*((c>>1&15)-7))**2+(.089*((c>>5&15)-7))**2) for c in range(512)]
assert max(spread)<2.36 and .084 < (.98-(.5+.084))/2
ideal={'Coherent':sqrt(4+.05**2+.15**2)*N/2,'Spread':mean(spread)*N/2}
# Reproduce one unchecked ALU vector and a different value with identical fold.
fma=ctypes.CDLL(None).fmaf
fma.argtypes=[ctypes.c_float]*3
fma.restype=ctypes.c_float
def bits(x):return struct.unpack('I',struct.pack('f',x))[0]
def flt(x):return struct.unpack('f',struct.pack('I',x))[0]
def fold(v):return ((v[0]<<32)|v[1])^((v[2]<<13)|v[3])
seed=0x1c104217
x=[(a&65535)/65536 for a in (1^seed,73,1<<21,0x9e3779b9+seed)]
for _ in range(256):
    x=[fma(a,b,c) for a,b,c in zip(x[1:]+x[:1],[.99891,.99875,.99831,.99901],[.001117,.001391,.001709,.000793])]
v=list(map(bits,x))
w=v.copy()
w[2]^=1<<16
assert fold(v)==fold(w) and 0<flt(w[2])<1.6 and abs(x[2]-flt(w[2]))>1e-5
print('ALU i=1',v,w,x[2],flt(w[2]),hex(fold(w)), 'checked vectors',len(range(0,N,239)))
print('analytic ray sums',ideal, 'max distance',max(spread))
src=(D/'proof/AA/hardware.metal').read_text()
raw=src[src.index('metal::float2 nativeAny('):src.index('metal::float4 material(\n    float index_2,')]
assert all(raw in (D/'proof/AA'/f).read_text() for f in ('clear_dusk.metal','daylight.metal'))
expected=(K/'M01/meter.metal').read_text().replace('// NATIVE217',raw)
assert sha(K/'M01/meter.rs')==sha(D/'meter/graphics/src/apple/meter.rs')
tests=[('empty',0),('nop',1),('nop',N),('writes',N),('alu',N)]
tests += [(op,n) for n in (2**16,2**22) for op in ('contiguous','scattered','texlin','texrand')]
tests += [(op+s,N) for s in ideal for op in ('any','closest','narrow')]
events=[json.loads(line) for line in (D/'timeline.jsonl').read_text().splitlines() if line.endswith('}')]
starts=[e for e in events if e['event']=='start']
ends={(e['pid'],tuple(e['argv'])):e['at'] for e in events if e['event']==0}
def end(e):return ends[e['pid'],tuple(e['argv'])]
runs={};slots=[];summary=[];allrows=[];obs=[];over=[];manifest=[]
for p in sorted(C.iterdir()):
    if not p.is_dir():continue
    if not (p/'ok').exists() or not (p/'samples.csv').is_file() or not (p/'samples.csv').stat().st_size:
        print('excluded',p.name);continue
    tag=p.name
    e,=[e for e in starts if 'M01/test.sh' in e['argv'] and tag in e['argv']]
    a=e['argv'];binname=a[-3]; reps=int(a[-1])
    mode=int((p/'mode').read_text().strip().split('=')[1]) if (p/'mode').exists() else 0
    assert (binname=='meter2' and mode==0) or 'METER_ISOLATED='+str(mode) in a
    family='early' if binname=='meter2' else 'iso' if tag.startswith('iso') else 'mode'+str(mode)
    log=(p/'log').read_text()
    assert '1 passed' in log and 'Apple M5 Pro triangles=4096' in log
    (bs,bp),(ms,mp)=[s.split(maxsplit=1) for s in (p/'sources.sha256').read_text().splitlines()]
    assert Path(bp).name==binname and sha(p/'meter.metal')==ms and (p/'meter.metal').read_text()==expected
    rows=read(p/'samples.csv')
    assert len(rows)==19*(1+4*reps)
    heat=count(r['thermal0']+r['thermal1'] for r in rows)
    manifest.append(dict(tag=tag,family=family,thermal=heat,start=e['local'],elapsed=end(e)-e['at'],bin=binname,recorded_bin_sha=bs,metal_sha=ms,csv_sha=sha(p/'samples.csv'),rows=len(rows)))
    runs[tag]=e
    last=-1
    for k in range(1+4*reps):
        b=(k-1)//4; s=(k-1)%4 if k else 0
        order='W' if k==0 else 'BAAB' if b%2 else 'ABBA'
        part=rows[k*19:k*19+19]; direction=order[s]
        assert [(r['test'],int(r['n'])) for r in part]==(tests[::-1] if direction=='B' else tests)
        for j,r in enumerate(part):
            assert (int(r['block']),int(r['slot']),r['order'])==(b,s,order)
            test=r['test'];n=int(r['n']);ray=test.endswith(tuple(ideal))
            size=0 if test in ('empty','nop') else n*16
            assert list(map(int,[r[f] for f in ('reads','writes','host_verified','loops','hits')]))==[0 if ray or test=='writes' else size,size,int(size>0),256 if test=='alu' else 1,N//2 if ray else 0]
            if ray:
                ref=ideal['Spread' if test.endswith('Spread') else 'Coherent']
                assert abs(float(r['sum_hit_m'])-ref)/(N//2)<1e-5
            else:assert float(r['sum_hit_m'])==0
            assert 0<=float(r['max_error'])<1e-5
            lo,hi=ns(r['gpu_start']),ns(r['gpu_end'])
            assert hi>=lo>0 and abs(hi-lo-float(r['gpu_ms'])*1e6)<1.2
            assert test=='empty' or hi>lo
            r.update(tag=tag,family=family,lo=lo,hi=hi,us=float(r['gpu_ms'])*1000,dir=direction,line=2+k*19+j)
            allrows.append(r)
            if k:obs.append(r)
        assert min(r['lo'] for r in part)>=last
        last=max(r['hi'] for r in part)
        if not k: continue
        total=union=0;edge=0
        for r in sorted(part,key=lambda r:r['lo']):
            total+=r['hi']-r['lo'];union+=max(0,r['hi']-max(edge,r['lo']));edge=max(edge,r['hi'])
        touched=set();adj=inv=pairs=0
        for u,t in combinations(part,2):
            d=min(u['hi'],t['hi'])-max(u['lo'],t['lo'])
            if d>0:
                touched.update([key(u),key(t)]);pairs+=1;adj+=int(t['line']==u['line']+1)
                over.append(dict(tag=tag,block=b,slot=s,dir=direction,line1=u['line'],line2=t['line'],first=key(u),second=key(t),overlap_ns=d,end_delta_ns=t['hi']-u['hi']))
            inv+=int(t['hi']<u['hi'])
        for r in part:r['overlap']=key(r) in touched
        slots.append(dict(family=family,tag=tag,block=b,slot=s,dir=direction,pairs=pairs,adj=adj,inversions=inv,touched=len(touched),total_us=total/1000,union_us=union/1000,excess_us=(total-union)/1000))
dump('runs',manifest);dump('slots',slots);dump('overlap',over)
print('counts',len(runs),len(allrows),len(obs),count(r['thermal0']+r['thermal1'] for r in obs))
for fam,xx in groups(slots,lambda x:x['family']).items():
    print(fam,len(xx),sum(x['pairs']>0 for x in xx),{i:sum(x[i] for x in xx) for i in ('pairs','adj','inversions','touched','excess_us','total_us')})
for f in ('mode0','mode1','iso','early'):
    print(f,count(r['thermal0']+r['thermal1'] for r in obs if r['family']==f))
for (fam,tag,op),rs in groups(obs,lambda r:(r['family'],r['tag'],key(r))).items():
    y=[r['us'] for r in rs]
    summary.append(dict(family=fam,tag=tag,op=op,heat=count(r['thermal0']+r['thermal1'] for r in rs),n=len(rs),overlap=sum(r['overlap'] for r in rs),zero=y.count(0),gpu_us=med(y),a_us=med(r['us'] for r in rs if r['dir']=='A'),b_us=med(r['us'] for r in rs if r['dir']=='B'),p95_us=pct(y,95),submit_us=med(float(r['submit_us']) for r in rs),wall_us=med(float(r['submit_to_complete_ms'])*1000 for r in rs),max_err=max(float(r['max_error']) for r in rs),signature=count(r['signature'] for r in rs)))
dump('per_run',summary)
for op,xx in groups(allrows,key).items():
    print(op,count(r['signature'] for r in xx),max(float(r['max_error']) for r in xx),count(r['sum_hit_m'] for r in xx))
bytag=groups(summary,lambda r:r['tag'])
lookup={(r['tag'],r['op']):r for r in summary}
mode_tags=sorted((t for t in runs if t.startswith('mode')),key=lambda t:runs[t]['at'])
assert [int(t.split('_')[1]) for t in mode_tags]==list(range(1,13))
assert ''.join(t[4] for t in mode_tags)=='1001'*3
modeout=[]
for op,xx in groups(summary,lambda r:r['op']).items():
    row=dict(op=op)
    for f in ('mode1','mode0','iso','early'):
        g=[r for r in xx if r['family']==f]
        for field in ('gpu_us','a_us','b_us','submit_us','wall_us'):
            row[f+'_'+field]=med(r[field] for r in g)
        row[f+'_zeros']=sum(r['zero'] for r in g)
        row[f+'_AgtB']=sum(r['a_us']>r['b_us'] for r in g)
        row[f+'_touch']=sum(r['overlap'] for r in g)
    for i in range(3):
        a,b,c,d=[lookup[t,op]['gpu_us'] for t in mode_tags[i*4:i*4+4]]
        row['batch_minus_isolated_'+str(i)]=(b+c-a-d)/2
    modeout.append(row)
dump('modes',modeout)

# Brackets are independently launched processes. Other serialized jobs may intervene.
brackets=[]
for i in range(3):
    brackets.append(('series'+str(i),'before'+str(i),'after'+str(i),['A:'+s+':time:series'+str(i) for s in ('1:1','0:1','1:2','0:2')],'series'))
for t in sorted(runs,key=lambda x:runs[x]['at']):
    if t.startswith('iso') and t.endswith('lo'):
        name=t[3:-2]; hi=t[:-2]+'hi'
        if hi not in runs:
            print('unpaired',t);continue
        m=json.loads((D/'blocks'/(name+'.json')).read_text())
        brackets.append((name,t,hi,m['specs'],'same' if m['x']==m['y'] else 'cross'))
frames={};flights=[];br=[];deltas=[];pair_stats=[];cuts=[]
libs={x:{f.name:sha(f) for f in (D/'proof'/p).glob('*.metal')} for x,p in [('A','AA'),('B','M03stable')]}
route=sha(D/'repro/graphics/src/apple/route/nora.rs')
windows={'all':(0,630),'start':(0,6),'onset':(6,15),'steady':(15,630),'west':(186,216),'dome':(258,288),'lake':(429,459),'east':(489,519),'over':(534,564),'exit':(564,630)}
def flight(spec):
    if spec in frames:return frames[spec]
    p=D/'nora'/spec.replace(':','-')
    m=json.loads((p/'run.json').read_text());key0,day,q,mode,tag=spec.split(':')
    assert (p/'ok').exists() and m['spec']==spec and m['aircraft']=='Arc07' and not m.get('options')
    assert m['route']==route and m['libs']==libs[key0]
    rs=read(p/'raw.csv');assert [int(r['frame']) for r in rs]==list(range(-60,630))
    lib='hardware' if q=='2' else 'daylight' if day=='0' else 'clear_dusk'
    assert all(r['period']==day and r['quality']==q and r['gear']=='0' and r['lib']==lib and 0<float(r['gpu_ms'])<float('inf') for r in rs)
    log=(p/'log').read_text()
    assert 'hardware RT' in log and ('2853x2007' if q=='2' else '1536x1081') in log
    assert all(r['proof']==str(int(key0=='B')) for r in rs)
    frames[spec]=rs[60:]
    flights.append(dict(spec=spec,exe=m['exe'],route=m['route'],lib_sha=m['libs'][lib+'.metal'],file_sha=sha(p/'raw.csv'),preheat=count(r['heat'] for r in rs[:60]),heat=count(r['heat'] for r in rs[60:]),pending=count(r['pending'] for r in rs[60:]),planar=count(r['planar'] for r in rs[60:])))
    for label,(a,b) in windows.items():
        data=[float(r['gpu_ms']) for r in rs[60+a:60+b]]
        cuts.append(dict(spec=spec,window=label,n=len(data),gpu_mean=mean(data),p95=pct(data,95),p99=pct(data,99),max_30_mean=max((mean(data[k:k+30]) for k in range(len(data)-29)),default=''),max_allocated=max(int(r['allocated']) for r in rs[60+a:60+b])))
    return frames[spec]
def compare(label,specs):
    data=[flight(t) for t in specs]
    assert len({f['exe'] for f in flights if f['spec'] in specs})==1
    names='frame t x y z cx cy cz speed agl bank throttle gear lib quality period'.split()
    for window,(a,b) in windows.items():
        kept=[];reasons=Counter()
        for i in range(a,b):
            rows=[r[i] for r in data]
            cause=next((x for x in names+['heat','pending','planar','skip'] if len({r[x] for r in rows})>1),None)
            if cause:reasons[cause]+=1
            else:kept.append([float(r['gpu_ms']) for r in rows])
        row=dict(group=label,window=window,specs='|'.join(specs),n=len(kept),total=b-a,excluded=str(dict(reasons)),first_last_ms='',BA_ms='',positions_ms='')
        if kept:
            means=list(map(mean,zip(*kept)))
            row.update(first_last_ms=means[-1]-means[0],positions_ms='|'.join('%.6f'%x for x in means))
            if len(specs)==4:
                order=label[-4:]
                row['BA_ms']=sum(x*(1 if s=='B' else -1) for x,s in zip(means,order))/2
        pair_stats.append(row)
for label,lo,hi,specs,kind in brackets:
    t0,t1=runs[lo],runs[hi]
    between=starts[starts.index(t0)+1:starts.index(t1)]
    assert [e['argv'][-1] for e in between if e['argv'][-1] in specs]==specs
    interleaved=[e['argv'][-1] for e in between if e['argv'][-1] not in specs]
    for u,t in zip([t0]+between,between+[t1]):
        if (u['pid'],tuple(u['argv'])) in ends:assert end(u)<=t['at']
    data=[flight(t) for t in specs]
    h0,h1=[{r['thermal0'] for r in allrows if r['tag']==tag}|{r['thermal1'] for r in allrows if r['tag']==tag} for tag in (lo,hi)]
    hflight={r['heat'] for rr in data for r in rr}
    pre={r['heat'] for spec in specs for r in read(D/'nora'/spec.replace(':','-')/'raw.csv')[:60]}
    stable=len(h0|h1|hflight|pre)==1
    clean=stable and not interleaved and lo.startswith('iso')
    br.append(dict(block=label,kind=kind,lo=lo,hi=hi,h0=''.join(sorted(h0)),h1=''.join(sorted(h1)),flights_heat=';'.join(count(r['heat'] for r in rr) for rr in data),gap_s=t1['at']-end(t0),other='|'.join(interleaved),stable=stable,clean=clean))
    if kind!='series':compare(label,specs)
    print(label,stable,clean,interleaved)
    for op in (r['op'] for r in bytag[lo]):
        u,t=lookup[lo,op],lookup[hi,op]
        deltas.append(dict(block=label,kind=kind,stable=stable,clean=clean,op=op,lo_us=u['gpu_us'],hi_us=t['gpu_us'],delta_us=t['gpu_us']-u['gpu_us'],delta_A=t['a_us']-u['a_us'],delta_B=t['b_us']-u['b_us']))
for key0 in ('1:1','0:1','1:2','0:2'):
    compare('series'+key0,['A:'+key0+':time:series'+str(i) for i in range(3)])
compare('base',['A:1:1:time:base01','A:1:1:time:base02'])
for order in ('ABBA','BAAB'):
    compare('initial'+order,[f'{key0}:1:1:time:initial{order}{i+1}' for i,key0 in enumerate(order)])
dump('brackets',br);dump('deltas',deltas);dump('flights',flights);dump('windows',cuts);dump('matched',pair_stats)
print('flights',len(flights),'heat',count(r['heat'] for rr in frames.values() for r in rr))
for op,xx in groups([r for r in deltas if r['clean']],lambda r:r['op']).items():
    print(op,len(xx),*(sum(r[v]>0 for r in xx) for v in ('delta_us','delta_A','delta_B')), 'both+',sum(min(r['delta_A'],r['delta_B'])>0 for r in xx),'both-',sum(max(r['delta_A'],r['delta_B'])<0 for r in xx),'delta',*[round(r['delta_us'],2) for r in xx])

# Non-empty writes only, same scope across experiments, preserve CSV order for inversion counts.
nonempty=[]
for (tag,b,s),part in groups(obs,lambda r:(r['tag'],r['block'],r['slot'])).items():
    rr=[r for r in part if int(r['writes'])]
    assert len(rr)==16
    def overlap(u,t):return min(u['hi'],t['hi'])-max(u['lo'],t['lo'])
    pairs=[(u,t) for u,t in combinations(rr,2) if overlap(u,t)>0]
    touched={key(r) for pair in pairs for r in pair}
    nonempty.append(dict(tag=tag,family=rr[0]['family'],block=b,slot=s,dir=rr[0]['dir'],pairs=len(pairs),touched=len(touched),adjacent=sum(overlap(u,t)>0 for u,t in zip(rr,rr[1:])),end_reversals=sum(t['hi']<u['hi'] for u,t in zip(rr,rr[1:])),longest_ns=max([0]+[overlap(u,t) for u,t in pairs])))
dump('nonempty',nonempty)
for fam,xx in groups(nonempty,lambda r:r['family']).items():
    print('nonempty',fam,len(xx),sum(r['longest_ns']>100000 for r in xx),{k:sum(r[k] for r in xx) for k in ('pairs','touched','adjacent','end_reversals')})
print('written',count(r['thermal0']+r['thermal1'] for r in obs if int(r['writes'])),sum(int(r['writes']) for r in obs))
for f in ('mode1','mode0','iso'):
    for op in ('empty_0','nop_1','nop_262144','writes_262144'):
        rr=[r for r in obs if key(r)==op and r['family']==f]
        print('control',f,op,*[(round(med(a),4), round(pct(a,95),4)) for a in ([r['us'] for r in rr],[float(r['submit_us']) for r in rr],[1000*float(r['submit_to_complete_ms']) for r in rr])])
for suffix in ideal:
    for direc in ('a_us','b_us'):
        for op in ('any','narrow'):
            dd=[lookup[tag,op+suffix+'_262144'][direc]-lookup[tag,'closest'+suffix+'_262144'][direc] for tag in runs if tag.startswith(('mode1','iso'))]
            print(suffix,direc,op,'vs closest',len(dd),sum(d>0 for d in dd),round(med(dd),3),round(min(dd),3),round(max(dd),3))
assert len({r['recorded_bin_sha'] for r in manifest})==2
assert len({r['metal_sha'] for r in manifest})==1
print('source_sha',[(p.name,sha(p)) for p in [K/'M01/meter.rs',C/'meter2.rs',K/'N01/audit.py']])
print('same-code order test',[(r['group'],r['BA_ms']) for r in pair_stats if 'same' in r['group'] and r['window']=='all'])
for irregular,linear in [('scattered','contiguous'),('texrand','texlin')]:
    for n in ('65536','4194304'):
        for direc in ('a_us','b_us'):
            dd=[lookup[tag,irregular+'_'+n][direc]-lookup[tag,linear+'_'+n][direc] for tag in runs if tag.startswith(('mode1','iso'))]
            print(irregular,n,direc,'vs linear',len(dd),sum(d>0 for d in dd),round(med(dd),3),round(min(dd),3),round(max(dd),3))
for fam in ('mode0','mode1','iso','early'):
    print(fam,'rows overlapping any other CB, writes only',sum(r['overlap'] for r in obs if r['family']==fam and int(r['writes'])))
print('CSV digest tally',len({r['csv_sha'] for r in manifest}))
