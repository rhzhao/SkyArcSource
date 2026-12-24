import csv,sys,glob,json,os
P='/Volumes/SkyArcStorage/Diagnostics/Sprint217/phone217'
for r in sorted(glob.glob(P+'/nora-217-*')):
    f=list(csv.DictReader(open(r+'/data/flight.csv'))); n=list(csv.DictReader(open(r+'/data/nora.csv')))
    assert len(f)==len(n)
    ac={x['aircraft'] for x in n}; per={x['period'] for x in f}; wx={x['weather'] for x in f}
    fm=[x for x in f if float(x['t'])>=0]
    ps=[int(x['present_s'].replace('.','')) for x in fm]  # 1e-8 s units
    v=[p for p in ps if p>0]
    fps=(len(v)-1)/((v[-1]-v[0])/1e8)
    iv=sorted((b-a)/1e5 for a,b in zip(ps,ps[1:]) if a>0 and b>0)
    q=lambda p:(lambda k:iv[int(k)]+(iv[min(int(k)+1,len(iv)-1)]-iv[int(k)])*(k-int(k)))((len(iv)-1)*p)
    # slowest second: windows (Pi, Pi+1s], require complete right bound
    mn=10**9; j=0
    for i,a in enumerate(v):
        if v[-1]<a+10**8: break
        while j<len(v) and v[j]<=a+10**8: j+=1
        mn=min(mn,j-i-1)
    th=[x['thermal'] for x in fm]; agl=min(float(x['agl']) for x in n)
    m=json.load(open(r+'/metrics.json'))
    st={x['status'] for x in fm}; skips=sum(int(x['skips']) for x in fm); intr=sum(int(x['interrupted']) for x in fm)
    print(os.path.basename(r)[18:24],ac,per,wx,len(fm),'fps %.3f'%fps,'p95 %.3f p99 %.3f'%(q(.95),q(.99)),'slow',mn,'th',sorted(set(th)),'minAGL %.1f'%agl,'status',st,'skips',skips,'intr',intr, 'q',{x['quality'] for x in fm},{x['fx'] for x in fm},{x['rt'] for x in fm})
