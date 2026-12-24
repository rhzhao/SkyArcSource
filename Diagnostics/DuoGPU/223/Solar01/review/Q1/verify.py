from audit import *
import re
p=list(csv.DictReader(open('pairs.csv')))
rp=list(csv.DictReader(open('repeats.csv')))
e=list(csv.DictReader(open('edges.csv')))
assert len(p)==278 and len(rp)==108 and len(e)==29
assert [x['number'] for x in p]==[x['number'] for x in rows]
assert all(x[c+'_sha256']==manifest[x[c+'_file']] for x in p for c in 'ab')
assert all(int(x['changed'])==sum(int(x[k]) for k in ['top','middle','bottom']) for x in p)
assert sorted(int(s) for x in e for s in x['same_pair_numbers'].split())==[int(x['number']) for x in p if int(x['changed'])]
assert sorted(s for x in rp for k in ['members1','members2'] for s in x[k].split())==sorted(x['number']+c for x in p for c in 'ab')
assert all(p[i-1]['a_sha256']==p[i+55]['b_sha256'] and p[i-1]['b_sha256']==p[i+55]['a_sha256'] for i in range(139,167))
assert all(int(x['alpha_diff'])==0 for x in p)
vis=defaultdict(list)
for f in sorted(q.glob('*.png')):
 m=re.fullmatch(r'(\d+)([ab])_(.+)',f.stem)
 if not m:continue
 n,c,t=m.groups()
 vis[n].append(c+('全景' if t=='overview' else '局部'))
 with Image.open(f) as im:
  orig=Image.open(b/c/(n+'.png'))
  if t=='overview':v=orig.resize((951,669),Image.Resampling.BOX)
  else:
   x,y,x1,y1,z=map(int,t.split('_'))
   v=orig.crop((x,y,x1,y1))
   if z>1:v=v.resize(((x1-x)*z,(y1-y)*z),Image.Resampling.NEAREST)
  assert np.array_equal(np.asarray(im),np.asarray(v))
print(sorted(vis,key=int))
out=['# Q1 逐号记录','', '按 cases.csv 原序。列名仅为盲列。每行 SHA 核对为两张文件各自与清单的比对。Δ 为单位置最大通道绝对差。条件首号用于查 repeats.csv，目视项只标实际打开的列与范围。其余仅作全像素量化。','', '|编号|序列|场景|时段/档位|t|条件首号|SHA a/b|像素结论|差异数|差异 %|峰值|Δ>16|目视|','|---|---|---|---|---|---|---|---|---:|---:|---:|---:|---|']
idx={s[:-1]:x['first'] for x in rp for k in ['members1','members2'] for s in x[k].split()}
for x in p:
 n=x['number']
 out.append('|'+ '|'.join([n,x['sequence'],x['scene'],x['period']+'/'+x['quality'],x['t'],idx[n],'符/符',x['结论'],x['changed'],format(float(x['pct']),'.6f'),x['peak'],x['gt16'],'、'.join(sorted(set(vis[n]))) or '仅量化'])+'|')
Path('逐号.md').write_text('\n'.join(out)+'\n')
print(len(out),len(list(q.glob('*.png'))))
