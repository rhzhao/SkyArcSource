"""O3 第五步：把建议的画质门槛写成代码，套到 403 组图的重算统计 images.csv 上。
静帧限值（一项超出即不过）：
 L1 >=4 级的点占比 <= 0.02%（1–3 级的末位差不限个数，由 L6 管整体偏移） L2 >=32 级的点 <= 4 个     L3 >=8 级差点最大八邻域连通块 <= 16 点
 L4 人眼模糊后 dE>2.3 的面积 <= 32 点   L5 模糊后 dE 峰值 <= 5   L6 平均带符号差 |mean| <= 0.05 级
限值是预登记的绝对上限；参照自测如果自身超限，该机位换参照或弃用，不拿来判候选。"""
import csv, collections
P='/Volumes/SkyArcStorage/Temp/Review1221/O3/'
r=list(csv.DictReader(open(P+'images.csv')))
g=lambda x,k: float(x[k]) if x.get(k) not in (None,'') else 0.0
LIM=[('ge4占比%',lambda x:100*g(x,'ge4')/g(x,'px'),.02),('ge32',lambda x:g(x,'ge32'),4),('连通块',lambda x:g(x,'comp8'),16),('dE>2.3',lambda x:g(x,'dE_gt23'),32),('dE峰',lambda x:g(x,'dE_max'),5),('均值',lambda x:abs(g(x,'mean_signed')),.05)]
G=collections.defaultdict(list)
for x in r: G[(x['source'],x['platform'],x['L'],x['R'])].append(x)
out=[]
for k,v in sorted(G.items()):
    d=[x for x in v if g(x,'changed')>0]
    m=[max(f(x) for x in v) for _,f,_ in LIM]
    bad=[x for x in v if any(f(x)>l for _,f,l in LIM)]
    why=[n for (n,f,l),mm in zip(LIM,m) if mm>l]
    out.append(dict(source=k[0],platform=k[1],L=k[2],R=k[3],pairs=len(v),differ=len(d),old_gate='过' if not d else '不过',new_fail=len(bad),new_gate='静帧过' if not bad else '不过',why='/'.join(why),**{n:round(a,4) for (n,_,_),a in zip(LIM,m)},peak=max(int(g(x,'peak')) for x in v)))
with open(P+'gate.csv','w',newline='') as f:
    w=csv.DictWriter(f,out[0].keys()); w.writeheader(); w.writerows(out)
for o in out: print(*o.values(),sep=' | ')
print('组合',len(out),'旧门槛不过',sum(o['old_gate']=='不过' for o in out),'其中新门槛静帧过',sum(o['old_gate']=='不过' and o['new_gate']=='静帧过' for o in out))
print('图对 403：旧不过',sum(g(x,'changed')>0 for x in r),'新不过',sum(any(f(x)>l for _,f,l in LIM) for x in r))

# 限值敏感性：全部限值乘 0.5 / 1 / 2，看哪些结论会变
print('\n敏感性（限值倍数 -> 不过的来源）')
base=None
for m in (.5,1,2):
    bad=collections.Counter(x['source'] for x in r if any(f(x)>l*m for _,f,l in LIM)); tot=collections.Counter(x['source'] for x in r)
    print(m,{k:f'{v}/{tot[k]}' for k,v in bad.items()})
