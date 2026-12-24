from pathlib import Path
import re,csv,json,statistics as st,hashlib,sys,collections,itertools,math
from run import sha,rows,mask,M,D,a1,b1
import numpy as np
A=M/'analysis'; FS=M/'work/host/graphics/src/apple/bench219/F'
def outcsv(f,a):
 if not a:return
 with open(f,'w',newline='') as h:
  w=csv.DictWriter(h,a[0].keys());w.writeheader();w.writerows(a)
def batch(name,verify=0):
 b=[];attempts=collections.defaultdict(list)
 for p in sorted((M/'logs').glob(name+'*-*.json')):
  m=re.fullmatch(name+r'(r[0-9]+)?-(\d+)-(\w+)\.json',p.name)
  if not m:continue
  d=json.loads(p.read_text())
  hot=d.get('rejected')=='thermal'
  if hot:
   assert not d.get('complete') and not d['overlap'] and d['exit']==0 and d['peak_heat']>=(2 if d['read'] else 1)
   f=M/'runs'/p.stem/'observed.csv'
   assert sha(f)==d['files']['observed.csv'] and d['peak_heat']==max(max(int(r[t])for t in ('heat','heat_before'))for r in rows(f))
  attempts[int(m.group(2))].append((m.group(3),d.get('complete',False),bool(d.get('overlap')) or hot))
  if not d.get('complete'):continue
  assert not d['overlap'] and d['samples'] and d['exit']==0 and d['peak_heat']<=1,p
  assert d['name']==p.stem and d['tag']==m.group(3) and d['env']['SKYARC_TEST_ID']==d['name']
  d['i']=int(m.group(2)); d['root']=M/'runs'/p.stem;root=d['root']
  if verify:
   assert sha(M/'archive'/d['binary'])==d['exe_sha']
   for n,h in dict(d['files'],**d.get('taps',{})).items():
    assert sha(root/n)==h,(d['name'],n)
  d['o']=rows(root/'observed.csv');d['r']=rows(root/'routes.csv');d['dr']=rows(root/'draws.csv')
  d['platform']=json.loads((root/'platform.txt').read_text().splitlines()[-1])
  assert 'active=true' in d['platform']['rt'] and d['platform']['actual']=='F' and d['platform']['partial']==''
  assert all(x['sha']==d['platform']['libs'][['daylight','clear_dusk'][d['period']]]['sha256'] for x in d['o'])
  d['log']=p.with_suffix('.log').read_text()
  d['seqs']=re.findall('MAC_SEQ,.*',d['log'])
  d['formal']=[x for x in d['o'] if x['role']!='warm']
  assert len(d['o'])==len(d['r'])
  assert all((x['serial'],x['rep'],x['role'])==(y['serial'],y['rep'],y['role']) for x,y in zip(d['o'],d['r']))
  d['pts']=[int(x['serial']) for x in d['formal']];d['poses']=sorted(set(d['pts']))
  assert d['poses']==[int(v) for v in d['env']['SKYARC_POINTS'].split(',')]
  if d['seq']:assert len(d['seqs'])==len(d['formal'])
  d['coverage']=collections.defaultdict(int)
  group=collections.defaultdict(list)
  for x in d['dr']:
   group[x['serial'],x['rep']].append(x)
  assert group
  full_d=0;hit_d=0
  for r in d['r']:
   key=r['serial'],r['rep'];dr=group[key]
   assert (dr or d["seq"]) and len(dr)==sum(1 for x in dr if int(x['index_bytes']) in (2,4) and (int(x['end_index'])-int(x['first_index']))>0 and (int(x['end_index'])-int(x['first_index']))%3==0)
   assert sum(int(x['alternate']) for x in dr)==int(r['active_draws'])
   assert int(r['pages'])==22
   if 'facade_binds' in r:assert int(r['facade_binds'])==(len({v['page'] for v in dr}) if d['env'].get('MAC_DEFER')=='1' else 22)
   if r['role']!='warm':
    for x in dr:
     cnt=int(x['end_index'])-int(x['first_index'])
     full_d+=1;hit_d+=int(x['alternate'])
     d['coverage']['all']+=cnt;d['coverage']['sel']+=cnt*int(x['alternate'])
  if 'MAC_DIGEST' in d['env'] and d['env'].get('MAC_RULE')=='set':
   assert sha(d['env']['MAC_SOURCE'])==d['env']['MAC_DIGEST']
   ak=int(d['env']['MAC_ALLOW'],16);anyk=int(d['env']['MAC_ANY'],16)
   if d['read']:
    mm=re.findall(r'MAC_PAGE,([0-9,]+),([a-f0-9]+),(true|false),(\d+),(\d+),([01])',d['log'])
    assert len(mm)==22*len(d['formal']),(len(mm),d['name'])
    picked=set()
    for meta,he,same,n37,glass,alt in mm:
     assert same=='true'
     mk=int(he,16); idx,vc,v31,crc,icrc=map(int,meta.split(','))
     assert [vc,v31,crc,icrc]==pageMeta[idx]
     assert bool(int(alt))==(mk>0 and not (mk&~ak) and (not anyk or bool(mk&anyk)))
     if int(alt):picked.add(idx)
    assert all(int(x['alternate'])==int(int(x['page']) in picked) for x in d['dr'])
    if d['tag'] in ['A1','AW','AP','A0','Pcopy','P1B']:assert picked==set(range(1,23))-{19}
    if d['tag'] in ['Bm','B0']:assert picked==set(range(12,18))
  if 'SKYARC_XFULL' in d['env']:
   k=d['env']['SKYARC_XFULL'];sw=rows(root/'switch.csv')
   assert len(sw)==len(d['o'])
   for j,x in enumerate(sw):
    assert x['variant']==k and x['aux']==str(k in 'CDN').lower() and x['resolve']==str(k in 'DN').lower() and x['mask']==str(k in 'CD').lower() and int(x['applied'])==(0 if k=='F' else j+1)
   if k!='F':
    bound=re.findall('xresolve kind=(.) resolve=(\\w+) sha=([a-f0-9]{64})',d['log'])
    assert bound and all(y[0]==k for y in bound)
    if d['tag'] in ('X1','X2'):
     assert all(t==d['env']['SKYARC_X_RESOLVE'] and h==sha(Path(d['cwd'])/'graphics/src/apple'/('xresolve_'+t+('_clear_dusk' if d['period'] else '')+'.metal')) for _,t,h in bound)
  d['figures']=dict(run=d['name'],binary=d['binary'],tag=d['tag'],period=d['period'],read=d['read'],n=len(d['formal']),heat=d['peak_heat'],samples=d['samples'],any_uploads=sum(int(x['uploads'])>0 for x in d['formal']),cpu_encode=round(st.median(float(x['cpu_ms']) for x in d['formal']),4),max_alloc_mib=round(max(int(x['allocated']) for x in d['formal'])/1048576,2),hits=hit_d,draws=full_d,tri_pct=round(d['coverage']['sel']*100/d['coverage']['all'],3))
  b.append(d)
 b.sort(key=lambda d:d['i'])
 plan=M/'logs'/(name+'-plan.json')
 if not b:
  assert not attempts and not plan.exists(),(name,'no successful result')
  return []
 assert sorted(attempts)==list(range(1,len(b)+1)),(name,'missing arm',list(attempts))
 assert [d['i'] for d in b]==list(range(1,len(b)+1)),(name,'duplicate or absent arm')
 if plan.exists():
  req=json.loads(plan.read_text())
  assert req['tags']==[d['tag'] for d in b]
  assert all((d['exe_sha'],d['driver'],d['guard'],d['period'],d['read'],d['seq'],d['poses'])==(req['executable'],req['driver'],req['guard'],req['period'],req['read'],req['sequence'],req['points']) for d in b),name
 for d in b:
  assert all(t==d['tag'] and (complete or overlap) for t,complete,overlap in attempts[d['i']]),(name,d['i'],'unaccounted attempt',attempts[d['i']])
  if not d['read']:assert d['peak_heat']==0
  assert d['peak_heat']==max(max(int(x['heat']),int(x.get('heat_before',0))) for x in d['o']),d['name']
  if d['env'].get('MAC_MULTI'):
   slots=rows(d['root']/'multi.csv')
   all_slots=set(range(1,1+len((d['root']/'multi-plan.tsv').read_text().splitlines())))
   active={int(x['slot']) for x in slots if int(x['slot']) and x['role']!='warm' and int(x['draws']) and int(x['indices'])}
   assert active and (active==all_slots or (d['seq'] and d['read'])),(d['name'],active,all_slots)
 f=b[0];fields='serial t rep role library origin sha rt planar uploads charged eye_x eye_y eye_z px py pz'.split()
 for d in b:
  assert f['exe_sha']==d['exe_sha'] and f['platform']==d['platform'] and f['seqs']==d['seqs']
  assert len(f['o'])==len(d['o'])
  for x,y in zip(f['o'],d['o']):
   for key in fields:assert x[key]==y[key],(d['name'],x['serial'],key,x[key],y[key])
  assert len(f['dr'])==len(d['dr'])
  assert all(all(x[t]==y[t] for t in x if t!='alternate') for x,y in zip(f['dr'],d['dr']))
 assert len(set(x['i'] for x in b))==len(b)
 outcsv(A/(name+'-audit.csv'),[d['figures'] for d in b])
 return b
pageMeta={int(q['page']):[int(q[n]) for n in ('vertices','v31','vcrc','icrc')] for q in rows(M/'jobs/AB/r1/pages.csv')}
def frame(d,x,layer=''):
 return d['root']/layer/('%02d-%04d.bgra'%(int(x['serial']),int(x['rep'])))
def dimensions(p):return (768,541) if p.parent.name=='planar' else (1536,1081)
def read(p):
 w,h=dimensions(p);return np.fromfile(p,np.uint8).reshape(h,w,4)
def images(name,b):
 refs=[d for d in b if d['tag'] in ['F','XF']]
 assert len(refs)>=2
 rr=[]
 for layer in (['','main','planar'] if (b[0]['root']/'main').exists() else ['']):
  for x in b[0]['formal']:
   r=read(frame(refs[0],x,layer))
   lo=r.copy();hi=r.copy()
   for d in refs[1:]:
    t=read(frame(d,x,layer));lo=np.minimum(lo,t);hi=np.maximum(hi,t)
   for d in b:
    path=frame(d,x,layer);q=read(path)
    assert q.shape==r.shape
    diffmask=(q.view('<u4')!=r.view('<u4')).reshape(q.shape[:2])
    num=int(diffmask.sum());peak=n32=n8=nalpha=s_d=out=exmax=0;px=py=-1;sighash='-';mag=0
    if num:
     a=q[diffmask];v=a.astype(np.int16)-r[diffmask];delta=np.max(np.abs(v),axis=1);peak=int(delta.max());n32=int((delta>=32).sum());n8=int((delta>=8).sum());nalpha=int(np.count_nonzero(v[:,3]));s_d=int(np.abs(v).sum())
     mag=int(np.count_nonzero((a[:,0]>155)&(a[:,2]>155)&(a[:,1]<100)))
     exc=a.astype(np.int16)-np.maximum(lo[diffmask],np.minimum(hi[diffmask],a));exmax=int(np.abs(exc).max());out=int(np.any(exc!=0,axis=1).sum())
     where=np.flatnonzero(diffmask).astype('<u4');py,px=divmod(int(where[np.argmax(delta)]),q.shape[1])
     sighash=hashlib.sha256(where.tobytes()+v.astype('<i2').tobytes()).hexdigest()
    rr.append(dict(run=d['name'],tag=d['tag'],serial=x['serial'],layer=layer or 'final',pixels=num,peak=peak,n8=n8,n32=n32,alpha=nalpha,magenta=mag,outside=out,max_out=exmax,peak_x=px,peak_y=py,L1=s_d,delta_sha=sighash,img_sha=sha(path)))
 outcsv(A/(name+'-pixels.csv'),rr)
 out=[]
 for d in b:
  for layer in ['final','main','planar']:
   q=[z for z in rr if z['run']==d['name'] and z['layer']==layer]
   if not q:continue
   out.append(dict(run=d['name'],tag=d['tag'],layer=layer,images=len(q),different=sum(z['pixels']>0 for z in q),pixels=sum(z['pixels'] for z in q),peak=max(z['peak'] for z in q),n32=sum(z['n32'] for z in q),outside=sum(z['outside'] for z in q),max_out=max(z['max_out'] for z in q),most=max(z['pixels'] for z in q),magenta=sum(z['magenta'] for z in q)))
   if layer=='final': print(*out[-1].values())
 outcsv(A/(name+'-quality.csv'),out)
if __name__=='__main__':
 for n in sys.argv[1:]:
  bb=batch(n,verify=1)
  if bb and bb[0]['read']:images(n,bb)
  else:print(n,len(bb))
