"""Per-flight explanatory profile, using independent raw presentation times."""
from explain import *
import bisect
def collect(name):
    d=P/'runs'/name/'data'
    proof=d.parent/'record.json'
    r=load(P/'results'/(name+'.json'))
    require(r['record']==sha(proof) and r['mode']=='nora','profile source')
    require(all(sha(d.parent/key)==sig for key,sig in load(proof)['hashes'].items()),'profile contents')
    records=rows(d/'flight.csv');ns=rows(d/'nora.csv')
    pts=[(score.tick(x['t']),score.tick(x['present_s']),(score.tick(x['gpu_end_s'])-score.tick(x['gpu_start_s']))/1e5,int(n['uploads']),int(n['charged_bytes'])) for x,n in zip(records,ns) if score.tick(x['t'])>=0]
    length=len(pts)
    assert len(ns)==len(records)==r['rows'] and length==r['cuts'][0]['frames'] and all(p[1]>0 for p in pts)
    t=[p[0] for p in pts]
    p=[p[1] for p in pts]
    assert all(a<b for a,b in zip(p,p[1:]))
    value=[]
    for b in range(42):
        start,end=b*score.HZ//2,(b+1)*score.HZ//2
        i,j=bisect.bisect_left(t,start),bisect.bisect_left(t,end)
        z=pts[i:j]
        assert len(z)>=2
        value.append(dict(name=name,arm=r['arm'],build=r['build'],period=r['period'],begin=start/score.HZ,end=end/score.HZ,frames=len(z),fps=(len(z)-1)*score.HZ/(z[-1][1]-z[0][1]),gpu_ms=median(x[2]for x in z),uploads=sum(x[3]for x in z),bytes=sum(x[4]for x in z)))
    for s in r['cuts']:
        lo=bisect.bisect_left(t,s['cut_ms']*100000)
        w=min((bisect.bisect_right(p,p[i]+score.HZ)-i-1,t[i]) for i in range(lo,len(t)) if p[i]+score.HZ<=p[-1])
        assert w[0]==s['worst'] and abs(w[1]/score.HZ-s['first_min_t'])<1e-7
    assert length==sum(k['frames']for k in value) and sum(k['uploads']for k in value)==r['cuts'][0]['uploads']
    return value
def profile(block):
    v=[collect(r['name']) for r in block['records']]
    numbers={}
    for side,ix in [('left',(0,3)),('right',(1,2))] if block['ref']==block['order'][0] else [('left',(1,2)),('right',(0,3))]:
        numbers[side]={k:[round(mean([v[i][j][k] for i in ix]),4)for j in range(42)] for k in ('fps','gpu_ms','uploads')}
    return numbers,[x for z in v for x in z]
if __name__=='__main__':
    from pairs import oneblock
    for b in sys.argv[1:]:
        v,q=profile(oneblock(b))
        print(b,len(q),[(side,round(min(w['fps']),3),w['fps'].index(min(w['fps']))*.5) for side,w in v.items()])
