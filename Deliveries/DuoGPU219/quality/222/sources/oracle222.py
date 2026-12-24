"""Independent mobile eight-packet expectations, never inferred from test output."""
import csv,hashlib,struct,re
from pathlib import Path
from collections import defaultdict
M=(1<<64)-1
PACKETS=('atlas150/01','atlas150/02','atlas152/03','atlas152/04','atlas150/05','atlas152/06','atlas150/07','atlas154/08')
REGIONS=('old','near','far','rest')
COHORT=('base','remove','move','rebuild','paint','undo','redo','reject')
def need(test,why):
 if not test:raise ValueError(why)
def frozen(path):
 data=path.read_bytes()
 need(hashlib.sha256(data).hexdigest()=='26ac6a854816324afe07a6e972917b5fc9adfeac7864a9f6a383ab356bb4bfbd','unrecognized oracle')
 z={(r['source'],r['kind'],int(r['tier']),r['region']):(int(r['n']),int(r['m'],16)) for r in csv.DictReader(data.decode().splitlines())}
 need(len(z)==150,'oracle size')
 return z
def plus(a,b,s=1):return a[0]+s*b[0],(a[1]+s*b[1])&M
def want(z,edit,kind,tier=-1,region='all',absolute=False):
 need(edit in COHORT,'unknown edit')
 item=lambda k:z[k,kind,tier,region]
 w=item('base') if absolute else (0,0)
 if edit=='paint':return plus(w,item('paintDelta'))
 if edit in ('remove','move','redo','rebuild'):
  if kind=='paint' and edit!='remove':return w
  w=plus(w,item('old'),-1)
  if edit!='remove':w=plus(w,item('far' if edit=='rebuild' else 'near'))
 return w
def table_set(pub):
 agg=defaultdict(lambda:(0,0));seen=set();indices=defaultdict(set)
 for e in pub:
  if e.get('kind')!='content':continue
  name,ch=e['name'],e['ch']
  d=re.fullmatch(r'district/(0|[1-9][0-9]*)(/paint)?',name)
  if d:
   what='table' if d[2] else 'triangles'
   need(e['what']==what and (ch=='material' if d[2] else ch in ('main','mirror','shadow')),'invalid district row')
   indices[ch].add(int(d[1]))
  need((ch,name,e['what']) not in seen,'duplicate source')
  seen.add((ch,name,e['what']))
  if e['what']=='triangles':
   for field in ('n','m'):
    got=sum(int(v[field],16) if field=='m' else v[field] for v in e['regions'].values())
    need((got&M==int(e['all'][field],16)) if field=='m' else got==e['all']['n'],'regional aggregate inconsistent')
   continue
  if ch!='material':continue
  need(e['what']=='table' and e['row']==16 and e['all']['n']*16==e['bytes'],'bad vertex or surface layout')
  key='district' if d else name
  need(key in ('district','city/paint')or re.fullmatch(r'surfaces/[0-4]',key),'unknown material table')
  agg[key]=plus(agg[key],(e['all']['n'],int(e['all']['m'],16)))
 need(set(indices)=={'main','mirror','shadow','material'}and len(set(map(frozenset,indices.values())))==1,'inconsistent page sets')
 need(indices['main']==set(range(len(indices['main']))),'missing page')
 need(set(agg)=={'district','city/paint'}|{f'surfaces/{i}'for i in range(5)},'missing material source')
 return dict(agg)
def live(g):
 need({(k[1],k[2]) for k in g if k[0]=='blas' and k[1].startswith('class/')}=={('class/'+str(i),p)for i in range(5)for p in REGIONS},'incomplete BLAS classes')
 levels={int(part[-1]) for (ch,part,site),val in g.items() if ch=='blas' and part.startswith('class/') and val[0]}
 need(levels and levels==set(range(len(levels))),'non-prefix mobile BLAS levels')
 return levels
def inspect(z,by,tables):
 records=[];fail=[];base=by['base'];bt=tables['base'];tiers=live(base)
 def compare(edit,ch,item,r,actual,expected,scope):
  ok=actual==expected
  records.append(dict(edit=edit,ch=ch,item=item,site=r,scope=scope,n=actual[0],m=f'{actual[1]:016x}',expect_n=expected[0],expect_m=f'{expected[1]:016x}',ok=ok))
  if not ok:fail.append(f'{edit} {ch} {item} {r} {scope} differs from packet')
 for e,g in by.items():
  if live(g)!=tiers:fail.append(f'{e} different BLAS profile');continue
  need(set(base)==set(g),'missing or added geometry source')
  for ch in ('main','mirror','shadow'):
   for s in REGIONS:
    compare(e,ch,'district',s,g[ch,'district',s],want(z,e,'district',-1,s,True),'absolute')
  for i in range(5):
   k=f'class/{i}';n=0
   for s in REGIONS:
    key=('blas',k,s);n+=g[key][0]
    goal=want(z,e,'class',i,s)if i in tiers else (0,0)
    compare(e,'blas',k,s,plus(g[key],base[key],-1),goal,'delta')
    if i in tiers and s!='rest':
     district=want(z,e,'class',i,s,True)
     if district[0]>g[key][0]:fail.append(f'{e} {k} {s} count below packet lower bound')
   row='surfaces/'+str(i)
   compare(e,'material',row,'all',plus(tables[e][row],bt[row],-1),want(z,e,'surface',i)if i in tiers else (0,0),'delta')
   need(n==tables[e][row][0],'surface/BLAS row count mismatch')
  compare(e,'material','district/paint','all',tables[e]['district'],want(z,e,'paint',absolute=True),'absolute')
  compare(e,'material','city/paint','all',tables[e]['city/paint'],bt['city/paint'],'unchanged')
  for (ch,k,s),a in g.items():
   if (ch=='blas' and k.startswith('class/')) or k=='district':continue
   compare(e,ch,k,s,a,base[ch,k,s],'unchanged')
 return records,fail
def controls(z):
 import copy
 cases=[]
 def reject(label,fn):
  try:
   f=fn()
   if not f:raise AssertionError('accepted '+label)
  except (ValueError,KeyError):pass
  cases.append(label)
 for cap in range(1,6):
  by={};tables={}
  for e in COHORT:
   g=by[e]={};t=tables[e]={'district':want(z,e,'paint',absolute=True),'city/paint':(15342,5975)}
   for s in REGIONS:
    for ch in ('main','mirror','shadow'):g[ch,'district',s]=want(z,e,'district',-1,s,True)
    for i in range(5):g['blas',f'class/{i}',s]=want(z,e,'class',i,s,True) if i<cap else (0,0)
   for i in range(5):t[f'surfaces/{i}']=want(z,e,'surface',i,'all',True) if i<cap else (0,0)
  need(not inspect(z,by,tables)[1],'positive')
  for e,k in [('move',('main','district','near')),('redo',('shadow','district','old')),('rebuild',('mirror','district','far')),('remove',('blas','class/0','old')),('base',('main','district','rest'))]:
   mutant=copy.deepcopy(by);mutant[e][k]=plus(mutant[e][k],(0,1))
   reject(f'{cap} {e} same count position {k}',lambda:inspect(z,mutant,tables)[1])
  for e,k in [('paint','district'),('paint','surfaces/0'),('undo','city/paint'),('reject','district')]:
   mt=copy.deepcopy(tables);mt[e][k]=plus(mt[e][k],(0,1))
   reject(f'{cap} {e} same count recolour {k}',lambda:inspect(z,by,mt)[1])
  mg=copy.deepcopy(by);del mg['base']['blas','class/4','old']
  reject(f'{cap} missing raw class',lambda:inspect(z,mg,tables)[1])
 return cases
if __name__=='__main__':
 import sys,json
 z=frozen(Path(sys.argv[1]))
 cases=controls(z)
 print(json.dumps(dict(profiles=5,positive_modes=40,rejected=cases),indent=1))
