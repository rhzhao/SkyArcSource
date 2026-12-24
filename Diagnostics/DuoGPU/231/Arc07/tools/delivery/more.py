from prepare import *
def extra(a):
 e=a['extra']
 links=e['links']
 q=json.loads(read(E/'display.json','772d8e0e885ef4b2ea3e7eaf4895d2ea4c483423288cd2eb248657908bbdd3f6'))
 imgs=rows(read(E/'display-files.csv','bb189d59b8e886c45f85ea0404403202b12ee33f42424fb5469535fe3971b406'))
 assert len(q)==245 and len(imgs)==550
 a['gallery'].extend(q)
 for idx,item in enumerate(a['gallery']):
  i=idx+1;num=f'{i:03d}'
  assert item['id']==num
  for m,side in enumerate('LR'):
   r=imgs[2*idx+m]
   assert r['id']==num and r['side']==side and r['png']=='originals/'+num+'-'+side+'.png'
   assert r['png_sha256']==item['sha'+side]and int(r['serial'])==item['serial']
   assert (P/r['png']).is_file()
  if i<=270:continue
  if i<=274:
   code=str(item['serial'])+item['layer']
   x=e['dist'][code]
   assert item['reps']==[str(x['meta'][k])for k in ('rep','reference')]
   assert {tuple(t[:2])for t in item['points']}=={tuple(t[:2])for t in x['pts']}
  else:assert i==275 and item['reps']==['3','0']and item['count']==8
 reg=rows(read(D/'jobs/A1/registry.csv','7ae910140babee585a220ed63e8d96c61b1f69dd444bb47cce2e5d97c3b7b8cd'))
 mats=rows(copy(D/'jobs/A1/object_materials.csv',E/'object-materials.csv','a6709ce9881546585421158ad69790a7482116fbb87d340c4117523d7f2639c9'))
 pp=rows(copy(D/'jobs/A1/pages.csv',E/'facades.csv','92aa4e8fdb3871100f5d99f61aa2fbf92f366a7b99f8e60bf9bab5ad9a169e3b'))
 assert len(reg)==1566 and len(mats)==1567 and len(pp)==22
 assert {v['id']:v['style'] for v in reg}=={v['id']:v['style']for v in mats if v['style']!='U'}
 mat=[];pm=short(pp,'page tiles triangles n31 O M S F U hint')
 for key,title in zip('OMSFU',['普通建筑','现代建筑','特殊建筑','通用 F','未归属面']):
  g=filt(mats,style=key)
  tri=sum(int(r['triangles'])for r in g)
  assert sum(r[key] for r in pm)==tri
  mat.append(dict(key=key,title=title,n=len(g)if key!='U'else None,glass=sum(int(r['glass_direct'])>0 for r in g)if key!='U'else None,tri=tri,gtri=sum(int(r['glass_direct'])for r in g),mat31=sum(int(r['water31'])for r in g)))
 assert [v['n']for v in mat]==[1410,63,39,54,None] and mat[0]['glass']==1410
 assert [r['page']for r in pm if r['O']==r['triangles']]==[5,13,14,15,16,17]
 assert [r['page']for r in pm if r['n31']]==[19]
 assert sum(r['triangles']for r in pm)==8366240
 for r in pm: assert sum(r[k]for k in 'OMSFU')==r['triangles']
 e['materials']=mat;e['pages']=pm
 g=rows(read(E/'routing.csv','6d25d93bf3f0abaa4ac8e8ad00d0e52c50d5b3b956f86b39e12278215c4d2bc4'))
 assert len(g)==36 and all(t['run']=='02-f'and not int(t['proved_draws'])for t in g)
 e['hints']=short(g,'arm level window frames triangles parents planned_draws extra_draws hint_draws hint_triangles hint_pct hint_changes hint_changes_max proved_draws')
 assert len({(r['arm'],r['level'],r['window'])for r in e['hints']})==36
 for r in e['hints']:
  assert r['extra_draws']==r['planned_draws']-r['parents']and r['hint_changes_max']<=2
  assert abs(r['hint_triangles']/r['triangles']*100-r['hint_pct'])<.000006
 bu=rows(copy(D/'jobs/E2/r3/gpu.csv',E/'busy.csv','2eb6a6bccd195889b6a6517873835d84e75901fb70125a455e52266f47928c8e'))
 e['busy']=short([r for r in bu if r['run'] in ('02-f','09-f') and r['window']=='town'],'run n median busy busy_total_ms entry_overlap_ms overlap')
 assert len(e['busy'])==2
 for z in e['busy']:
  w,=filt(a['windows'],name=z['run'],window='town')
  assert z['n']==w['frames']and z['median']==w['med_gpu']and abs(z['n']*z['busy']-z['busy_total_ms'])<1e-6
 links.append(('附表',[('原图与导出一一对应','evidence/display-files.csv'),('BGRA 原始路径','evidence/display-map.csv'),('分窗交叠修订','evidence/busy.csv'),('22 个绘制页','evidence/facades.csv'),('逐对象材质','evidence/object-materials.csv'),('逐次参照','evidence/f-frames.csv')]))
