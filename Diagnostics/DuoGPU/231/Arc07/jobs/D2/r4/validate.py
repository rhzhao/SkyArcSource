"""Test the patterns seen in the frozen set on the later events only. Also compare recorded inputs of each later event."""
import csv,hashlib,os,subprocess,scan
from collections import defaultdict
from pathlib import Path
from math import comb
rd=lambda p:list(csv.DictReader(open(p)));P=rd('supplement_points.csv')
pts=sorted({(int(r['serial']),int(r['x']),int(r['y']))for r in P});Path('valid/targets.txt').write_text(''.join(f'{a} {b} {c}\n'for a,b,c in pts))
subprocess.run(['nice','../track'],cwd='valid',check=True)
S={(r['serial'],r['x'],r['y']):r for r in rd('valid/surface.csv')};G=('32','37','63');E=defaultdict(list)
for r in P:
    if r['layer']=='final':E[r['run'],r['serial'],r['rep']].append(r)
reps=[];touch=0
for k,f in E.items():
    q=[S[r['serial'],r['x'],r['y']]for r in f];g=sum(x['tag']in G for x in q);touch+=g>0;c=[r for r in f if S[r['serial'],r['x'],r['y']]['page']]
    if c:
        b=min(c,key=lambda r:(-max(abs(int(r[v]))for v in('db','dg','dr','da')),int(r['y']),int(r['x'])));x=S[b['serial'],b['x'],b['y']];reps.append((*k,x['page'],x['first'],x['tag'],float(x['wx']),float(x['wy']),float(x['wz'])))
    print(k,'final',len(f),'glass points',g,'no facade',sum(not x['page']for x in q),'surface',reps[-1][3:]if c else'')
gn=sum(int(r['px'])for r in rd('glass_near.csv')if r['radius_px']=='4');N=len(rd('glass_near.csv'))//3;b=gn/(N*1536*1081);n=len(E);print('later events touching glass',touch,'of',n,'expected share within 4 px',round(b,4),'chance',round(sum(comb(n,k)*b**k*(1-b)**(n-k)for k in range(touch,n+1)),4))
old=[(float(r['wx']),float(r['wz']))for r in rd('representatives.csv')];Z=defaultdict(list)
for r in rd('valid/null_world.csv'):Z[r['serial'],r['glass']].append((float(r['wx']),float(r['wz'])))
near=lambda a:min(((a[0]-u)**2+(a[1]-v)**2)**.5 for u,v in old)
for r in reps:
    d=near((r[6],r[8]));z=Z[r[1],'1'if r[5]in G else'0'];print(r[0],r[1],'metres to nearest frozen event',round(d,1),'random share at least as near',round(sum(near(q)<=d for q in z)/len(z),4))
h=sum(near((r[6],r[8]))<=50 for r in reps);e=sum(sum(near(q)<=50 for q in Z[r[1],'1'if r[5]in G else'0'])/4000 for r in reps);print('within 50 m of a frozen event',h,'of',len(reps),'random expectation',round(e,2))
print('later events sharing a pixel, quad or triangle',len(pts)-len({p[1:]for p in pts}),len({(r['run'],r['quad_x'],r['quad_y'])for r in P})-len({(r['quad_x'],r['quad_y'])for r in P}))
# Recorded inputs: event read against every other F read of the same frame in i01-i04
bad={(k[0],k[1],int(k[2]))for k in E};out=[]
H={}
def dig(p):
    if p not in H:H[p]=hashlib.sha256(p.read_bytes()).hexdigest()
    return H[p]
for n,s,rep in sorted(bad):
    d=scan.M/n/'data';ks=sorted(p.name.split('-',2)[2]for p in d.glob(f'{s}-{rep:04}-*'));others=[(m,q)for m in('i01','i02','i03','i04')for q in range(4)if(m,s,q)not in bad and(scan.M/m/'data'/f'{s}-{q:04}-globals.bin').exists()]
    for k in ks:
        me=dig(d/f'{s}-{rep:04}-{k}');o=[dig(scan.M/m/'data'/f'{s}-{q:04}-{k}')for m,q in others if(scan.M/m/'data'/f'{s}-{q:04}-{k}').exists()];out.append((n,s,rep,k,len(o),sum(x==me for x in o),len(set(o))))
with open('valid/recorded_inputs.csv','w')as f:w=csv.writer(f);w.writerow('run serial rep item other_reads equal_to_event distinct_among_others'.split());w.writerows(out)
c=defaultdict(lambda:[0,0,0])
for r in out:c[r[3]][0]+=1;c[r[3]][1]+=r[4]>0 and r[5]==r[4];c[r[3]][2]+=r[4]==0
print('recorded item: events, equal to all other reads, no comparison',dict(c));print('differences',[r for r in out if r[4]!=r[5]])
