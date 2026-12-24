"""VB1. Read existing photo CSVs, inspect PNG headers and local windows. No frame-wide diff."""
import csv, sys
from collections import Counter
from pathlib import Path
from PIL import Image
J=Path(__file__).resolve().parent
D=J.parents[1]
q=int(sys.argv[1])
root=D/'stock'/'run'/f'Checked-photo-{q}-base'
def rows(file):
    with open(root/file) as src: return list(csv.DictReader(src))
def write(file,r):
    if r:
        with open(J/f'q{q}-{file}.csv','w',newline='') as dst:
            w=csv.DictWriter(dst,fieldnames=list(r[0]))
            w.writeheader()
            w.writerows(r)
raw=rows('raw.csv')
diff=rows('diff.csv')
ids=[f'{i:02}' for i in range(1,57)]
pairs=('AA','BB','AB','AB2')
fields=['id','ms','weather','vis','lib','quality']
assert len(raw)==len(diff)==224
d={(row['id'],row['pair']):row for row in diff}
assert sorted({k[0] for k in d})==ids
assert all((i,t) in d for i in ids for t in pairs)
stats=[]
peaks=[]
def summarize(key,ii,t):
    rr=[d[i,t] for i in ii]
    print(key,t,'changed',sum(int(r['n'])>0 for r in rr),'n >8 >32 alpha',*[sum(int(r[k]) for r in rr) for k in ('n','gt8','gt32','alpha')],'max',max(int(r['peak']) for r in rr),'maxN',max((int(r['n']),r['id']) for r in rr))
for i in ids:
    take=[r for r in raw if r['id']==i]
    assert [(r['slot'],r['arm']) for r in take]==list(zip('0123','ABBA'))
    assert len({tuple(r[k] for k in fields) for r in take+[d[i,t] for t in pairs]})==1
    line={k:take[0][k] for k in fields}
    line.update(order=''.join(r['arm'] for r in take),serials=' '.join(r['serial'] for r in take),sea=''.join(r['sea'] for r in take),skip=''.join(r['skip'] for r in take))
    sizes=set()
    for a in ('A','B','repeatAA','repeatBB'):
        p=root/a/(i+'.png')
        assert p.exists()==(a in ('A','B') or int(d[i,a[-2:]]['n'])>0)
        line[a]=str(p) if p.exists() else ''
        if p.exists():
            with Image.open(p) as im: sizes.add((im.size,im.mode))
    assert len(sizes)==1
    (line['width'],line['height']),line['mode']=sizes.pop()
    for t in pairs:
        for k in ('n','gt8','gt32','peak','x','y','alpha'): line[t+'_'+k]=d[i,t][k]
    stats.append(line)
    for t in ('AA','BB'):
        point=d[i,t]
        if int(point['n'])==0: continue
        cx,cy=int(point['x']),int(point['y'])
        x0,y0=max(0,cx-96),max(0,cy-96)
        x1,y1=min(line['width'],cx+96),min(line['height'],cy+96)
        data={}
        for a in ('A','B','repeat'+t):
            with Image.open(line[a]) as im: data[a]=im.crop((x0,y0,x1,y1))
        def rgb(a,xy): return data[a].getpixel(xy)[:3]
        def delta(a,b): return max(abs(v-w) for v,w in zip(a,b))
        samples=[]
        for y in range(y1-y0):
            for x in range(x1-x0):
                a,b,r=(rgb(arm,(x,y)) for arm in data)
                u,v=(r,b) if t=='AA' else (a,r)
                ds=delta(a if t=='AA' else b,r)
                if ds or a!=b:
                    samples.append(dict(id=i,self=t,x=x+x0,y=y+y0,A=a,B=b,repeat=r,self_delta=ds,AB=delta(a,b),AB2=delta(u,v)))
        peaks.extend(samples)
        ss=[s for s in samples if s['self_delta']]
        print(i,t,'peak',next((s for s in ss if s['x']==cx and s['y']==cy),None),'local self count / CSV count',len(ss),point['n'],'rect',[(min(s[k] for s in ss),max(s[k] for s in ss)) for k in ('x','y')] if ss else None,'same window AB/AB2',[(sum(s[k]>0 for s in samples),max((s[k] for s in samples),default=0)) for k in ('AB','AB2')])
write('index',stats)
write('self-192',peaks)
print('settings',Counter(tuple(r[k] for k in ['weather','vis','lib','quality','width','height','mode','sea','skip']) for r in stats))
print('pending',Counter(r['pending'] for r in raw))
print('skip',[(r['id'],r['skip']) for r in stats if r['skip']!='0000'])
for t in pairs:
    summarize('all',ids,t)
    for start in range(0,56,14):summarize(ids[start],ids[start:start+14],t)
    print(t,'zero',','.join(i for i in ids if d[i,t]['n']=='0'))
for t in ('AB','AB2'):
    print(t,'by pose',[(k,sum(int(d[i,t]['n']) for i in ids[k-1::14])) for k in range(1,15)])
    print(t,'self-zero only',sum(int(d[i,t]['n']) for i in ids if d[i,'AA']['n']==d[i,'BB']['n']=='0'))
    print(t,'peak distribution',Counter(int(d[i,t]['peak']) for i in ids))
