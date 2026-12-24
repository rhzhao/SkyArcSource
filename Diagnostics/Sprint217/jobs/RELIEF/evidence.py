"""Read-only stage joins and candidate counter audit. No command submission or image decoding."""
import csv, hashlib, json, sys
from collections import defaultdict
from pathlib import Path
from statistics import median
J=Path(__file__).resolve().parent
D=J.parents[1]
def read(p):
    with p.open() as fh:
        return list(csv.DictReader(fh))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stages(p):
    raw=read(p/'raw.csv')
    assert (p/'ok').is_file()
    assert [int(r['serial']) for r in raw]==list(range(1,len(raw)+1))
    m=defaultdict(dict)
    for f in read(p/'stages.csv'):
        k=f['id'],f['repeat']
        assert f['stage'] not in m[k]
        m[k][f['stage']]=f
    assert set(m)=={(r['id'],r['serial']) for r in raw}
    out=[]
    for r in raw:
        rec=m[r['id'],r['serial']]
        main=rec['Survey and flight']
        mirror=rec.get('Planar reflection')
        assert not (mirror and int(r['skip']))
        if 'planar' in r: assert int(r['planar'])==int(bool(mirror))
        def time(row,key):
            return None if row is None else float(row[key+'_ms'])
        out.append(dict(**r,encoded=int(bool(mirror)),main_f=time(main,'f'),mirror_v=time(mirror,'v'),mirror_f=time(mirror,'f')))
    return out
def summary(name,rr):
    assert rr and len({r['quality'] for r in rr})==1
    num=lambda f:sum(int(r[f]) for r in rr)
    med=lambda f: round(median(r[f] for r in rr if r[f]!=None),5) if any(r[f]!=None for r in rr) else None
    return dict(set=name,n=len(rr),q=rr[0]['quality'],library=rr[0]['lib'],heat=','.join(sorted({r['heat'] for r in rr})),skips=num('skip'),planar=num('encoded'),mirror_v_ms=med('mirror_v'),mirror_f_ms=med('mirror_f'),main_f_ms=med('main_f'))
def audit_candidate(p):
    rr=read(p/'raw.csv')
    assert rr and (p/'ok').is_file()
    nora=(p/'run.json').exists()
    if nora:
        meta=json.loads((p/'run.json').read_text())
        assert not ':dark:' in meta['spec']
        assert meta['libs']['hardware.metal']==sha(D/'proof/M03stable/hardware.metal')
        assert [int(r['frame']) for r in rr]==list(range(-60,630))
    else:
        meta=json.loads((p/'inputs.json').read_text())
        assert meta['sources']['hardware.metal']==meta['control']['hardware.metal']==sha(D/'proof/M03stable/hardware.metal')
        assert meta['left_sea']==meta['right_sea']==1
    seen={}
    for i,r in enumerate(rr,1):
        assert r['lib']=='hardware' and r['quality']=='2' and int(r['serial'])==i
        assert int(r['proof' if nora else 'sea'])==1
        arm=r.get('arm','N')
        a=tuple(int(r[k]) for k in ('full217','relief217'))
        assert a in [(0,0),(1,0),(0,1)] and seen.setdefault(arm,a)==a
        f,c=a
        k,t=int(r['culled217']),int(r['tri217'])
        assert 0<=k<=48**2 and k<=t and bool(k)==bool(t)
        if f: assert int(r['skip'])==0
        if not c or int(r['skip']) or r.get('planar')=='0': assert k==0
    assert not any(a[1] for a in seen.values()) or 'RELIEF217 enclosed=true' in (p/'log').read_text()
    print(p.name,seen,'rows',len(rr),'frames-with-culls',sum(int(r['culled217'])>0 for r in rr))
def main():
    p=D/'run/Checked-stages-2-base'
    data=stages(p)
    hdr=json.loads((p/'inputs.json').read_text())
    assert hdr['control']['hardware.metal']==sha(D/'baseline/hardware.metal')
    assert hdr['sources']['hardware.metal']==sha(D/'proof/M03stable/hardware.metal')
    samples=[]
    for k in ['27','23','24','10','09','20','21','28']:
        for a in 'AB':
            rr=[r for r in data if r['id']==k and r['arm']==a]
            assert len(rr)==8 and all(r['sea']==str(int(a=='B')) for r in rr)
            samples.append(summary(k+'-'+a,rr))
    p=D/'nora/A-1-1-stages-fit2'
    data=stages(p)
    m=json.loads((p/'run.json').read_text())
    assert m['libs']['clear_dusk.metal']==sha(D/'baseline/clear_dusk.metal')
    assert m['route']==sha(D/'lab/graphics/src/apple/route/nora.rs')
    assert all(r['lib']=='clear_dusk' and r['proof']=='0' for r in data)
    assert [int(r['frame']) for r in data]==list(range(-60,630))
    for desc,a,b in [('lead',-60,0),('0m-proxy',0,221),('inland-proxy',221,392),('lake-proxy',392,539),('east-proxy',539,630)]:
        rr=[r for r in data if a<=int(r['frame'])<b]
        assert len(rr)==b-a
        samples.append(summary('Nora-A-'+desc,rr))
    w=csv.DictWriter(sys.stdout,fieldnames=list(samples[0]))
    w.writeheader()
    w.writerows(samples)
if __name__=='__main__':
    if len(sys.argv)==1:main()
    else:
        for arg in sys.argv[1:]:audit_candidate(Path(arg))
