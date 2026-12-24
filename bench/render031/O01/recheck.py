"""O01 independent re-derivation of N01 timing-overlap / thermal / detection claims (read-only, CPU only).
Usage: TMPDIR=$D/jobs/O01/tmp python3 -B recheck.py <new_dir_name>  -> writes $D/jobs/O01/audit/<name>/recheck.txt"""
import csv,sys,struct,math,os
from pathlib import Path
from decimal import Decimal
from collections import defaultdict
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
name=sys.argv[1]; assert name.isalnum()
out=D/'jobs/O01/audit'/name; out.mkdir(parents=False)
log=open(out/'recheck.txt','x')
def say(*a):print(*a);print(*a,file=log)
def ns(x):return int(Decimal(x)*1_000_000_000)
def mode_of(run):
 m=(D/'cal'/run/'mode')
 return m.read_text().strip() if m.is_file() else 'METER_ISOLATED=?'
WR={'writes','alu','contiguous','scattered','texlin','texrand','anyCoherent','closestCoherent','narrowCoherent','anySpread','closestSpread','narrowSpread'}
groups=defaultdict(lambda:dict(rounds=0,ovr=0,sum=0,uni=0,wr_rows=0,wr_ovl_rows=0,rows=0,heat=defaultdict(int),switch=0))
for run in sorted(p.name for p in (D/'cal').iterdir() if (p/'samples.csv').is_file()):
 g='mode0' if run.startswith('mode0') else 'mode1' if run.startswith('mode1') else 'iso' if run.startswith('iso') else 'meter2'
 rows=list(csv.DictReader(open(D/'cal'/run/'samples.csv')))
 rounds=defaultdict(list)
 for r in rows:
  if r['block']=='-1':continue
  rounds[(r['block'],r['slot'])].append(r)
 G=groups[g]
 for key,rs in rounds.items():
  iv=[(ns(r['gpu_start']),ns(r['gpu_end']),r['test'] in WR and r['host_verified']=='1') for r in rs]
  G['rounds']+=1; G['rows']+=len(rs)
  any_ov=False; wr_ov=set()
  for a in range(len(iv)):
   for b in range(a+1,len(iv)):
    s=max(iv[a][0],iv[b][0]);e=min(iv[a][1],iv[b][1])
    if e>s:
     any_ov=True
     if iv[a][2] and iv[b][2]:wr_ov|={a,b}
  G['ovr']+=any_ov; G['wr_rows']+=sum(1 for x in iv if x[2]); G['wr_ovl_rows']+=len(wr_ov)
  tot=sum(e-s for s,e,_ in iv); G['sum']+=tot
  u=0;cur=None
  for s,e,_ in sorted(iv):
   if cur is None or s>cur[1]:
    if cur:u+=cur[1]-cur[0]
    cur=[s,e]
   else:cur[1]=max(cur[1],e)
  if cur:u+=cur[1]-cur[0]
  G['uni']+=u
  for r in rs:
   G['heat'][(r['thermal0'],r['thermal1'])]+=1
   if r['thermal0']!=r['thermal1']:G['switch']+=1
say('group rounds rounds_with_any_overlap writeback_rows writeback_rows_in_overlap sum_ms union_ms heat(t0,t1)->rows')
for g,G in sorted(groups.items()):
 say(g,G['rounds'],G['ovr'],G['wr_rows'],G['wr_ovl_rows'],'%.3f'%(G['sum']/1e6),'%.3f'%(G['uni']/1e6),dict(G['heat']),'switch_rows',G['switch'])
# N01 claim: mode0_2 rows 36-37 (1-based file lines incl. header)
rows=open(D/'cal/mode0_2/samples.csv').read().splitlines()
for ln in (30,31,36,37):
 f=rows[ln-1].split(',');say('mode0_2 line',ln,f[3],f[4],f[10],f[11])
# FP32 fold counterexample from N01 (sig term ((v2<<13)|v3) overlaps bit fields)
def fold(v):return (((v[0]<<32)|v[1])^(((v[2]<<13)|v[3])))&((1<<64)-1)
def b(x):return struct.unpack('<I',struct.pack('<f',x))[0]
def fma(a,m,c):
 # exact single rounding via float64 product is exact for f32*f32; then add with one rounding: use fractions
 from fractions import Fraction
 r=Fraction(a)*Fraction(m)+Fraction(c); return struct.unpack('<f',struct.pack('<f',float(r)))[0] if abs(float(r)-float(struct.unpack('<f',struct.pack('<f',float(r)))[0]))>=0 else 0
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def fmaf(a,m,c):
 from fractions import Fraction
 r=Fraction(f32(a))*Fraction(f32(m))+Fraction(f32(c))
 # round-to-nearest-even into f32
 x=float(r); y=f32(x)
 # float(r) rounds to f64 first (double rounding risk); fix by checking neighbours
 cands=[y,math.nextafter(y,math.inf),math.nextafter(y,-math.inf)]
 cands=[f32(c) for c in cands]
 best=min(cands,key=lambda c:(abs(Fraction(c)-r),b(c)&1))
 return best
seed=0x1c104217;i=1
s=[i^seed,(i*73)&0xffffffff,((i>>11)|(i<<21))&0xffffffff,(i*0x9e3779b9+seed)&0xffffffff]
x=[f32((q&0xffff)/65536) for q in s]
for _ in range(256):x=[fmaf(x[1],0.99891,0.001117),fmaf(x[2],0.99875,0.001391),fmaf(x[3],0.99831,0.001709),fmaf(x[0],0.99901,0.000793)]
v=[b(z) for z in x];say('alu i=1',['%.9f'%z for z in x],'fold %016x'%fold(v))
w=list(v);w[2]=b(f32(0.276322693));say('lane2 ->',f32(0.276322693),'fold %016x'%fold(w),'equal',fold(v)==fold(w),'abs diff',abs(f32(0.276322693)-x[2]),'sampled' if i%239==0 else 'not sampled (i%239!=0)')
log.close()
