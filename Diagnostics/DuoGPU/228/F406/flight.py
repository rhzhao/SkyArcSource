from validate228 import extra,source_for,data
from collect import *
import steady_windows as sw, score, statistics as st

def build(f,n):
    fs=[]; seen=False
    for i,(x,y) in enumerate(zip(f,n),1):
        t,p,gs,ge,submit=[sw.ticks(a) for a in (x['t'],x['present_s'],x['gpu_start_s'],x['gpu_end_s'],y['submit_s'])]
        require(y['serial']==str(i) and y['aircraft']=='Arc07' and y['shot']=='0' and y['present_seen']=='1' and x['status']=='4' and 0<submit<=gs<ge,'callback')
        require(0<=p and (not seen or p>0) and (t<0 or p>=ge and y['displayed']=='1'),'invalid presentation')
        if fs:require(fs[-1][1]<t and gs>fs[-1][5] and (p>fs[-1][2] or p==0),'order')
        seen|=p>0
        fs.append((i,t,p,int(y['uploads']),int(y['charged_bytes']),gs,ge))
    require(fs[0][1]==-2*sw.HZ and 20.8*sw.HZ<=fs[-1][1]<21*sw.HZ,'short')
    return fs
def one(name):
    m,f,n,path=data(slug(name))
    source=source_for(m['build'])
    require(m['mode']=='nora' and m['period'] in (0,1) and name.endswith('-'+m['arm']),'timing identity')
    stats=extra(name)
    fs=build(f,n)
    win=[sw.window(fs,c) for c in sw.CUTS]
    for w in win:
        seq=[dict(serial=i,t=t,show=p)for i,t,p,*other in fs if t>=w['cut_ms']*100000]
        alt=score.display(seq)
        require(all(alt[k]==w[k] for k in ('frames','fps','worst')) and all(abs(alt[key]-w[key])<.000011 for key in ('p95_ms','p99_ms','longest_ms')) and alt['first']==w['first_min_serial'],'clocks')
    require(round(win[0]['fps'],3)==stats['all']['fps'] and win[0]['worst']==stats['all']['worst_second']['frames'],'validator')
    require(not stats['exclude'] and len(m['heat'])==1 and max(m['heat'])<2 and m['battery'] in ([1],[2],[3]),'conditions')
    samples=[dict(serial=i,t=t,show=p,gpu=(ge-gs)/1e5) for i,t,p,_,_,gs,ge in fs if t>=0]
    parts={}
    for k,a,b in [('town',737,960),('dome',860,960),('east',1630,1730)]:
        part=[s for s in samples if a*10**6<=s['t']<b*10**6]
        parts[k+'_gpu']=st.median(s['gpu'] for s in part)
        parts[k+'_fps']=score.display(part)['fps']
        if b-a==100:parts[k+'_equal']=score.bins(part,a)['equal_ms']
    for i,key,bad in [(len(f)-1,'present_seen','0'),(len(f)-1,'displayed','0'),(len(f)-1,'aircraft','Arc49'),(len(f)-1,'shot','1'),(len(f)-1,'serial','1')]:
        q=n.copy();q[i]=dict(q[i],**{key:bad})
        try:build(f,q)
        except RuntimeError:continue
        raise AssertionError(key)
    q=f.copy();q[-1]=dict(q[-1],present_s=q[-2]['present_s'])
    try:build(q,n)
    except RuntimeError:pass
    else:raise AssertionError('duplicate display time')
    print(name,m['heat'],m['battery'],stats['exclude'],*[round(x,3) if x!=None else '-' for x in (parts['town_gpu'],parts['town_fps'],win[2]['fps'],win[2]['p99_ms'],win[2]['worst'],win[0]['fps'],win[0]['p99_ms'])])
    return dict(name=name,**m,**parts,preroll=len(fs)-len(samples),warnings=stats['exclude'],cuts=win,negative=6,source=sha(source),record=sha(path.parent/'record.json'))
if __name__=='__main__':
    sw.check()
    for name in sys.argv[1:]:
        result=one(name)
        p=P/'results'/(name+'.json')
        if p.exists():require(result==load(p),'replay')
        else:put(p,result)
