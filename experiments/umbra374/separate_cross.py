import csv,json,math,statistics as st,glob,os
R='./runs/'
RT=['%02d'%i for i in range(1,7)]
SEQ=['off','on','on','off','on','off','off','on']; PAIRS=[(1,2),(4,3),(6,5),(7,8)]
def pct(v,p):
    v=sorted(v);x=(len(v)-1)*p;i=int(x);j=min(i+1,len(v)-1);return v[i]+(v[j]-v[i])*(x-i)
out={'bad':[],'runs':{}}
M={}
for n,s in enumerate(SEQ,1):
    rows=list(csv.DictReader(open(f'{R}f4-{n}-{s}/timing.csv')))
    bad=out['bad']
    if len(rows)!=720: bad.append((n,'rows',len(rows)))
    by={r:[] for r in RT}
    prev=-1; pe=-math.inf
    for i,x in enumerate(rows):
        f={k:float(v) for k,v in x.items() if k not in('route','k')}
        k=int(x['k'])
        if any(not math.isfinite(v) for v in f.values()): bad.append((n,i,'nonfinite'))
        a,b=f['gpu_start_s'],f['gpu_end_s']
        if not(a>0 and b>a): bad.append((n,i,'dur'))
        if a<prev or b<pe: bad.append((n,i,'order'))
        if not f['host_start_s']<=f['host_encoded_s']<=f['host_submit_s']<=f['host_wait_s']: bad.append((n,i,'host'))
        by[x['route']].append((k,a,b,b-max(a,pe),f)); prev=a; pe=b
    for r in RT:
        if [q[0] for q in by[r]]!=list(range(-75,45)): bad.append((n,r,'k'))
        w=[q for q in by[r] if q[0]>=-45]; pre=[q for q in by[r] if q[0]==-46][0]
        assert len(w)==90
        busy=[q[3]*1e3 for q in w]
        if min(busy)<=0: bad.append((n,r,'busy<=0',min(busy)))
        gaps=[max(0,w[i][1]-(w[i-1][2] if i else pre[2]))*1e3 for i in range(90)]
        M[n,r]=dict(busy=st.mean(busy),med=st.median(busy),p95=pct(busy,.95),p99=pct(busy,.99),mx=max(busy),
            span=(w[-1][2]-pre[2])*1e3/90, raw=st.mean((q[2]-q[1])*1e3 for q in w), gap=sum(gaps)/90,
            overlap=sum(w[i][1]<(w[i-1][2] if i else pre[2]) for i in range(90)))
out['runs']={f'{n}-{r}':v for (n,r),v in M.items()}
def cmp(key,pairs):
    o={}
    for r in RT+['all','13456']:
        rs=RT if r=='all' else ([q for q in RT if q!='02'] if r=='13456' else [r])
        v=lambda n:st.mean(M[n,q][key] for q in rs)
        off=st.mean(v(a) for a,b in pairs);on=st.mean(v(b) for a,b in pairs)
        d=[(v(b)-v(a))/v(a)*100 for a,b in pairs]
        o[r]=dict(off=off,on=on,d_ms=on-off,d_pct=(on/off-1)*100,pairs=d)
    return o
out['cmp']={k:cmp(k,PAIRS) for k in('busy','span','raw','med','p95','p99','mx')}
out['drop1']={k:cmp(k,PAIRS[1:]) for k in('busy','span','raw','p95')}
# same-state repeatability
out['noise']={r:{s:[M[n,r]['busy'] for n,t in enumerate(SEQ,1) if t==s] for s in('off','on')} for r in RT}
# trace equality (scene/pose state text, non-image)
ref=open(f'{R}f4-1-off/trace.tsv').read()
out['trace_same']={d:open(f'{R}{d}/trace.tsv').read()==ref for d in [f'f4-{n}-{s}' for n,s in enumerate(SEQ,1)]+['official-coff','official-con','official-off','official-on']}
# counts
C={}
for s in('coff','con'):
    D={r:[] for r in RT}; ks={r:[] for r in RT}
    for l in open(f'{R}official-{s}/count.tsv'):
        r,k,v=l.rstrip('\n').split('\t');v=json.loads(v);assert len(v)==96 and all(type(x) is int and x>=0 for x in v)
        ks[r].append(int(k))
        if int(k)>=-45: D[r].append(v)
    assert all(ks[r]==list(range(-75,45)) for r in RT)
    C[s]=D
out['count']={}
for r in RT:
    e={}
    for s in C:
        t=[sum(v[g*16+c] for v in C[s][r] for g in range(4)) for c in range(16)]
        g45=[sum(v[g*16+c] for v in C[s][r] for g in(4,5)) for c in range(16)]
        e[s]=dict(total=t,g45=g45)
    a,b=e['coff']['total'],e['con']['total']
    q=lambda x,y,z:(x/y*100-z) if y else None
    e['skip_pct']=q(b[1],b[0],0);e['dq_pct']=q(b[7],a[7],100);e['dtree_pct']=q(b[9],a[9],100)
    e['base_equal_frames']=sum(all(x[g*16]==y[g*16] for g in range(4)) for x,y in zip(C['coff'][r],C['con'][r]))
    e['cons_7']=a[7]-b[7]-b[1]
    e['diffcols']=[c for c in range(16) if a[c]!=b[c]]
    e['g45diff']=[(c,e['coff']['g45'][c],e['con']['g45'][c]) for c in range(16) if e['coff']['g45'][c]!=e['con']['g45'][c]]
    e['per_group']={g:{c:(sum(v[g*16+c] for v in C['coff'][r]),sum(v[g*16+c] for v in C['con'][r])) for c in(0,1,5,7,9)} for g in range(6)}
    out['count'][r]=e
json.dump(out,open('cross.json','w'),indent=1)
print('bad',out['bad']);print('trace',out['trace_same'])
for t in('cmp','drop1'):
  for k,o in out[t].items():
    print('==',t,k)
    for r,v in o.items(): print(r,*(f'{v[x]:.4f}' for x in('off','on','d_ms','d_pct')),[round(x,2) for x in v['pairs']])
print('gap/overlap');[print(r,[(round(M[n,r]['gap'],4),M[n,r]['overlap']) for n in range(1,9)]) for r in RT]
print('noise');[print(r,{s:[round(x,3) for x in v] for s,v in q.items()}) for r,q in out['noise'].items()]
for r,e in out['count'].items():
    print(r,{k:v for k,v in e.items() if k not in('coff','con')});print(' off',e['coff']['total']);print(' on ',e['con']['total'])
