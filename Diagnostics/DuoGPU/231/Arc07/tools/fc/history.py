"""Reconcile the original F control set across capture lengths. No coalescing timing or trials."""
from check import *
import re
def verify(out):
 root=D/'analysis/lab2a'
 if sha(root/'evidence.sha256')!='4c89468698fdd5f54df62cbcc85162bdb4658886f9acad7d4493e9894fd87ec9':raise RuntimeError('source')
 tags={}
 for ln in (root/'evidence.sha256').read_text().splitlines():
  dig,name=ln.split('  ')
  assert name not in tags and '..'not in Path(name).parts and not name.startswith('/')
  assert sha(D/name)==dig
  tags[name]=dig
 assert len(tags)==1044
 # Supplementary inventory. Recipes and the failure are included, without reclassifying the old link receipts.
 controls=[]
 for p in [D/'tools/metalhost',D/'tools/metalstage',D/'tools/hlp/r1',D/'jobs/B2/constants/out',L/'r2a-f',D/'tools/fc',D/'tools/glass']:
  for x in p.rglob('*'):
   if x.is_file()and '__pycache__'not in x.parts:
    assert not x.is_symlink()
    tags[str(x.relative_to(D))]=sha(x)
 for p in [D/'logs/r2a-f.log',L/'fc-lock.sha256',L/'hlp-lock.sha256',root/'reads.csv',root/'signed.csv',root/'evidence.sha256']:
  tags[str(p.relative_to(D))]=sha(p)
 assert 'assertion failed: r.frames == 0' in (D/'logs/r2a-f.log').read_text() and not any((L/'r2a-f').glob('*.bgra'))
 actions=read(root/'reads.csv')
 assert len(actions)==959 and sum(int(a['calls'])for a in actions)==27081
 links=[];ff=defaultdict(list);all_arms=defaultdict(set)
 for r in actions:
  run=r['run'];mode=r['mode'];all_arms[run].add(mode);s=int(r['serial'])
  assert r['sha256']==tags[f"maclab/{run}/{s}-{int(r['rep']):04d}.bgra"]
  if mode=='F':ff[s].append(r)
 assert len(all_arms)==17
 for run,mm in all_arms.items():
  assert len(mm)==1;mode=next(iter(mm));log=(D/f'logs/{run}.log').read_text()
  have=[k[k.index('LAB_LINK,'):].rsplit(',',1)[0] for k in log.splitlines()if 'LAB_LINK,' in k]
  exp=[]
  if mode in ['HLP','P1A','P1B']:
   for lib,fn in [(2,'daylight'),(3,'clear_dusk')]:
    p=(D/f'tools/hlp/r1/{fn}-HLP.metal')if mode=='HLP'else D/f'jobs/B2/constants/out/{fn}-FC.metal'
    ps='facade_fs'if mode=='HLP'else'n01_facade_fs'
    exp.append(f'LAB_LINK,{mode},{lib},{sha(p)},{ps}')
  assert exp==have and len(have)==log.count('LAB_LINK,')
  assert {r['library']for r in read(L/run/'routes.csv')}=={'2'}
  links.append(dict(run=run,actual_route=mode,daylight=1,clear_dusk_drawn=0,library_links=len(have),constant='unknown_at_runtime'if mode.startswith('P1')else'none',eligible=0))
 for ex in ['F','COPY','TRUE','FC']:
  names=[f'r3{k}-{ex.lower()}'for k in 'abcd']
  if ex=='F':continue
  for nm in names:
   log=(D/'logs'/f'{nm}.log').read_text()
   expect=[r for r in log.splitlines()if 'LAB_LINK,'in r]
   assert len(expect)==1
   for mutant in [log.replace(expect[0],''),log+'\n'+expect[0]+'\n',log.replace('n01_facade_fs','facade_fs'),log.replace('LAB_LINK,P1B,2,','LAB_LINK,P1B,3,'),log.replace(expect[0],expect[0]+':false')]:
    try:link_check(mutant,expect)
    except AssertionError:controls.append('refused')
    else:raise ValueError('missed link fault')
 assert len(controls)==60
 assert sorted(ff)==[211,*range(289,349),490,*range(520,580),610]
 pairs=[];classes=[]
 for s,items in sorted(ff.items()):
  def label(r):return r['run']+'#'+r['rep']
  count=Counter(r['sha256']for r in items)
  assert len(count)>=1
  for z,ct in count.items():
   classes.append(dict(serial=s,images=len(items),processes=len({r['run']for r in items}),sha256=z,count=ct,runs='|'.join(label(r)for r in items if r['sha256']==z)))
  for a,b in itertools.combinations(items,2):
   pairs.append(dict(serial=s,left=label(a),right=label(b),same_process=int(a['run']==b['run']),identical=int(a['sha256']==b['sha256'])))
  if s in (211,325,490,565,610):
   assert len(items)==26 and len({r['run']for r in items})==12
 distinct=Counter(r['serial']for r in classes)
 assert {s for s,k in distinct.items()if k>1}=={296,325,524,558}
 out.mkdir();write(out/'baseline-pairs.csv',pairs);write(out/'baseline-classes.csv',classes);write(out/'legacy-links.csv',links)
 (out/'inputs.sha256').write_text(''.join(f'{s}  {p}\n'for p,s in sorted(tags.items())))
 print(dict(inputs=len(tags),links=len(links),tests=len(controls),ref_pictures=sum(map(len,ff.values())),pairs=len(pairs),different=sum(1-r['identical']for r in pairs)))
if __name__=='__main__':verify(D/'analysis'/sys.argv[1])
