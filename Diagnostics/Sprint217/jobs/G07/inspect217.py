from pathlib import Path
import csv,json,hashlib
from statistics import median as med
D=Path(__file__).resolve().parents[2]
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def save(p,rr):
    with Path(p).open('w') as f:
        w=csv.DictWriter(f,fieldnames=rr[0]);w.writeheader();w.writerows(rr)
ph={(x['job'],x['id']):x for x in rows(D/'ph0.csv')}
cal=rows(D/'cal2/blocks.csv')
out=[]; dif=[]
for key in ['city','detail','relief']:
    variant='MixPH3'+key+'_rt'
    for lib in 'hardware daylight clear_dusk nocturnal night'.split():
        a,b=[(D/'proof'/arm/(lib+'.metal')).read_text().splitlines() for arm in ('M03stable',variant)]
        for i,(u,v) in enumerate(zip(a,b),1):
            if u!=v:dif.append(dict(key=key,lib=lib,line=i,bb=u,probe=v))
        assert not ''.join(b[len(a):]).strip().replace('// PH3 DIAGNOSTIC ONLY '+key+'_rt','')
    for rev in [0,1]:
        job=(variant+'XvsXBB' if rev else 'BBXvsX'+variant)+'-stages-2-probe'
        p=D/'run'/job
        assert (p/'ok').exists()
        meta=json.loads((p/'inputs.json').read_text())
        for j,arm in enumerate(['M03stable',variant]):
            assert meta[['control','sources'][j^rev]]['hardware.metal']==hashlib.sha256((D/'proof'/arm/'hardware.metal').read_bytes()).hexdigest()
        raw=rows(p/'raw.csv')
        assert len(raw)==len(set(r['serial'] for r in raw))==64
        ix={r['serial']:r for r in raw}
        for s in rows(p/'stages.csv'):
            r=ix[s['repeat']]
            assert r['id']==s['id']
            for k,label in [('main','Survey and flight'),('mirror','Planar reflection')]:
                if s['stage']==label:
                    for j in ['f','v']:r[k+'_'+j]=s[j+'_ms']
        for n in ['27','20','21','28']:
            rr=[x for x in raw if x['id']==n]
            assert ''.join(x['arm'] for x in rr)=='AAAABBBBBBBBAAAA'
            assert all((x['lib'],x['quality'],x['sea'],x['skip'],x['pending'],x['weather'],x['vis'])==('hardware','2','1','0','false','0','0') for x in rr)
            h=''.join(sorted(set(x['heat'] for x in rr)))
            d=dict(key=key,id=n,ms=rr[0]['ms'],order=['ABBA','BAAB'][rev],heat=h,job=job)
            for k,field in [('gpu','gpu_ms'),('main_f','main_f'),('main_v','main_v'),('mirror_f','mirror_f'),('mirror_v','mirror_v'),('cpu','encode_ms')]:
                vs=[float(x[field]) for x in rr]
                slots=[med(vs[i:i+4]) for i in range(0,16,4)]
                a,b=med(vs[:4]+vs[12:]),med(vs[4:12])
                if rev:a,b=b,a
                d[k+'_BB']=a;d[k+'_P']=b;d[k]=a-b
                for j in [0,1]:
                    x,y=slots[j],slots[3-j]
                    d[k+['_outer','_inner'][j]]=100*abs(y-x)/min(x,y)
                if not rev:assert abs(a-b-float(ph[job,n][k+'_delta']))<0.00002
            d['valid']=int(len(h)==1 and max(d['gpu_outer'],d['gpu_inner'])<10)
            for tag in ['AA','BBXvsXBB']:
                noise=[abs(float(x['gain'])) for x in cal if x['job']==tag+'-time-2-clean' and x['exe']==meta['binary'] and x['id']==n and x['ms']==d['ms'] and x['heat']==h and x['valid']=='1' and x['lib']=='hardware' and x['weather']==x['vis']=='0']
                d[tag+'_max']=max(noise,default=None);d[tag+'_count']=len(noise)
            out.append({k:round(v,6) if isinstance(v,float) else v for k,v in d.items()})
            print(key,n,rev,h,d['valid'],*(round(d[k],3) if d[k]!=None else '-' for k in 'main_f gpu gpu_outer gpu_inner main_f_outer main_f_inner mirror_f AA_max BBXvsXBB_max'.split()))
save('blocks.csv',out);save('edits.csv',dif)
