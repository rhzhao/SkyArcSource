"""Events, repeats, quads, tracks, materials and upload history. Counts only, no cause."""
import csv,json,random
from collections import defaultdict,Counter
from math import comb
rd=lambda p:list(csv.DictReader(open(p)))
R=rd('reads.csv');P=rd('points.csv');C=rd('coverage.csv');S={(r['serial'],r['x'],r['y']):r for r in rd('surface.csv')};K=rd('classes.csv')
ref={(r['layer'],r['serial']):r['sha']for r in K if r['class']=='0'}
def group(t):
    if t=='':return 'no facade'
    t=int(t);return 'glass'if t in(32,37,63)else'wall'if 38<=t<=45 or t==64 else'metal'if 33<=t<=35 else'ground'if t in(46,48,50,51,52,65,66,67)else'road'if 24<=t<=28 else'generic0'if t==0 else'special'if 54<=t<=60 else'other'
dev=[r for r in R if r['sha']!=ref[r['layer'],r['serial']]]
ev=defaultdict(lambda:defaultdict(set))
for r in dev:ev[r['run'],r['serial']][r['layer']].add(int(r['rep']))
pt=defaultdict(list)
for p in P:
    for run in p['runs_other'].replace('|',' ').split():pt[run,p['serial'],p['layer']].append(p)
rows=[]
for(run,s),l in sorted(ev.items(),key=lambda k:(int(k[0][1]),k[0][0])):
    r=next(x for x in R if x['run']==run and x['serial']==s and x['layer']=='final'and int(x['rep'])in l['final']);f=pt[run,s,'final'];m=pt[run,s,'main']
    has=any(x['run']==run and x['layer']=='main'for x in R);xy=lambda q:(int(q['x']),int(q['y']))
    far=max((min(max(abs(xy(a)[0]-xy(b)[0]),abs(xy(a)[1]-xy(b)[1]))for b in m)for a in f),default='')if m else''
    same=[x for x in R if x['serial']==s and x['layer']=='final'and x['history']==r['history']and x['uploads']==r['uploads']and x['charged']==r['charged']and x['rep']==r['rep']]
    q=Counter((p['quad_x'],p['quad_y'])for p in f)
    rows.append(dict(run=run,serial=s,reps_changed=' '.join(map(str,sorted(l['final']))),final_points=len(f),main_points=len(m)if has else'not saved',planar_points=len(pt[run,s,'planar'])if has else'not saved',final_to_main_max_px=far,quads=len(q),quads_with_2plus=sum(v>1 for v in q.values()),box=f"{min(xy(p)[0]for p in f)}:{max(xy(p)[0]for p in f)},{min(xy(p)[1]for p in f)}:{max(xy(p)[1]for p in f)}",peak=max(int(p['peak'])for p in f),surfaces=len({(S[p['serial'],p['x'],p['y']]['page'],S[p['serial'],p['x'],p['y']]['first'])for p in f}),groups=' '.join(f'{k}:{v}'for k,v in Counter(group(S[p['serial'],p['x'],p['y']]['tag'])for p in f).items()),uploads_this_frame=r['uploads'],prior_uploads=r['prior_uploads'],prior_bytes=r['prior_charged'],same_logged_history_reads=len(same),same_history_reads_equal_reference=sum(x['sha']==ref['final',s]for x in same)))
with open('events.csv','w')as f:w=csv.DictWriter(f,rows[0]);w.writeheader();w.writerows(rows)
print('events',len(rows));[print(json.dumps(r))for r in rows]
# Repeated location, quad, triangle across separate events
def rep(key,sel):
    d=defaultdict(set)
    for p in P:
        if sel(p):
            for run in p['runs_other'].replace('|',' ').split():d[key(p)].add((run,p['serial']))
    return len(d),sum(len(v)>1 for v in d.values())
sf=lambda p:S[p['serial'],p['x'],p['y']]
for l in('final','main'):
    s=lambda p,l=l:p['layer']==l
    print(l,'distinct serial+pixel, seen in 2+ events',rep(lambda p:(p['serial'],p['x'],p['y']),s),'| pixel ignoring serial',rep(lambda p:(p['x'],p['y']),s),'| quad ignoring serial',rep(lambda p:(p['quad_x'],p['quad_y']),s),'| triangle',rep(lambda p:(sf(p)['page'],sf(p)['first'])if sf(p)['page']else p['x']+p['y'],s))
# Parity inside the quad
print('quad corner x%2,y%2',Counter((int(p['x'])%2,int(p['y'])%2)for p in P if p['layer']=='final'))
# Same world point in other frames: exposure without a change there
T=rd('trajectory.csv');J=defaultdict(int)
reads=Counter((r['serial'])for r in R if r['layer']=='final');hit={(p['serial'],int(p['x']),int(p['y']))for p in P}
tr=[]
for k,q in S.items():
    a=[t for t in T if(t['serial'],t['x'],t['y'])==k and t['visible_as_facade']=='1'and t['to_serial']!=k[0]]
    near=[(t['to_serial'],round(min(max(abs(float(t['px'])-x-.5),abs(float(t['py'])-y-.5))for s,x,y in hit if s==t['to_serial']),2))for t in a if any(s==t['to_serial']for s,_,_ in hit)]
    exact=sum(d<=.5 for _,d in near);tr.append((*k,q['source'],q['page'],q['first'],q['tag'],len(a),sum(reads[t['to_serial']]for t in a),exact,min((d for _,d in near),default='')))
with open('tracks.csv','w')as f:w=csv.writer(f);w.writerow('serial x y source page first tag other_frames_visible other_reads_visible other_frames_landing_on_a_point closest_landing_px'.split());w.writerows(tr)
v=[t for t in tr if t[3]!='uncovered'];print('world tracks',len(v),'uncovered',len(tr)-len(v),'visible frames median/min/max',sorted(t[7]for t in v)[len(v)//2],min(t[7]for t in v),max(t[7]for t in v),'reads total',sum(t[8]for t in v),'landings on another point',sum(t[9]for t in v),'closest',min(t[10]for t in v if t[10]!=''))
# Material denominators: pixel exposures, final layer
A=rd('area.csv');ex=defaultdict(int);tot=0
for r in A:
    g='no facade'if r['tag']=='-1'else group(r['tag']);ex[g]+=int(r['px'])*reads[r['serial']];tot+=int(r['px'])*reads[r['serial']]
pc=Counter(group(sf(p)['tag'])for p in P if p['layer']=='final');ec=defaultdict(set)
for p in P:
    if p['layer']=='final':ec[group(sf(p)['tag'])].add(p['serial']+p['runs_other'])
with open('material.csv','w')as f:
    w=csv.writer(f);w.writerow(('candidate_group','pixel_exposures','exposure_pct','points','events_touching','other_events'))
    for g in sorted(ex,key=lambda g:-ex[g]):w.writerow((g,ex[g],round(100*ex[g]/tot,4),pc[g],len(ec[g]),len(rows)-len(ec[g])));print(g,ex[g],round(100*ex[g]/tot,3),pc[g],len(ec[g]))
# Upload relation over first-visit reads of long sequences only
F=[r for r in R if r['layer']=='final'];L={k for k,v in Counter(r['run']for r in F).items()if v>=88}
one=[r for r in F if r['run']in L and r['rep']=='0'];bad={(r['run'],r['serial'])for r in dev if r['layer']=='final'and r['rep']=='0'}
a=sum(int(r['uploads'])>0 and(r['run'],r['serial'])in bad for r in one);b=sum(int(r['uploads'])>0 for r in one)-a;c=sum((r['run'],r['serial'])in bad for r in one)-a;d=len(one)-a-b-c
n=a+b+c+d;pr=lambda k:comb(a+b,k)*comb(c+d,a+c-k)/comb(n,a+c);p=sum(pr(k)for k in range(max(0,a+c-c-d),min(a+b,a+c)+1)if pr(k)<=pr(a)*(1+1e-9))
print('first visits in long runs: upload&changed',a,'upload&same',b,'no upload&changed',c,'no upload&same',d,'two-sided exact p',round(p,3))
H=defaultdict(set);N=defaultdict(set)
for r in F:H[r['serial'],r['history'],r['uploads'],r['charged'],r['rep']].add(r['sha']);N[r['serial'],r['sha']].add(r['history'])
print('identical logged input groups',len(H),'with 2+ images',sum(len(v)>1 for v in H.values()),'| one image reached from 2+ histories',sum(len(v)>1 for v in N.values()),'frames',len({k[0]for k,v in N.items()if len(v)>1}))
sig={run:tuple((r['serial'],r['rep'],r['uploads'],r['charged'])for r in F if r['run']==run)for run in L}
g=defaultdict(list)
for k,v in sig.items():g[v].append(k)
for v,k in g.items():print('long sequence',len(v),'reads, uploads',sum(int(x[2])for x in v),'runs',sorted(k))
ns={run:len(v)for run,v in sig.items()};cnt=Counter(r['run']for r in rows);print('events per long run',{k:cnt[k]for k in sorted(L)},'long reads',sum(ns.values()),'short reads',len(F)-sum(ns.values()))
# World clustering of events, one facade point each: highest final peak, then smallest y,x
rp=[]
for run,s in sorted(ev,key=lambda k:(int(k[1]),k[0])):
    f=[p for p in pt[run,s,'final']if sf(p)['page']]
    if f:
        p=min(f,key=lambda p:(-int(p['peak']),int(p['y']),int(p['x'])));q=sf(p);rp.append((run,s,p['x'],p['y'],q['page'],q['first'],q['tag'],float(q['wx']),float(q['wy']),float(q['wz'])))
with open('representatives.csv','w')as f:w=csv.writer(f);w.writerow('run serial x y page first tag wx wy wz'.split());w.writerows(rp)
Z=defaultdict(list)
for r in rd('null_world.csv'):Z[r['serial'],r['glass']].append((float(r['wx']),float(r['wz'])))
dist=lambda a,b:((a[0]-b[0])**2+(a[1]-b[1])**2)**.5
def stat(q,rad):
    n=len(q);e=[[j for j in range(n)if dist(q[i],q[j])<=rad]for i in range(n)];return sum(len(x)-1 for x in e)//2,max(map(len,e))
o=[(r[7],r[9])for r in rp];print('representatives',[(r[0],r[1],r[6],round(r[7]),round(r[8]),round(r[9]))for r in rp])
for rad in(25,50,100):
    a=stat(o,rad);z=[stat([Z[r[1],'1'if r[6]in('32','37','63')else'0'][k]for r in rp],rad)for k in range(4000)]
    print('horizontal radius',rad,'m: event pairs, largest neighbourhood',a,'random same frame and group mean pairs',round(sum(x[0]for x in z)/4000,2),'share >= pairs',round(sum(x[0]>=a[0]for x in z)/4000,4),'share >= neighbourhood',round(sum(x[1]>=a[1]for x in z)/4000,4))
gn=defaultdict(int);px=0
for r in rd('glass_near.csv'):gn[r['radius_px']]+=int(r['px'])*reads[r['serial']]
px=sum(1536*1081*v for v in reads.values());touch=sum(any(sf(p)['tag']in('32','37','63')for p in pt[k[0],k[1],'final'])for k in ev)
print('events touching glass',touch,'of',len(ev),'pixel share with glass within 0/1/4 px',[round(100*gn[k]/px,3)for k in('0','1','4')])
base=gn['4']/px;print('chance of that many at the 4 px share, events treated as independent',sum(comb(len(ev),k)*base**k*(1-base)**(len(ev)-k)for k in range(touch,len(ev)+1)))
m=Counter((k,p['quad_x'],p['quad_y'])for k in ev for p in pt[k[0],k[1],'main']);print('main quads',len(m),'points in quad',sorted(m.values()))
print('frames without a change, final',sum(c['layer']=='final'and c['classes']=='1'for c in C),'main',sum(c['layer']=='main'and c['classes']=='1'for c in C))
