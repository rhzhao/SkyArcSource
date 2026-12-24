"""Find exact shared changes only when the underlying same-build reference bytes
also match. The digest includes BGRA *signed* changes, no forced visual threshold."""
from audit import *
def compare(batches):
 source=[];found=collections.defaultdict(list);by=collections.defaultdict(list)
 for name in batches:
  pix=rows(A/(name+'-pixels.csv'))
  runs={x['run']:x for x in rows(A/(name+'-audit.csv'))}
  for p in pix:
   if p['layer']!='final':continue
   base=next(t for t in pix if t['tag'] in ('F','XF') and t['layer']==p['layer'] and t['serial']==p['serial'])
   k=(runs[p['run']]['period'],p['serial'],base['img_sha'])
   if p['delta_sha']=='-':
    assert p['img_sha']==base['img_sha']
   else:
    ident=(*k,p['delta_sha'],p['img_sha'])
    found[ident].append(p)
   source.append((name,p,k))
   by[name,p['tag']].append((p,k))
 groups=[];pairs=[]
 for no,(k,ps) in enumerate(sorted(found.items()),1):
  if len(ps)<2:continue
  assert len({p['pixels'] for p in ps})==len({p['peak'] for p in ps})==1
  groups.append(dict(group=no,period=k[0],serial=k[1],n=int(ps[0]['pixels']),peak=ps[0]['peak'],runs=' '.join(p['run'] for p in ps),baseline=k[2],signed_change=k[3],candidate=k[4]))
 for ((na,ta),aa),((nb,tb),bb) in itertools.combinations(by.items(),2):
  if ta in ('F','XF') or tb in ('F','XF'):continue
  left={k:p for p,k in aa};right={k:p for p,k in bb};common=left.keys()&right.keys()
  if not common:continue
  changed={k for k in common if int(left[k]['pixels']) or int(right[k]['pixels'])}
  eq=[k for k in changed if left[k]['delta_sha']==right[k]['delta_sha'] and left[k]['img_sha']==right[k]['img_sha']]
  if not changed:continue
  pairs.append(dict(batch1=na,arm1=ta,batch2=nb,arm2=tb,common=len(common),changed=len(changed),same_nonzero=len(eq),same_changed_pixels=sum(int(left[k]['pixels']) for k in eq),all_same=int(len(eq)==len(changed)),different_frames=' '.join(sorted(k[1] for k in changed if k not in eq))))
 outcsv(A/'identical-changes.csv',groups);outcsv(A/'arm-changes.csv',pairs)
 print('sets, individual images, repeated signed difference groups',len(batches),len(source),len(groups))
if __name__=='__main__':compare(sys.argv[1:])
