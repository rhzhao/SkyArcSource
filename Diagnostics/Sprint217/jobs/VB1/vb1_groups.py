"""Use only sparse CSVs. Reconstruct AB2 via measured repeat changes."""
from pathlib import Path
import sys,csv,ast
from collections import Counter,defaultdict
q=int(sys.argv[1])
J=Path(__file__).resolve().parent
def read(s):
    with open(J/f'q{q}-{s}.csv') as f:return list(csv.DictReader(f))
def save(s,r):
    with open(J/f'q{q}-{s}.csv','w',newline='') as dst:
        w=csv.DictWriter(dst,fieldnames=r[0].keys())
        w.writeheader()
        w.writerows(r)
def comps(pts):
    remaining=set(pts)
    while remaining:
        z=[remaining.pop()]
        for x,y in z:
            for i in range(x-1,x+2):
                for j in range(y-1,y+2):
                    if (i,j) in remaining:
                        remaining.remove((i,j))
                        z.append((i,j))
        yield z
def xy(r):return int(r['x']),int(r['y'])
def delta(a,b):return max(abs(i-j) for i,j in zip(a,b))
def check(r,t,p):
    ds=[delta(*v) for v in p.values()]
    for key,res in zip(['n','gt8','gt32','peak'],[len(ds),sum(v>8 for v in ds),sum(v>32 for v in ds),max(ds,default=0)]):
        assert int(r[t+'_'+key])==res,(r['id'],t,key,res,r[t+'_'+key])
    if ds: assert delta(*p[int(r[t+'_x']),int(r[t+'_y'])])==max(ds)
selfs=read('self-192')
allpts=[]
groups=[]
stable=[]
sets=[]
for r in read('index'):
    i=r['id']
    p1={xy(z):tuple(tuple(int(z[a+c]) for c in 'rgb') for a in 'AB') for z in read(i+'-sparse')}
    p2=p1.copy()
    aa={}
    bb={}
    for t in (z for z in selfs if z['id']==i and int(z['self_delta'])):
        k=xy(t)
        a,b,rep=(ast.literal_eval(t[v]) for v in ('A','B','repeat'))
        assert p1.get(k,(a,a))==(a,b)
        u,v=p2.get(k,(a,b))
        if t['self']=='AA':
            aa[k]=(a,rep)
            u=rep
        else:
            bb[k]=(b,rep)
            v=rep
        p2[k]=(u,v)
    p2={k:v for k,v in p2.items() if v[0]!=v[1]}
    for t,p in zip(('AA','BB','AB','AB2'),(aa,bb,p1,p2)):check(r,t,p)
    stable_pts={k:v for k,v in p1.items() if p2.get(k)==v and k not in aa and k not in bb}
    for k in sorted(set(p1)|set(p2),key=lambda v:(v[1],v[0])):
        loc={'id':i,'x':k[0],'y':k[1]}
        for t,p in [('AB',p1),('AB2',p2),('AA',aa),('BB',bb)]:loc[t]=delta(*p[k]) if k in p else 0
        loc['both']=int(k in stable_pts)
        allpts.append(loc)
    cs=sorted(comps(stable_pts),key=lambda z:(-len(z),min(z)))
    sets.append(set(stable_pts))
    g={'id':i,'ms':r['ms'],'weather':r['weather'],'vis':r['vis'],'AB':len(p1),'AB2':len(p2),'AA':len(aa),'BB':len(bb),'both':len(stable_pts),'peak_both':max((delta(*v) for v in stable_pts.values()),default=0),'groups':len(cs),'max8':max(map(len,cs),default=0)}
    groups.append(g)
    for c in cs:
        xs=[k[0] for k in c]
        ys=[k[1] for k in c]
        stable.append({'id':i,'n':len(c),'x0':min(xs),'y0':min(ys),'x1':max(xs),'y1':max(ys),'peak':max(delta(*stable_pts[k]) for k in c)})
save('locations',allpts)
save('clusters',stable)
save('groups',groups)
print('verified q',q,'ids',len(groups),'points union',len(allpts),'both',sum(g['both'] for g in groups),'groups',len(stable),'sizes',Counter(r['n'] for r in stable),'levels',Counter(p['AB'] for p in allpts if p['both']))
for j in range(0,56,14):
    print(j+1,'n',sum(g['both'] for g in groups[j:j+14]))
for k in range(14):
    s=sets[k::14]
    c=Counter(x for v in s for x in v)
    print(f'{k+1:02}',[len(v) for v in s],sum(c.values()),Counter(c.values()),'day-dusk',len(s[0]&s[1]))
print('largest',sorted(stable,key=lambda z:-z['n'])[:10])
print('top third',sum(r['both'] and r['y']<int(read_height)/3 for read_height in [read('index')[0]['height']] for r in allpts))
