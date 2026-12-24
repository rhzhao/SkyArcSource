from audit import *
from itertools import groupby
a=list(csv.DictReader(open('records.csv')))
m=list(csv.DictReader(open('motion.csv')))
tr=list(csv.DictReader(open('tracking.csv')))
assert len(a)==278 and len(m)==len(tr)==88
assert [r['number'] for r in m]==[r['number'] for r in tr]
assert all(r['prev_equal']=='False' for r in m if r['prev'])
idx={r['number']:r for r in a}
assert len(idx)==278
tags=collections.defaultdict(list)
visual=[]
for f in sorted(Path('.').glob('*.png'),key=lambda p:(int(p.name.split('_')[0]),p.name)):
 n,s,*crop=f.stem.split('_')
 r=idx[n]
 raw=Image.fromarray(load(n,s)[0])
 if crop:
  x,y,w,h=map(int,crop)
  raw=raw.crop((x,y,x+w,y+h))
  mode='原像素窗口'
 else:
  raw.thumbnail((880,620),Image.Resampling.LANCZOS);mode='全幅缩览'
 assert np.array_equal(np.asarray(raw),np.asarray(Image.open(f)))
 tags[n].append(f.name)
 visual.append(dict(number=n,side=s,mode=mode,source=r[s+'_path'],source_sha256=r[s+'_sha256'],review_file=f.name,sha256=sha(f.read_bytes())))
save('visual.csv',visual)
obj={97:'住宅街口与树缘',99:'暗部树丛与楼窗细亮点',101:'左上山坡林缘'}
for i,name in enumerate('桥塔拉索 树旁白墙 树与浅色场地交界 路旁树缘 住宅路口 住宅街口与树缘 立面窗格 桥面与水面 雪坡沟线 湖边树坡 岩壁植被 屋顶和尖塔 林缘住宅 蓝顶建筑 引桥细灯 小楼屋顶亮点 路旁树冠与细杆 暗部街区 圆顶楼屋沿 住宅树丛与楼窗 屋顶窗格 桥面细杆 坡面细亮线 山脊树缘 岩坡暗斑 街区墙缘 楼顶边角 路边立面'.split(),139):obj[i]=name
assert len(obj)==31
diffs=[];canonical={}
for r in a:
 n=r['number'];i=int(n)
 assert (r['file_equal']=='True')==(int(r['px'])==0)
 r['visual_files']=' '.join(tags[n])
 r['visual_basis']='本号目核' if tags[n] else '量化'
 r['diff_ref']=r['direction']=r['peak_region']=''
 r['owner']='03、05' if r['sample_id'] else '主线程'
 if int(r['px']):
  k=tuple(sorted([r[s+'_sha256'] for s in 'ab']))
  origin=canonical.setdefault(k,r)
  j=int(origin['number'])
  r['diff_ref']=origin['number']
  r['direction']='同序' if origin['a_sha256']==r['a_sha256'] else '逆序'
  r['peak_region']=obj[j]
  r['owner']='02、03、04'
  if not tags[n]:r['visual_basis']='同图对见 '+origin['number']
  assert all(any(f.startswith(f"{j}_{s}_") for f in tags[str(j)]) for s in 'ab')
  diffs.append(r)
assert len(diffs)==61 and len(canonical)==29
assert [int(r['number']) for r in diffs]==[*range(97,102),*range(139,167),*range(195,223)]
save('review.csv',a);save('differences.csv',diffs)
print('视觉',len(visual),sum(bool(t) for t in tags.values()),' '.join(n for n in idx if tags[n]))
print('MADmax',max((abs(float(r['dY'])),r['number']) for r in m if r['prev']))
print('all repeat pairs',[(r['number'],r['same_capture_params']) for r in a if r['same_capture_params'] and int(r['number'])<int(r['same_capture_params'])])
