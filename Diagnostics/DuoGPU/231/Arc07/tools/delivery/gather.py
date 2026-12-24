"""Static report subset. Mirror the exact versions used, never re-run a workload."""
from prepare import *
import re
import records
old=P.parent/'DuoGPU230-Plan'/'loop.html'
def lock(root,names,prefix,key=None):
 manifest=read(root/'results.sha256',key).decode().splitlines()
 manifest={p:h for h,p in (s.split('  ',1)for s in manifest)}
 ret={}
 for name in names.split():
  f=name+'.csv'
  ret[name]=rows(copy(root/f,E/(prefix+name+'.csv'),manifest[f]))
 return ret
def get_team():
 ico=re.findall('<svg viewBox="0 0 24 24" aria-hidden="true">.*?</svg>',read(old).decode())
 assert len(ico)>=5
 icons=ico[:5]+['<svg viewBox="0 0 24 24" aria-hidden="true">'+ic+'</svg>'for ic in [
 '<path d="M3 12h5l2-7 4 14 2-7h5"/><rect x="1" y="2" width="22" height="20" rx="4"/>',
 '<path d="M12 2 3 6v5q1 7 9 11 8-4 9-11V6Z M8 12l3 3 5-6"/>',
 '<path d="M1 12q11-17 22 0-11 17-22 0Z"/><circle cx="12" cy="12" r="4"/>',
 '<circle cx="12" cy="12" r="10"/><path d="m17 7-3 7-7 3 3-7z"/>']]
 teams=[];assert len(icons)==len(records.teams)
 for icon,(i,name,roles)in zip(icons,records.teams):
  assert '<script'not in icon
  members=[]
  for role,label,model,msg,*paths in roles:
   assert paths
   for s in paths:read(D/s)
   members.append([role,label,model,msg,paths])
  teams.append([i,name,members,icon])
 assert sum(len(m)for _,_,m,_ in teams)==23
 return teams
def arming():
 history=lock(D/'analysis/w5final-repeat','summary changes overlap counts frames negative','w5-','adca00695127987c29d5cab4f6e764fa619443f38d0712d7ba53525d1691c754')
 pts=rows(copy(D/'jobs/D1/r5/detail/quad_changes.csv',E/'w5-rays.csv','3438530fdea6f57dceb57dca1ef732562d395304bff94f35da7ce16cec4911b2'))
 labels=rows(copy(D/'jobs/D1/r5/detail/quad_lanes.csv',E/'w5-blocks.csv','bff8068a5458c2b998617fc0b76317c0360e18410f8a883ba66e2feb56ac83c5'))
 return history,pts,labels

def disposition():
 out={}
 for name,dec in [('kept',records.kept),('retired',records.retired),('open',records.opened)]:
  out[name]=[];lst=[]
  for t,v,q,s in dec:
   p=D/s;read(p)
   lst.append(dict(item=t,finding=v,scope_or_reopen=q,path=str(p)))
   out[name].append((t,v,q,p.as_uri()))
  csvout(P/(name+'.csv'),lst)
 return out
def xy(v):return int(v['x']),int(v['y'])
def all_layers(history,pts,labels):
 sets={xy(q):q for q in pts};assert len(sets)==37
 lay={'w':dict(name='反射记录 W′',title='第 5 轮 · 重复 W',note='258 个目标像素中，37 处反射方向改变，8 处主色也变了一级。地形命中编号不变，36 处返回距离改变。29 处方向变化没有伴随主色改变。',hot='wcolor',other='wray',hotLabel='方向和主色同变',otherLabel='仅方向变，主色不变',description='wmsg'),
      'geo':dict(name='三角形分区',title='几何对照 · 258 个像素',note='以原始三角形和屏幕坐标分组。184 处在单个三角形内部，48 处在两三角形共边，另有 2 处共边同时触及外缘，24 处仅触及外缘。共边区域包含重复 W 的全部 8 个主色差点。',hot='diagonal',other='edge',hotLabel='跨内部共边（含外缘）',otherLabel='仅触外缘',description='geo')}
 areas={'diagonal':'内部共边','diagonal_plus_other':'内部共边与外缘','other_edge':'仅外缘','inside':'单三角形内部'}
 mesh={}
 for v in labels:
  if v['target']!='1':continue
  coord=xy(v)
  assert coord not in mesh
  page,first,tag=map(int,v['actual'].split('/'));assert page==7 and tag==32 and first%3==0
  g=v['group'];a=areas[g];trace=coord in sets
  st=sets.get(coord);cl=int(v['color'])
  assert int(v['trace'])==trace and cl==bool(st and int(st['color']))
  message='四次重画的记录没有测到射线或主色变化。'
  if trace:
   delta='/'.join(st['d'+t] for t in 'RGBA')
   message='第 4 次相对第 1 次的地形返回距离变化 %+.6f 米，主色 ΔRGBA 为 %s。'%(float(st['relief_delta_m']),delta)
  mesh[coord]=dict(x=coord[0],y=coord[1],tri=first//3,area=a,diagonal='diagonal'in g,edge=g=='other_edge',wcolor=cl,wray=trace,wmsg=message,geo='首索引 '+str(first)+'。按左上角 ('+v['x0']+'，'+v['y0']+') 对齐，仅按原图坐标归组。')
 assert len(mesh)==258 and sum(r['wcolor']for r in mesh.values())==8 and sum(r['diagonal']for r in mesh.values())==50
 return lay,mesh
def joins(history,labels,pts):
 lay,mesh=all_layers(history,pts,labels)
 fields=[]
 for r in history['summary'][:4]:
  fields.append([5,r['kind'],int(r['main_union']),int(r['post_union']),convert(r['receiver-or-observed_union']),convert(r['coincident_union']),r['main_serials']])
 return lay,mesh,fields
def read_init():
 core=json.loads(read(E/'core.json','add90ea711674e82c6cf7d4933b981522e6a9ef07f350eeb49f44ae7f6313728'))
 core['offline']=json.loads(read(E/'offline.json'))
 motion=[[v['id'],v['source'],int(v['serial']),v['challenge'],int(v['pixels']),int(v['peak']),int(v['repeat_content'])]for v in rows(read(E/'blind.csv')) if int(v['id'])>30]
 assert len(motion)==240 and [q[0]for q in motion if q[4]]==['095','129']
 history,pts,labels=arming()
 layers,mesh,measures=joins(history,labels,pts)
 core['extra']=dict(rounds=records.rounds,teams=get_team(),motion=motion,layers=layers,measures=measures,decisions=disposition())
 return core,mesh

def sources():
 copy(D/'jobs/B1/result/stage_windows.csv',E/'historical-221.csv','7963d2b51b37d7f7b212ea5f44ae922c70ca4e07fbbc1678f84e9c5219a18938')
 sets=[
 ('Build 231',[('改动清单','build-231.csv'),('宿主差异','host-231.diff'),('完整差异','build-231.diff')]),
 ('历史对照',[('221 · A、FS 与 F','historical-221.csv')]),
 ('真机',[('启动与参数','ledger.csv'),('排除记录','excluded.csv'),('热态与首帧','trials.csv'),('7 趟 × 4 窗','cuts.csv'),('逐区数据','windows.csv'),('起步与预滚','early.csv'),('100 ms 分箱','bins.csv'),('诊断条件','compare.csv'),('条件判定','drift.json'),('788 项核对','reconcile.csv')]),
 ('阶段与像素',[('硬件阶段','stages.csv'),('RT 样本','counters.csv'),('整页候选','routing.csv'),('管线对照','constant-controls.csv'),('辅助线程','helper-controls.csv'),('定点及连续帧','blind.csv'),('解码差分','signed.csv'),('原图路径','images.csv')]),
 ('Mac 定位',[('同一 F','fixed-points.csv'),('片上原型','x2-motion.csv'),('第 550 帧','x2-replay.csv'),('反射观察','w5-summary.csv'),('聚焦的 37 点','w5-rays.csv'),('共边分组','w5-blocks.csv'),('法线观察','n6-summary.csv'),('法线分量','n6-events.csv'),('浮点复核','n6-scans.csv'),('两块玻璃','focus-summary.csv'),('逐点原始字','focus-samples.csv')])]
 ans=[]
 for tag,items in sets:
  for _,name in items:read(E/name)
  ans.append((tag,[(i,'evidence/'+f)for i,f in items]))
 more=[
 ('方法',[('批准计划','plan.md'),('实际执行','operations.md'),('首包处置','review/decision.md'),('编译对照勘误','tools/lab5/report.md'),('硬件分窗','tools/trace4/report.md'),('上传与热态','jobs/C2/r3/report.md'),('辅助线程','jobs/A2/reply4/report.md')]),
 ('逐轮记录',[('R1 定位','maclab/round1-close.md'),('R2 锁定','maclab/round2-close.md'),('R3 否决','maclab/round3-close.md'),('R4 重画','maclab/round4-close.md'),('R5 反射','maclab/round5-close.md'),('R6 预登记','maclab/round6-preregister.md')]),
 ('盲审原文',[('G1 轮廓','jobs/G1/report.md'),('G2 反射','jobs/G2/report.md'),('G3 连帧','jobs/G3/report.md'),('G1 逐号','jobs/G1/review.csv'),('G2 逐号','jobs/G2/review.csv'),('G3 逐号','jobs/G3/pairs.csv')])]
 for tag,items in more:
  for _,file in items:read(D/file)
  ans.append((tag,[(i,(D/f).as_uri())for i,f in items]))
 return ans
def last():
 r=lock(D/'analysis/n6final-formal','summary events frames scans negative pairs rgba historical fields','n6-','6cb2e88a66cafc7a7a272cfa2c8ecc1d410cf3dadbf994c1012d419a819f80fe')
 t=lock(D/'analysis/n6final-focus-formal','summary samples frames repetitions','focus-','a216282c135556220e29ce9bf7c6d0cb4e1490a9def0286f05d6d8aa00d174b3')
 assert len(r['pairs'])==912 and len(r['frames'])==304 and len(r['negative'])==91
 assert len(t['samples'])==2064 and len(t['frames'])==8
 for rec in t['frames']:assert rec['total']==rec['stable_key_against_W']==rec['derived']=='258',rec
 assert len(t['repetitions'])==16
 assert 'normal_delta_above_1e_minus_5' in r['scans'][0]
 return r,t
def surface(ext,mesh,res,foc):
 order=['n61-F','n62-N','n63-C','n64-N']
 for row in res['summary']:
  for k in ('input_mismatch','planar_union','mainZ_union','planarZ_union'):assert row[k]=='0',(row,k)
  if row['group']not in order:continue
  ext['measures'].append([6,row['group'],int(row['main_union']),int(row['post_union']),convert(row['difference_union']),convert(row['coincident_union']),row['main_frames']])
 regions=dict(diagonal='内部共边',diagonal_plus_other='内部共边与外缘',other_edge='仅外缘',inside='单三角形内部')
 for k,run in enumerate(('n62-N','n64-N'),1):
  layer='n'+str(k)
  lists={}
  for r in foc['samples']:
   if r['run']!=run:continue
   point=xy(r);n=int(r['rep'])
   assert mesh[point]['tri']==int(r['tri']) and regions[r['group']]==mesh[point]['area'] and r['W_ref_same_key']=='1'and r['derived']=='1'
   assert n not in lists.setdefault(point,{})
   lists[point][n]=([int(kk,16)for kk in r['words'].split()],r['main'])
  assert lists.keys()==mesh.keys()
  sums=collections.Counter()
  for point,reps in lists.items():
   assert set(reps)==set(range(4))
   raw,color=zip(*[reps[i]for i in range(4)])
   labels=('接收键','局部坐标','横向导数','纵向导数','法线','足迹','原始材质')
   fields=[lbl for lbl,(a,b)in zip(labels,((0,1),(1,4),(4,7),(7,10),(10,13),(13,14),(14,15)))if len(set(tuple(v[a:b])for v in raw))>1]
   same=len(set(color))==1
   ms='未测到所列字段变化' if not fields else '、'.join(fields)+'有变化'
   ms+='，主色'+('相同。'if same else '也有变化。'if fields else '有变化。')
   mesh[point][layer+'Msg']=ms
   mesh[point][layer+'C']=int(not same);mesh[point][layer+'R']=int(bool(fields))
   sums.update(color=int(not same),aux=int(bool(fields)))
  check={v['metric']:int(v['n'])for v in foc['summary'] if v['group']==run}
  assert check['main']==sums['color']and check['fields']==sums['aux']
  ext['layers'][layer]=dict(name='法线 N'+str(k),hotLabel='主色变化（含共变）',otherLabel='仅记录变化',hot=layer+'C',other=layer+'R',description=layer+'Msg',title='第 6 轮 · 第 '+str(k)+' 批法线记录',note='同一进程内四次重画，只统计这 258 处。记录有变化 '+str(sums['aux'])+' 处，主色有变化 '+str(sums['color'])+' 处，其中同一对重画里同时变化 '+str(check['coincident'])+' 处。两批法线记录与反射实验是不同进程。')
 assert len(ext['measures'])==8
 ext['surface']=[mesh[p]for p in sorted(mesh,key=lambda t:(t[1],t[0]))]

