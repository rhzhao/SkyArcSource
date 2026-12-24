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

HZ=sw.HZ; MS=HZ//1000; BIN=HZ//10
WINDOWS={'town':(737,960),'dome':(860,960),'east':(1630,1730),'zero':(737,860),'low':(1850,1950),'away':(1960,2060),'port':(618,718),'lake':(1430,1530),'roof':(1780,1880),'route':(0,2100)}
def median(xs):
    a=list(xs)
    return st.median(a) if a else None
def rollup(q):
    if not q:return dict(frames=0)
    h=0; u=0; busy=0; overlaps=0; last=0
    for z in q:
        u+=z['ge']-z['gs'];busy+=max(0,z['ge']-max(z['gs'],h));h=max(z['ge'],h)
        overlaps+=int(last>z['gs']);last=z['ge']
    shown=[x for x in q if x['show']>0]
    clock=score.display(shown)
    return dict(frames=len(q),t0=q[0]['t']/HZ,t1=q[-1]['t']/HZ,shows=len(shown),
        fps=clock.get('fps'),p99=clock.get('p99_ms'),p95=clock.get('p95_ms'),max_interval=clock.get('longest_ms'),slow_sec=clock.get('worst'),
        med_gpu=median(z['gpu'] for z in q),mean_gpu=st.fmean(z['gpu'] for z in q),p95_gpu=score.quantile([z['gpu'] for z in q],.95),
        gpu_span_sum=u/MS,gpu_span_union=busy/MS,overlap_ms=(u-busy)/MS,pairs=len(q)-1,overlaps=overlaps,
        p50_cpu=median(z['cpu'] for z in q),p50_encode=median(z['encode'] for z in q),p50_drawable=median(z['drawable'] for z in q),
        footprint_max=max(z['footprint'] for z in q),peak_max=max(z['peak'] for z in q),metal_alloc=max(z['alloc'] for z in q),
        **{k:sum(z[k] for z in q)for k in ('skips','uploads','charged','planar','planar_skipped','pending','draws','tris','face_draws','face_tris','full_draws','full_tris','full_face_draws','full_face_tris')})
def split(g,a,b,offset=False):
    h=a-a%BIN if offset else a
    out=[]
    while h<b:
        v=[z['gpu'] for z in g if max(h,a)<=z['t']<min(h+BIN,b)]
        out.append([max(h,a)/HZ,min(h+BIN,b)/HZ,len(v),median(v)])
        h+=BIN
    return out

def take(name):
    path=P/'runs'/slug(name)
    m,f,n,root=data(name); stats=extra(name)
    spec=load(path/'spec.json'); mode=spec['ablate']
    require(m['mode']=='nora' and m['period']==0 and m['arm']=='F' and m['build']==231,'wrong mode')
    require(load(path/'record.json')['hashes']=={k:v for k,v in tree(path).items()if k!='record.json'},'unexpected trial files')
    r=rows(root/'route218.csv');fs=build(f,n); info=load(root/'nora219.json')
    win=[sw.window(fs,c) for c in sw.CUTS]
    for w in win:
        seq=[dict(serial=i,t=t,show=p)for i,t,p,*other in fs if t>=w['cut_ms']*MS]
        alt=score.display(seq)
        require(all(alt[k]==w[k] for k in ('frames','fps','worst')) and all(abs(alt[key]-w[key])<.000011 for key in ('p95_ms','p99_ms','longest_ms')) and alt['first']==w['first_min_serial'],'clocks')
    require(round(win[0]['fps'],3)==stats['all']['fps'] and win[0]['worst']==stats['all']['worst_second']['frames'],'validator')
    require(not stats['exclude'] and len(m['heat'])==1 and max(m['heat'])<2 and m['battery'] in ([1],[2],[3]),'conditions')
    g=[]
    for (i,t,p,up,ch,gs,ge),x,y,z in zip(fs,f,n,r):
        pref='half_' if mode in ('half-blocks','color-half') else ''
        counts={}
        for pre,label in [(pref,''),('','full_')]:
            for k in ('draws','tris'):
                face=int(z[pre+'face_'+k])
                counts[label+'face_'+k]=face;counts[label+k]=face+int(z[pre+'base_'+k])
        require(up>=0 and ch>=0 and (up==0)==(ch==0),'upload receipt')
        g.append(dict(serial=i,t=t,show=p,gs=gs,ge=ge,gpu=(ge-gs)/MS,uploads=up,charged=ch,
            planar=int(y['planar']),planar_skipped=int(z['skipped231']),pending=int(x['streaming']!='0'),
            skips=int(x['skips']),cpu=float(x['cpu_ms']),encode=float(x['encode_ms']),drawable=float(x['drawable_ms']),
            footprint=int(y['footprint_bytes']),peak=int(y['process_peak_bytes']),alloc=int(x['allocated_bytes']),**counts))
    meta=dict(name=name,mode=mode,build=231,thermal=m['heat'][0],battery=m['battery'][0],link=m['connection'],sha=m['sha'],
        selector=info['diag231']['selected'],selected_sha=info['diag231']['sha256'],record=sha(path/'record.json'),
        end_footprint=info['end_footprint_bytes'],flight_rows=len(g),first_shown=next(z['serial'] for z in g if z['show']>0))
    windows={}; bins={}; events={}; absolute={}
    for k,(a,b) in WINDOWS.items():
        a*=HZ//100;b*=HZ//100
        q=[z for z in g if a<=z['t']<b]; before=[z for z in g if z['t']<a];after=next((z for z in g if z['t']>=b),None)
        require(q and before and (after or b==21*HZ),'missing window')
        lost=sum(z['skips'] for z in q)+(after['skips'] if after else 0)
        windows[k]=dict(**rollup(q),boundary_skips=lost,prior_uploads=sum(z['uploads'] for z in before),
            prior_bytes=sum(z['charged'] for z in before),entry_overlap=before[-1]['ge']>q[0]['gs'],
            zero_upload_observed=not lost and not any(z['uploads'] for z in q))
        events[k]=[[z['t']/HZ,z['uploads'],z['charged']]for z in q if z['uploads']]
        bins[k]=split(q,a,b);absolute[k]=split(q,a,b,True)
    parts={'preroll':[z for z in g if z['t']<0],'begin0':[z for z in g if 0<=z['t']<HZ//5],
       'begin1':[z for z in g if HZ//5<=z['t']<HZ//2],'first60':[z for z in g if z['t']>=0][:60]}
    first=parts['first60'][0]
    meta.update(first_gpu=first['gpu'],first_cpu=first['cpu'],first_t=first['t']/HZ,
        first_submit_to_show=(first['show']-sw.ticks(n[first['serial']-1]['submit_s']))/MS,
        first_preroll_gpu=g[0]['gpu'],first_preroll_cpu=g[0]['cpu'])
    return dict(meta=meta,cuts=win,windows=windows,early={k:rollup(v) for k,v in parts.items()},
        bins=bins,absolute=absolute,events=events)

def diffbin(x,y,group,k):
    a,b=x[group][k],y[group][k]
    require(len(a)==len(b) and all(p[:2]==q[:2] for p,q in zip(a,b)),'unaligned')
    return [l[3]-r[3] if l[2] and r[2] else None for l,r in zip(a,b)]
def compare(x,y,key):
    a=x['windows'][key];b=y['windows'][key]
    bad=[k for k in ('build','thermal','battery','link','sha') if x['meta'][k]!=y['meta'][k]]
    bad.extend(k for k in ('uploads','charged') if a[k]!=b[k])
    if a['boundary_skips'] or b['boundary_skips']:bad.append('skips')
    if key=='zero' and not (a['zero_upload_observed'] and b['zero_upload_observed']):bad.append('nonzero')
    if y['meta']['mode']=='no-planar' and not (a['planar'] and b['planar_skipped']):bad.append('no exposure')
    if y['meta']['mode'] not in ('no-planar','f') and key in ('town','dome','east','zero') and not (a['face_tris'] and b['face_tris']):bad.append('no exposure')
    ds=diffbin(x,y,'bins',key);da=diffbin(x,y,'absolute',key)
    kept=[v for v in ds if v is not None];ak=[v for v in da if v is not None]
    if not kept:bad.append('empty bins')
    notes=[]
    if any(a[k]!=b[k] for k in ('prior_uploads','prior_bytes')): notes.append('prior uploads')
    if [z[1:] for z in x['events'][key]]!=[z[1:] for z in y['events'][key]]:notes.append('grouping')
    if a['pending'] or b['pending']: notes.append('stream pending')
    if len(kept)<len(ds):notes.append('missing bins')
    return dict(left=x['meta']['name'],right=y['meta']['name'],window=key,base=a['med_gpu'],test=b['med_gpu'],
        raw_delta=a['med_gpu']-b['med_gpu'],bins=len(ds),matched=len(kept),pos=sum(v>0 for v in kept),
        negative=sum(v<0 for v in kept),paired_delta=median(kept),alt_delta=median(ak),alt_bins=len(ak),
        valid=not bad,reason=' / '.join(bad),notes=' / '.join(notes),
        left_uploads=a['uploads'],right_uploads=b['uploads'],left_bytes=a['charged'],right_bytes=b['charged'],
        signs=''.join('·' if v is None else '+' if v>0 else '-' if v<0 else '0' for v in ds))

def save(out,takes,excluded):
    out.mkdir(parents=True)
    put(out/'summary.json',dict(takes=takes,excluded=excluded))
    output(out/'trials.csv',[t['meta'] for t in takes])
    output(out/'excluded.csv',[dict(name=n,reason=r)for n,r in excluded.items()] or [dict(name='',reason='none')])
    output(out/'cuts.csv',[dict(name=t['meta']['name'],**c)for t in takes for c in t['cuts']])
    for k in ('early','windows'):
        output(out/(k+'.csv'),[dict(name=t['meta']['name'],window=s,**c) for t in takes for s,c in t[k].items()])
    output(out/'bins.csv',[dict(name=t['meta']['name'],window=k,lo=a,hi=b,n=n,ms=v)for t in takes for k,seq in t['bins'].items() for a,b,n,v in seq])
    output(out/'events.csv',[dict(name=t['meta']['name'],window=k,t=a,count=b,charged=c)for t in takes for k,seq in t['events'].items()for a,b,c in seq])
    pairs=[compare(x,y,k) for x in takes for y in takes if (x['meta']['mode']=='f' and x is not y and (y['meta']['mode']!='f' or x['meta']['name']<y['meta']['name']) or x['meta']['mode']=='facade-color' and y['meta']['mode']=='color-half') for k in WINDOWS]
    if pairs:output(out/'compare.csv',pairs)
    for d in pairs:
        if d['window']=='town':print(d['left'],d['right'],d['matched'],d['pos'],'%.4f vs raw %.4f'%(d['paired_delta'],d['raw_delta']),d['reason'] or 'ok',d['notes'])
    put(out/'proof.json',dict(date=now(),analyzer=sha(Path(__file__)),consumption=tree(out)))
def main():
    sw.check()
    takes=[];ex={}
    for t in sorted((P/'device').glob('start-*.json')):
        receipt=load(t)
        name=slug(receipt['name']);d=P/'runs'/name
        require(receipt['spec']==sha(d/'spec.json'),'replaced')
        if not (d/'record.json').exists():
            ex[name]=load(d/'exception.json')['reason'] if (d/'exception.json').exists() else 'not scored'
            continue
        x=take(name);takes.append(x);print(name,x['meta']['thermal'],x['meta']['battery'],x['windows']['town']['med_gpu'], x['windows']['town']['charged'],round(x['cuts'][2]['fps'],2))
    if len(sys.argv)>1:save(P/'analysis'/slug(sys.argv[1]),takes,ex)
if __name__=='__main__':main()
