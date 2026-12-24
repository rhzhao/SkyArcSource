"""Read only the 31 fixed diagnostic jobs captured in manifest. No timing or GPU work."""
from pathlib import Path
import hashlib, csv, json, math, statistics
from collections import Counter,defaultdict
here=Path(__file__).resolve().parent
D=here.parents[1]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def save(name, rows):
    with (here/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)
manifest=here/'manifest.json'
if not manifest.exists():
    names=['ok','inputs.json','raw.csv','stages.csv','log','diff.csv']
    manifest.write_text(json.dumps({p.parent.name:{x:digest(p.parent/x) for x in names} for p in sorted((D/'run').glob('*-stages-*/ok')) if p.parent.name=='Checked-stages-2-base' or 'MixPH' in p.parent.name},indent=2))
jobs=json.loads(manifest.read_text())
assert len(jobs)==31
stagenames={'Cloud volume':'cloud','Articulated aircraft sunlight':'solar','Planar reflection':'mirror','Survey and flight':'main','Edge AA and grade':'post','Condensation':'mist'}
frames=[];groups=defaultdict(list);binaries=set();arms={}
for job,hashes in jobs.items():
    p=D/'run'/job
    assert all(digest(p/k)==h for k,h in hashes.items())
    meta=json.loads((p/'inputs.json').read_text());binaries.add(meta['binary'])
    spec,mode,q,ids,kind=meta['spec'].split(':')
    left,right=spec.split('XvsX') if 'XvsX' in spec else ('AA',spec)
    assert left==meta['base'] and (mode,q)==('stages','2')
    for arm,key in [(left,'control'),(right,'sources')]:
        sig=meta[key]['hardware.metal']
        assert arms.setdefault('BB' if arm=='Checked' else arm,sig)==sig
    log=(p/'log').read_text()
    assert all(x in log for x in ['1 passed','hardware RT • 5038538 triangles','Apple M5 Pro 2853x2007','loaded hardware'])
    assert ('reference override hardware' in log)==(left!='AA')
    assert not read(p/'diff.csv')
    raw=read(p/'raw.csv');sr=read(p/'stages.csv');by=defaultdict(dict)
    assert len(raw)==16*len(ids.split(','))
    for row in sr:
        j=int(row['repeat']);label=stagenames[row['stage']]
        assert 1<=j<=len(raw) and row['id']==raw[j-1]['id'] and label not in by[j]
        times={}
        for k in 'vf':
            a=float(row[k+'_start_ms']);t=float(row[k+'_ms'])
            assert math.isfinite(a+t) and a>=0 and t>0
            times[k]=(a,a+t)
        by[j][label]=times
    for i,r in enumerate(raw):
        n=r['id'];j=i+1;slot=i//4%4;s=by[j];arm=r['arm']
        assert (n,int(r['serial']),r['rep'],arm,int(r['slot']),int(r['frame']))==(ids.split(',')[i//16],j,'0','ABBA'[slot],slot,3+i%4)
        assert [r[k] for k in ('weather','vis','quality','lib','pending')]==['0','0','2','hardware','false']
        assert int(r['sea'])==meta[('left' if arm=='A' else 'right')+'_sea']
        assert (r['skip']=='1')==(n in ('10','24') and arm=='B')
        assert len(s)<=12 and next(iter(s.values()))['v'][0]==0
        expected=set(stagenames.values())
        if n not in ('14','28'):expected.remove('mist')
        if n in ('09','23') or r['skip']=='1':expected.remove('mirror')
        assert set(s)==expected,(job,j,n,s)
        def dur(a,k='f'):
            if a in s:
                x,y=s[a][k];return round(y-x,5)
        def intersect(a,b,k):
            if a in s and b in s:
                x,y=s[a]['f'];w,z=s[b][k]
                return round(max(0,min(y,z)-max(x,w)),5)
        t=dict(job=job,id=n,ms=r['ms'],serial=j,arm=arm,variant=left if arm=='A' else right,heat=r['heat'],skip=r['skip'],gpu=float(r['gpu_ms']),main_v=dur('main','v'),main_f=dur('main'),mirror_f=dur('mirror'),mist_f=dur('mist'),cloud_f=dur('cloud'),mirrorF_mainV=intersect('mirror','main','v'),mistF_cloudF=intersect('mist','cloud','f'),mainF_postF=intersect('main','post','f'),last_minus_gpu=round(s['post']['f'][1]-float(r['gpu_ms']),6))
        assert t['gpu']>0 and float(r['encode_ms'])>0
        frames.append(t);groups[(job,n)].append(t)
assert len(binaries)==1
for n in {f['id'] for f in frames}:assert len({f['ms'] for f in frames if f['id']==n})==1
save('frames.csv',frames)
summary=[]
for (job,n),rows in groups.items():
    med=lambda rs,col:statistics.median(x[col] for x in rs)
    a,b,c=rows[:4],rows[4:12],rows[12:]
    rec=dict(job=job,id=n,heat=''.join(x['heat'] for x in rows),gpu_end1=med(a,'gpu'),gpu_end2=med(c,'gpu'))
    slots=[med(rows[j:j+4],'gpu') for j in range(0,16,4)]
    rec['drift_pct']=100*max(abs(slots[x]-slots[y])/min(slots[x],slots[y]) for x,y in ((0,3),(1,2)))
    for k in ['gpu','main_f','mirror_f','mist_f','cloud_f','mirrorF_mainV','mistF_cloudF']:
        for arm,rs in [('A',a+c),('B',b)]:rec[k+arm]=round(med(rs,k),6) if rs[0][k]!=None else None
    summary.append(rec)
save('summary.csv',summary)
print(len(frames),len(groups),binaries)
for k in ['mirrorF_mainV','mistF_cloudF','mainF_postF','last_minus_gpu']:
    vals=[r[k] for r in frames if r[k] is not None]
    print(k,len(vals),sum(x>0 for x in vals),min(vals),statistics.median(vals),max(vals))
print('mixed',[(r['job'],r['id'],r['heat']) for r in summary if len(set(r['heat']))>1])
print('drift',sum(r['drift_pct']>=10 for r in summary))
for n in ('27','20','21','28','13','06','07','14'):
    rows=[x for x in frames if x['id']==n]
    print(n,[(k,min(x[k] for x in rows),statistics.median(x[k] for x in rows),max(x[k] for x in rows)) for k in ['mirrorF_mainV','mistF_cloudF'] if rows[0][k]!=None])
