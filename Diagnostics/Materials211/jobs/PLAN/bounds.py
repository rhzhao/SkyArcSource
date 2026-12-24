# PLAN/01 offline: Economy210 -> per-pass ceilings and noise floor. CPU only, read-only inputs.
import csv,sys,statistics as st,collections as co,pathlib
E=pathlib.Path(sys.argv[1]); out=pathlib.Path(sys.argv[2])
med=st.median
def q(x,p): return st.quantiles(x,n=100,method='inclusive')[p-1]
# stages
v=co.defaultdict(list); frames=co.defaultdict(lambda: co.defaultdict(dict))
for r in csv.DictReader((E/'stage/stages.csv').open()):
    rep=int(r['repeat']); arm=chr(rep//1000)
    v[r['id'],arm,r['stage']].append((float(r['v_ms']),float(r['f_ms'])))
    frames[r['id'],arm][rep][r['stage']]=(float(r['v_ms']),float(r['f_ms']),float(r['v_start_ms']),float(r['f_start_ms']))
gpu=co.defaultdict(list)
for r in csv.DictReader((E/'stage/raw.csv').open()): gpu[r['id'],r['arm']].append(float(r['gpu_ms']))
names={}
still=co.defaultdict(list)
for r in csv.DictReader((E/'still/raw.csv').open()):
    still[r['id'],r['arm'],int(r['rep'])].append(float(r['gpu_ms'])); names[r['id']]=r['name']
stages=['Cloud volume','Articulated aircraft sunlight','District depth','Foliage sunlight','Planar reflection','Survey and flight','Edge AA and grade']
rows=[]
for i in sorted(names):
    for arm in 'ERB':
        d=dict(id=i,name=names[i],arm=arm,gpu_ms=round(med(gpu[i,arm]),3))
        # per-frame: sum of fragment durations, last fragment end (span)
        span=[];fsum=[]
        for rep,fr in frames[i,arm].items():
            span.append(max(x[3]+x[1] for x in fr.values()))
            fsum.append(sum(x[1] for x in fr.values()))
        d['span_ms']=round(med(span),3); d['f_sum']=round(med(fsum),3)
        for s in stages:
            x=v.get((i,arm,s),[])
            k=s.split()[0].lower()
            d[k+'_n']=len(x)
            d[k+'_v']=round(med(a for a,_ in x),3) if x else 0
            d[k+'_f']=round(med(b for _,b in x),3) if x else 0
        rows.append(d)
with (out/'passes.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print('n frames per cell',co.Counter(len(frames[k]) for k in frames))
for arm in 'ERB':
    for per,ids in (('day',range(1,15)),('dusk',range(15,29))):
        sub=[r for r in rows if r['arm']==arm and int(r['id']) in ids]
        print(arm,per,'gpu',round(med(r['gpu_ms'] for r in sub),2),
              'survey_f',round(med(r['survey_f'] for r in sub),2),'max',max(r['survey_f'] for r in sub),
              'survey_v',round(med(r['survey_v'] for r in sub),2),
              'planar_f',round(med(r['planar_f'] for r in sub),2),'max',max(r['planar_f'] for r in sub),
              'planar_v',round(med(r['planar_v'] for r in sub),2),
              'cloud_f',round(med(r['cloud_f'] for r in sub),2),'edge_f',round(med(r['edge_f'] for r in sub),2),
              'share survey_f/gpu',round(med(r['survey_f']/r['gpu_ms'] for r in sub),3),
              '(survey_f+planar_f)/gpu',round(med((r['survey_f']+r['planar_f'])/r['gpu_ms'] for r in sub),3))
# noise floor: same arm, same leg, split reps (A/A proxy), still mode, 6 reps x 6 samples
aa=[];rng=[];rel=[]
for i in sorted(names):
    for arm in 'ERBMP':
        m=[med(still[i,arm,k]) for k in range(6)]
        a=med([m[0],m[2],m[4]]);b=med([m[1],m[3],m[5]])
        aa.append(abs(a-b)); rng.append(max(m)-min(m)); rel.append(abs(a-b)/med(m)*100)
print('A/A proxy |split-half diff| ms: median',round(med(aa),4),'p95',round(q(aa,95),4),'max',round(max(aa),4))
print('A/A proxy rel %: median',round(med(rel),2),'p95',round(q(rel,95),2),'max',round(max(rel),2))
print('rep-median range ms: median',round(med(rng),4),'p95',round(q(rng,95),4),'max',round(max(rng),4))
# within-frame sample spread
sd=[st.pstdev(still[k])/med(still[k])*100 for k in still]
print('within-rep sample CV %: median',round(med(sd),2),'p95',round(q(sd,95),2))
# whole route rep0 vs rep1 (true repeat of same arm, moving)
wh=co.defaultdict(list)
for r in csv.DictReader((E/'whole/raw.csv').open()): wh[r['id'],r['arm'],r['rep']].append(float(r['gpu_ms']))
d=[];dr=[];p99=[]
for (i,arm,rep) in list(wh):
    if rep=='0':
        a=st.mean(wh[i,arm,'0']);b=st.mean(wh[i,arm,'1']);d.append(abs(a-b));dr.append(abs(a-b)/a*100)
        p99.append(abs(q(wh[i,arm,'0'],99)-q(wh[i,arm,'1'],99)))
print('whole-leg rep0 vs rep1 |mean diff| ms: median',round(med(d),4),'p95',round(q(d,95),4),'max',round(max(d),4),'rel% p95',round(q(dr,95),2),'max',round(max(dr),2))
print('whole-leg p99 repeat diff ms: median',round(med(p99),3),'p95',round(q(p99,95),3),'max',round(max(p99),3))
for r in rows:
    if r['arm']=='B': print(r['id'],r['name'],r['gpu_ms'],'span',r['span_ms'],'S v/f',r['survey_v'],r['survey_f'],'P v/f',r['planar_v'],r['planar_f'],'C',r['cloud_f'],'E',r['edge_f'],'fol',r['foliage_f'],r['foliage_n'],'dist',r['district_f'],r['district_n'])
