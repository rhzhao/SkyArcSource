"""Check independently decoded R6 data without pairing distinct runs as one shot."""
import io,collections,csv,hashlib,sys,json
from pathlib import Path
assert __debug__ and sys.dont_write_bytecode
D=Path(__file__).resolve().parents[2]; A=D/'analysis'
def digest(b):return hashlib.sha256(b).hexdigest()
def raw(p):
 assert p.is_file()and p.resolve()==p and p.is_relative_to(D)
 return p.read_bytes()
def manifest(p,h=None):
 s=raw(p)
 assert not h or digest(s)==h
 z={}
 for line in s.decode().splitlines():
  sha,k=line.split('  ',1)
  assert k not in z and '/'not in k
  v=raw(p.parent/k);assert digest(v)==sha
  z[k]=v
 return z
def table(m,k):
 src=csv.DictReader(io.StringIO(m[k+'.csv'].decode()),strict=True);r=list(src)
 assert r and all('' not in v.keys()and None not in [*v.keys(),*v.values()]for v in r)
 return r
def keyed(r,keys):
 key=lambda t:tuple(t[k]for k in keys.split())
 z={key(t):t for t in r}
 assert len(z)==len(r)
 return z
def xyz(r):return tuple(int(r[k])for k in ('serial','x','y'))
def triple(r):return (r['group'],*xyz(r))
def run():
 q=A/'n6final-formal/results.sha256'; p=A/'n6final-focus-formal/results.sha256'
 z=manifest(q);g=manifest(p);a=manifest(A/'norm6-formal/results.sha256','6790e3304fe6d6c843e0fe08782b93f56ffd4830efd8591d769905963c4b81f3')
 b=manifest(D/'jobs/E2/r6/handoff.sha256','49cf55dae2afed77bdd8f3617b3b5ecb60ed6225212654b215e75e1248802f76')
 out=dict(inputs={str(f.relative_to(D)):digest(raw(f)) for f in(q,p,D/'jobs/E2/r6/handoff.sha256')})
 for nm in ('fields','frames','historical','rgba'):assert z[nm+'.csv']==a[nm+'.csv']
 old={s for s in a['inputs.sha256'].splitlines()if not s.endswith(b'/inspect_normals.py')}
 new={s for s in z['inputs.sha256'].splitlines()if not s.endswith(b'/inspect_normals.py')}
 assert new==old and len(new)==5148
 out['reader_data_lock']=len(new)
 files=keyed(table(z,'fields'),'run serial rep tag')
 e=keyed(table(b,'files'),'run serial rep tag')
 assert len(files)==5092 and files.keys()==e.keys()
 for k,v in files.items():assert v['sha']==e[k]['sha']and v['bytes']==e[k]['bytes']
 out['files']=len(files);out['bytes']=sum(int(r['bytes'])for r in files.values())
 pairs=keyed(table(z,'pairs'),'left right serial')
 own=keyed(table(a,'pairs'),'left right serial')
 assert len(pairs)==912 and pairs.keys()==own.keys()
 cnt=collections.Counter()
 for r in table(b,'pairs'):
  k=(r['left']+'_'+r['rep_a'],r['right']+'_'+r['rep_b'],r['serial']);u=pairs.pop(k)
  modes=r['left'][-1]+r['right'][-1]
  assert not u['input_mismatch'] and all(r[t]=='0' for t in 'globals rev tiles traffic fine cloud shadow leaves'.split())
  for t in 'main post planar mainZ planarZ'.split():assert r[t]==u[t]
  for t,v in (('key_low31','receiver'),('branch_bit','derived'),('local','local'),('dx','dx'),('dy','dy'),('n','normal'),('footprint','footprint'),('paintW','paintW'),('record_any','difference'),('colour_and_record','coincident')):
   present=(modes=='NN'or t=='key_low31'and 'F'not in modes)
   if present:assert r[t]==u[v]
   else:assert r[t]=='NA'
  for t,v in own[k].items():
   if u[t]==v:continue
   assert modes=='NN' and v==''and t in ('inside_diffs','mix_diffs','incomplete_diffs')and u[t]=='0'
  if modes=='NN':
   assert u['mix_diffs']==u['difference'] and all(u[k]=='0'for k in ('inside_diffs','incomplete_diffs','class_shift_diffs','stamp_shift_diffs'))
   if not own[k]['mix_diffs']:cnt['restored_blank_NN_rows']+=1
  cnt[modes]+=1
 assert not pairs
 out['pair_counts']=cnt
 sums=table(z,'summary')
 for row in sums:
  if row['group']in ('n62-N','n64-N','n62-N__n64-N'):
   for suff in ('pairs','sum','union'):
    assert row['difference_'+suff]==row['mix_diffs_'+suff]!=''
    assert all(row[zone+'_diffs_'+suff]=='0'for zone in 'inside incomplete class_shift stamp_shift'.split())
 out['pair_count']=912
 events=table(z,'events');eo=table(a,'events');assert len(events)==len(eo)
 raw_masks=collections.Counter()
 for r,t in zip(events,eo):
  assert all(v==t[k]for k,v in r.items()if k not in ('blockL','blockR','mask'))
  for field,zone in [('before','blockL'),('after','blockR')]:
   assert (r[zone]=='3')==(int(r[field].split()[0],16)==0)
  if r['blockL']==r['blockR']=='3':
   assert r['mask']=='no-stamp-both' and r['serial']=='524' and r['main']=='1' and r['aux']=='0'
   raw_masks[r['group']]+=1
  else:assert r==t
 out['events_unstamped_pair_rows']=raw_masks
 assert sum(raw_masks.values())==15
 pts=json.loads(b['points.json'])
 # E2 uses modal raw buffers. Match actual odd repeat against all other three
 # in the *same arm* with signed direction normalized after - before.
 rgb=collections.defaultdict(list);sig=collections.defaultdict(list)
 for r in table(z,'rgba'):
  if '__' not in r['group']and r['channel']=='main':rgb[triple(r)].append(r)
 for r in events:
  if '__'not in r['group'] and r['aux']=='1':sig[triple(r)].append(r)
 seen=set();cls=collections.defaultdict(set);axes=collections.Counter();locations=set();quads=set()
 for point in pts:
  s,x,y=xyz(point);k=point['run'],s,x,y;odd=point['rep']
  assert k not in seen
  seen.add(k)
  assert bool(point['colour'])==(k in rgb)and bool(point['record'])==(k in sig)
  def sign(row):
   l,r=int(row['left'][-1]),int(row['right'][-1])
   assert odd in (l,r) and l<r
   return 1 if odd==r else -1
  if k in rgb:
   assert len(rgb[k])==3
   for r in rgb[k]:
    f=sign(r);assert [f*int(r['d'+ch])for ch in 'RGBA']==point['dRGB']+[0]
    base=int(r['before' if f==1 else 'after'],16)
    assert [(base>>i)&255 for i in (16,8,0)]==point['rgb_base']
   cls['colour'].add((s,x,y));cls['colour '+k[0][-1]].add((s,x,y))
  if k in sig:
   assert len(sig[k])==3 and point['quad_kind']=='mixed'
   assert point['key']['derivative']==1
   for r in sig[k]:
    sign(r);assert r['blockL']==r['blockR']=='1'
    assert r['mask'].split('+')==['normal'if group=='n' else group for group in point['groups']]
    assert int(r['main'])==int(point['colour'])
    key=int(r['before'].split()[0],16)
    assert (key>>19&31,key&0x7ffff,key>>24&127)==tuple(point['key'][f]for f in ('page','tri','mat'))
   locations.add((k[0],s,odd));quads.add((k[0],s,odd,x//2,y//2))
   axes.update(t for t in point['groups']if t in ('dx','dy'))
   cls['record'].add((s,x,y));cls['both'if k in rgb else 'record only'].add((s,x,y))
 assert seen==rgb.keys()|sig.keys() and len(seen)==575
 idx=collections.defaultdict(set)
 for r in table(b,'coords'):
  p=xyz(r)
  assert p not in idx[r['class']]
  idx[r['class']].add(p)
 assert idx==cls
 out['distinct_by_class']={k:len(v) for k,v in cls.items()}
 out.update(changed_images=len(locations),quads=len(quads),axes=axes)
 assert len(locations)==22 and len(quads)==89 and sum(axes.values())==304
 reps=table(g,'repetitions')
 assert len(reps)==16 and all(r['points']=='258'and not any(int(r[t])for t in ('fields','main','class_shift','membership_shift'))for r in reps)
 out['rep_pairs_558']=len(reps)
 print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=='__main__':run()
