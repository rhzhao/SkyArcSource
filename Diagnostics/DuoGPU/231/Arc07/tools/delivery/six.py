"""Tie the original screen-space geometry to the corrected reader. No new GPU work."""
from gather import *
def pin(prefix,name,root,sha):
 m=read(root/'handoff.sha256',sha).decode().splitlines()
 z={p:hh for hh,p in [s.split('  ',1)for s in m]}
 assert len(z)==len(m)
 for p,v in z.items(): read(root/p,v)
 ans={}
 for t in name.split():
  path=t+'.csv';ans[t]=rows(copy(root/path,E/(prefix+path.split('/')[-1]),z[path]))
 return ans
def attach(e,mesh,results):
 q=D/'analysis/loc6v2'
 z={p:hh for hh,p in [s.split('  ',1)for s in read(q/'results.sha256','341775492118269bc26c551204ab6ebca3451cfc7c7b6550feaf08acae5bcd58').decode().splitlines()]}
 v={path:copy(q/path,E/('f-'+path),sha) for path,sha in z.items()}
 fr=rows(v['frames.csv'])
 assert len(fr)==20 and all(t['ref_run']=='n61-F' and t['ref_rep']=={'322':'0','575':'1'}[t['serial']]for t in fr)
 e['reps']=short(fr,'serial run rep ref_rep main main_peak post post_peak uploads charged leaf')
 a=json.loads(v['summary.json'])
 allpts=rows(v['points.csv'])
 e['dist']={}
 for y in a:
  pts=[r for r in allpts if int(r['serial'])==y['serial']and r['layer']==y['layer']]
  assert len(pts)==y['points']
  code=str(y['serial'])+y['layer']
  data=[]
  for r in sorted(pts,key=lambda v:(-int(v['peak']),int(v['y']),int(v['x']))):
   delta=[int(r['d'+t])for t in 'RGBA']
   c,p=([int(t)for t in r[j].split()]for j in ('odd','ref'))
   assert delta==[a-b for a,b in zip(c,p)] and max(map(abs,delta))==int(r['peak'])
   data.append([int(r[i])for i in ('x','y','peak','size')]+[c[:3],p[:3]])
  e['dist'][code]=dict(meta=y,pts=data)
 endpoint=pin('d6-','stage/endpoints stage/endpoint_totals',D/'jobs/D1/r6','d3cf8d81b62dbee46a9f26bfdd073ad6724c0a44898eee94d965e06aedd7aaf4')
 tt=endpoint['stage/endpoint_totals']
 kk=collections.defaultdict(dict)
 for row in tt:
  if row['axis']!='both' or row['first_a']=='both':continue
  kk[row['run'],row['rep']][row['first_a'],row['relation']]=tuple(int(row[k])for k in ('pairs','match2','match1','match0','bad_endpoints'))
 assert len(kk)==8 and all(g=={('238392','cross'):(15,15,0,0,0),('238392','same'):(107,107,0,0,0),('238440','cross'):(10,0,2,8,18),('238440','same'):(113,113,0,0,0)}for g in kk.values())
 mm=collections.defaultdict(lambda:collections.defaultdict(list))
 for z in endpoint['stage/endpoints']:
  for i in ('1','2'):
   p=(int(z['x'+i]),int(z['y'+i]))
   assert p in mesh and mesh[p]['tri']*3==int(z['first'+i])
   mm[z['run'],z['rep']][p].append((z['axis'],bool(int(z['visible_mismatch'+i+'_mask'])),z['relation']))
 checks=[{k:sorted(v)for k,v in t.items()}for t in mm.values()]
 assert all(t==checks[0] for t in checks)
 cnt=collections.Counter()
 for p,u in mesh.items():
  rows0=checks[0].get(p,[])
  mis=[q[0]for q in rows0 if q[1]]
  u['miss']=int(len(mis)>0);u['counterpart']=int(any(q[2]=='cross'for q in rows0))
  u['test']='／'.join(('横'if axis=='x'else'纵')+'向'+('跨三角'if rel=='cross'else'同三角')+'，'+('不匹配'if fail else'匹配')for axis,fail,rel in rows0)or'该点没有区域内的对应邻点。'
  cnt.update(loc=u['miss'],axes=len(mis),pairs=len(rows0))
 assert cnt=={'loc':16,'axes':18,'pairs':490}
 e['layers']['space']=dict(name='邻点作差',hotLabel='至少一轴不符',otherLabel='跨边且已比的方向相符',hot='miss',other='counterpart',description='test',title='同一幅内 · 用邻点相减能恢复导数吗？',note='看两端都在框内的 245 对邻点。220 对同三角全部符合。跨边的 25 对中有 10 对无法同时复现两端的导数。共 16 个位置至少一轴不符，8 幅观察都一样。这里只比较空间关系。')
 x=pin('x6-','changed_axes',D/'jobs/X1/r6','405f39e6c5368dedd770ce6f6d189afee59eee2793c96d82a704cd6b4603ccb7')
 v=x['changed_axes']
 assert len(v)==304
 tab=collections.Counter((t['relation'],t['visible_matches'])for t in v)
 assert tab=={('same_face','exception'):132,('same_face','usual'):130,('distinct_faces','neither'):42}
 words=collections.defaultdict(list)
 for row in results['events']:
  if row['relation']=='NN'and '__'not in row['group']and row['aux']=='1':
   words[row['group'],row['serial'],row['x'],row['y']].append(row)
 def pk(z):return tuple(z[t] for t in ('group','serial','x','y'))
 checked=set()
 for r in v:
  p=pk(r);axis=r['axis'];assert (p,axis)not in checked;checked.add((p,axis))
  assert len(words[p])==3
  off=4 if axis=='x'else 7
  for q in words[p]:
   assert q['main']==r['main'] and ('d'+axis)in q['mask'].split('+')
   for side,tag in [('left','before'),('right','after')]:
    k=q[tag].split()
    assert k[0]==r['key']and ' '.join(k[off:off+3])==r['exception'if q[side][-1]==r['odd']else'usual']
 assert set(words)=={p for p,a in checked}and len(words)==237
 rgba=collections.defaultdict(list)
 for r in results['rgba']:
  if r['channel']=='main'and r['group']in ('n62-N','n64-N'): rgba[pk(r)].append(r)
 detail=[]
 for p,arr in rgba.items():
  assert len(arr)==3
  odd=set.intersection(*[{a['left'][-1],a['right'][-1]}for a in arr])
  assert len(odd)==1
  odd=odd.pop()
  delta={tuple((1 if a['right'][-1]==odd else -1)*int(a['d'+z])for z in 'RGBA') for a in arr}
  assert len(delta)==1
  aux=[r for r in v if pk(r)==p]
  assert len(aux)<=1
  if aux:assert aux[0]['odd']==odd and aux[0]['main']=='1'and aux[0]['relation']=='same_face'
  else:
   assert p[1]=='524'
   assert sum(1 for row in results['events']if pk(row)==p and row['mask']=='no-stamp-both')==3
  detail.append([*p,int(odd)+1,aux[0]['tag']if aux else None,aux[0]['axis']if aux else None,list(delta.pop())])
 assert len(detail)==9 and len([q for q in detail if q[5]is not None])==6
 e['detail']=sorted(detail,key=lambda a:tuple(map(int,a[1:4])))
 e['links'].append(('第六轮',[('旧 F 逐点','evidence/f-points.csv'),('连通区域','evidence/f-components.csv'),('历次旧 F','evidence/f-frames.csv'),('玻璃的 16 对','evidence/focus-repetitions.csv'),('空间对照','evidence/d6-endpoints.csv'),('方向与原始面','evidence/x6-changed_axes.csv'),('统计修复','file://'+str(D/'tools/n6final/report.md')),('独立复算','file://'+str(D/'jobs/E2/r6/report.md')),('三方对照','file://'+str(D/'logs/n6final-cross.json'))]))
 return e
