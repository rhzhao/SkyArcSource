"""Cross-check actual whole-draw writes and source-address diagnostic. No image conversions."""
from pathlib import Path
import json,csv,gzip,hashlib,sys,collections
import numpy as np
if not __debug__: raise RuntimeError
D=Path(__file__).resolve().parents[2]
L=D/'maclab'
X=D/'jobs/X1/r3'
out=D/'analysis'/sys.argv[1];out.mkdir()
def read(name):return list(csv.DictReader(name.open()))
def save(p,rows):
 with (out/p).open('x')as f:
  w=csv.DictWriter(f,rows[0].keys());w.writeheader();w.writerows(rows)
draws=read(X/'draws.csv');faces=np.fromfile(X/'faces.bin','<u4').reshape(-1,8)
cpu=list(csv.DictReader(gzip.open(X/'pixels.csv.gz','rt')))
assert all(int(r['x'])==704+i%128 and int(r['y'])==640+i//128 for i,r in enumerate(cpu))
cc=np.array([int(r['status'])for r in cpu])
ids=[];groups=[];runs=[];summaries=[];diffs=[];pre={};src={}
for j in (1,2,3):
 root=L/f'xscene-{j:02}'; log=(D/f'logs/xscene-{j:02}.log').read_text()
 assert log.count('test result: ok. 1 passed; 0 failed;')==1
 cmds=read(root/'draws.csv')
 sig=lambda a:[tuple(r[k]for k in ('page','first_index','end_index','index_bytes')) for r in a]
 assert sig(cmds)==sig(draws) and all(r['alternate']=='0' and r['serial']=='325' and r['rep']=='1' for r in cmds)
 assert len(cmds)==36 and sum(int(r['end_index'])-int(r['first_index'])for r in cmds)==6341445*3
 a,b=read(root/'observed.csv')
 assert all(b[k]==v for k,v in dict(role='read',library='2',origin='F',rt='true',planar='true',uploads='0',charged='0',sha='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378').items())
 assert (root/'globals.bin').read_bytes()==(L/'xscene-01/globals.bin').read_bytes()
 assert len((root/'globals.bin').read_bytes())==768
 rows=read(root/'pilot.csv'); assert len(rows)==12
 for g in ['full','select']:
  n=1536*1081 if j!=1 and g=='full' else 12288
  rw=[r for r in rows if r['geometry']==g]
  assert [r['step']for r in rw]==['A1',*('DCB' if j==3 else 'BCD'),'A2','N']
  x={r['step']:np.fromfile(root/f"{g}-{r['step']}.bgra",'u1').reshape(n,4)for r in rw}
  assert not x['N'].any() and not np.any(x['A1']!=x['A2'])
  for r in rw:
   assert (int(r['draws']),int(r['faces']))==((36,6341445) if g=='full' else(7,43871))
   assert int(r['invalid_alpha'])==0 and int(r['active'])==np.sum(x[r['step']][:,3]==255)
   assert r['resolve']==str(r['step']in ['N','D']).lower()
  for a,b in [('A1','A2'),('A1','B'),('B','C'),('C','D'),('A1','D'),('A1','N')]:
   dif=x[b].astype('i2')-x[a].astype('i2')
   groups.append(dict(run=j,geom=g,cells=n,lhs=a,rhs=b,changed=int(np.any(dif,axis=1).sum()),peak=int(abs(dif).max()),opaque=int((x[a][:,3]==255).sum()),refsha=hashlib.sha256(x[a]).hexdigest()))
   assert (b=='N')==bool(dif.any())
  roi=x['A1']if n==12288 else x['A1'].reshape(1081,1536,4)[640:736,704:832].reshape(-1,4)
  if j>1:assert np.array_equal(roi,pre[g])
  pre[g]=roi
  if j==1:continue
  raw=np.fromfile(root/f'{g}.id32x4','<u4').reshape(12288,4)
  if j==3:assert np.array_equal(raw,src[g][0])
  mask=raw[:,0]>0
  assert np.array_equal(roi[:,3]==255,mask) and not raw[~mask].any()
  key=np.zeros(len(raw),'<u4')
  for i,dr in enumerate(draws):
   selected=raw[:,0]==i+1
   if not selected.any():continue
   tid=raw[selected,1]-1
   if g=='select':
    match=faces[faces[:,5]==i]
    assert len(match)==int(dr['selected_triangles']) and tid.max()<len(match)
    off=match[tid,1]
   else:off=int(dr['first_index'])+3*tid
   assert np.all(off%3==0)and off.min()>=int(dr['first_index'])and off.max()<int(dr['end_index'])
   key[selected]=(int(dr['page'])<<24)|(off//3+1)
  assert np.array_equal(key>0,mask)
  src[g]=(raw,key)
  for vp in ('','snap_'):
   col=('all'if g=='full'else 'selected')
   cpu_key=np.array([int(r[vp+col+'_key_hex'],16)for r in cpu])
   ids.append(dict(run=j,geom=g,model=vp or 'raw',disagreement=int((cpu_key!=key).sum()),keys=int(len(np.unique(key[mask]))),coverage=int(mask.sum())))
 if j==1:continue
 fg,bg=src['full'],src['select']
 a,b=pre['full'],pre['select']
 color=np.any(a!=b,axis=1);changed=fg[1]!=bg[1]
 summaries.append(dict(run=j,raster_colors=int(color.sum()),diag_sources=int(changed.sum()),different_support=int((color!=changed).sum()),different_from_cpu=int((changed!=(cc>0)).sum()),missing=int((bg[1]==0).sum()),replaced=int((changed&(bg[1]>0)).sum())))
 for i in np.where((color!=changed)|(changed!=(cc>0)))[0]:
  e=dict(run=j,x=i%128+704,y=i//128+640,base_status=cc[i])
  for g,m in zip(('full','select'),(fg,bg)):
   e[g+'_key']=f'{m[1][i]:08x}'
   e[g+'_depth']=f'{m[0][i,2]:08x}'
   e[g+'_raw']=float(m[0][i,3].view('f4'))
   e[g+'_color']=' '.join(map(str,pre[g][i]))
  diffs.append(e)
save('pairs.csv',groups);save('keys.csv',ids);save('coverage.csv',summaries)
if diffs:save('discord.csv',diffs)
for p in [*sorted(L.glob('xscene-0[123]/*')),X/'draws.csv',X/'pixels.csv.gz',X/'faces.bin',X/'vertices.bin',X/'camera.f32',Path(__file__).resolve()]:
 assert p.is_file()and not p.is_symlink()
 with (out/'inputs.sha256').open('a')as f: print(hashlib.sha256(p.read_bytes()).hexdigest(),p.relative_to(D),sep='  ',file=f)
print(summaries,ids[:4])
