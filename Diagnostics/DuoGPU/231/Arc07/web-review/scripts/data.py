from pathlib import Path
import csv, json, collections, sys, os
Q=Path(__file__).resolve().parents[1]; D=Q.parent; T=Q/"stage"; E=T/"evidence"; A=Q/"qa"
def rows(path):
 with path.open(encoding="utf-8-sig",newline="")as f:return list(csv.DictReader(f))
def load(name):return json.loads((A/(name+".json")).read_text())
def save(path,ls):
 with path.open('w',encoding='utf-8-sig',newline="")as f:
  w=csv.DictWriter(f,fieldnames=list(ls[0]));w.writeheader();w.writerows(ls)
def index(p,k="id"):return {int(r[k]):r for r in rows(p)}
g=load('gallery'); old=D/'jobs';new=Q/'review'
p,q,r,v=[index(old/p)for p in ('G1/review.csv','G2/review.csv','G3/pairs.csv','G3/spots.csv')]
u=index(new/'G1/findings.csv');w=index(new/'G2/review.csv');y=index(new/'G3/review.csv','编号')
raw={(int(o["id"]),o["side"]):o["original"]for o in rows(E/"all-photos.csv")}
assert len(raw)==806 and len(g)==403
notes={
'P1A':('P1A 窄路由','同图对照','对第 13–17 页采用保留完整逻辑的函数常量管线，五处定点与 F 一致。扩大到 P1B 页集时出现变化。这里没有删材质分支。'),
'P1B':('函数常量 true','路线','P1B 在 21 页上使用函数常量保留完整逻辑。五处定点中三处变图，合计 8 点，最大差 2 级。四次独立复查落点相同，字面 true 和复制入口没出现这些变化。'),
'TILE':('地块切段','路线','保留三角形顺序，按地块拆开绘制。五处定点有四处变化，合计 2,112 点。只增加一个断点也复现了其中一部分，尚不能定位到具体硬件步骤。'),
'F-repeat':('F 复画','自身波动','候选没有参与。相同 F 的重复输出在五组中有四组不同，合计 14 点。需把参照本身的波动独立记录。'),
'229-FT':('229 FT','路线','229 FT 固定 part，删去原先认为走不到的分支。五处定点有四处不同，合计 2,067 点。与 221 GS 超出五次 A 波动范围的差分逐点相同。图样一样，成因仍需分别验证。'),
'HLP5':('HLP 跳查','基线检查','跳过辅助线程的查询。五组定点与所选参照相同，但只复制入口的对照曾出现一个蓝通道差 1 的点。暂缓依据是对照不稳。'),
'HLP-motion':('HLP 跳查','基线检查','两个片段共 120 对 HLP 与对应 F 都相同。相同航线的 F 复画在 095、129 两对不同。没有显示时间与逐面运动配准，不能据此认定有无闪烁。'),
'F-motion':('F 复画','自身波动','同一航线的两趟 F，120 对中仅 095 和 129 不同，共 11 点。这里是同机位重复，没有切换着色方案。')}
related={1:[9,324],2:[3,17,19,26],3:[17,19,26,318,322],5:[6,20,28,30],6:[1,9],10:[328,329],11:[323,326,327],17:[3,26],20:[129,275,359],22:[325,328],26:[3,318],95:[129,388],129:[20,275,359],271:[272,363,364,398],272:[271,364],273:[274,357],274:[273],275:[129,359,365,390],318:[3,319,320,321,322],328:[10,329],329:[10,328],333:[334,335,337,339,343],334:[333,336,338,340,344],343:[344,368,369,370,371,372,373],388:[95,389]}
for l in [[23,276,281,298],[13,277,282,299],[8,278,283,300],[27,279,284,301],[12,280,285,302,308,310],[293,296],[307,309],[310,311],[312,313,314,315],[316,317]]:
 for j in l:related[j]=sorted(set(related.get(j,[])+l))
walk=[];pts=[];catalog=[]
def join(*pieces):return ' · '.join(x.strip()for x in pieces if x and x not in ('—','无','-'))
def old_name(f):
 stem=Path(f).parent.name
 return {'r2c-f':'F 首趟','r2c-f2':'F 复画','ff123-b':'F 连续回放','ff8-a':'F 第 '+str(int(Path(f).stem.split('-')[-1])+1)+' 遍' if stem=='ff8-a'else ''}.get(stem,'旧 F')
for j,a in enumerate(g,1):
 s=a['source']; aid=a['id'];assert aid==f"{j:03d}"
 a['platform']='iPhone'if (s=='229-FT' or a['layer']=='手机截图')else('小样'if a['width']==128 else 'Mac')
 if j<=270:
  title,a['kind'],a['note']=notes[s]
  a['family']={'P1B':'管线专用化','P1A':'管线专用化','TILE':'几何切段','229-FT':'手机材质','F-motion':'旧 F 复画','F-repeat':'旧 F 复画'}.get(s,'辅助线程')
  for side,name in [('L','left'),('R','right')]:
   a[name]=old_name(raw[j,side]) if s.startswith('F-') else title if a['test']==side else '旧 F'
  if s in ('HLP-motion','F-motion'):a['related']=[j+120 if j<151 else j-120,95,129,328,329]
  if j==3:a['note']+=' 这里有 831 点只差 1 级，35 点达到 8 级，1 点达到 64 级。'
  if j==27:a['note']+=' 这里没有通道差达到 32 级的像素。'
  assert all((int(rec[j][field]),int(rec[j]['max_abs']))==(a['count'],a['peak'])for rec,field in [(p,'diff_pixels'),(q,'diff_pixels'),(r,'diff_px')]),aid
  a['reviews']=[join(p[j]['area'],p[j]['observed'],p[j]['limits']),join(q[j]['visual_context'],q[j]['screen_observation']),join(v[j]['where'],v[j]['look']) if j in v else '两侧解码像素相同。未核验呈现时序与界面。']
 else:
  if j<=275:
   a['kind']='自身波动';a['family']='旧 F 复画'if j<=274 else '玻璃观测'
   a['left'],a['right']=[('旧 F'if j<=274 else 'W′')+' 第 '+str(int(k)+1)+' 遍'for k in a['reps']]
   a['note']={271:'同一旧 F、同一机位。两次主色有 333 点不同，其中 41 点至少一个通道相差 64 级。左翼下的屋檐亮点变暗，无法把它归给新方案。',272:'与 271 同一对重复，经过后处理有 1,216 点不同。主色阶段已经有差异，后处理扩大了受影响的像素范围。',273:'同一 F 复画。主色只有一个差点，在画面右缘，峰值 54 级。注意本对的左右遍次与 271 相反。',274:'对应 273。经过后处理后，有 9 点变化，最大通道差降到 20 级。点多不一定意味着看起来更明显。',275:'两次玻璃方向记录有 37 处方向改变，其中 8 处与主色变化同址，另 29 处主色相同。这里对比主色，365 对比后处理。'}[j]
  if 281<=j<=285:a['note']='FH 在 FT 基础上再将 0、40、46、48 四个编号分别处理。'+a['note']
  if j==316:a['note']='写入诊断数据的 P 版与 A 不同。317 在相同机位禁写计数，仍得到与这里相同的右图。'
  if j==317:a.update(right='I 禁写计数',note='保留诊断库和查表，禁止写计数。启动记录为 flags=1、control=2。右图与 316 的 P 图相同，无法将这些变化指认为正式查表误差。')
  if j==343:a['note']+=' 与 344 的峰值同在 (1098, 406)。其他批次旧 F 在这帧的差点没有落在相同位置。'
  assert all((int(rec[j][field]),int(rec[j][pe]))==(a['count'],a['peak'])for rec,field,pe in [(u,'changed','peak'),(w,'rgb_px','peak'),(y,'差点','峰值')]),aid
  a['reviews']=[join(u[j]['area'],u[j]['object'],u[j]['impact'],u[j]['open_issue']),join(w[j]['region'],w[j]['object'],w[j]['impact']),join(y[j]['区域对象'],y[j]['影响及疑点'])]
 a['related']=sorted(set(a.get('related',[])+related.get(j,[])+[int(a['first'])])-{j})
 assert all(type(val)==int and 1<=val<=403 for val in a['related']),a['related']
 a['rawL']=raw[j,"L"];a['rawR']=raw[j,"R"]
 a['caption']=('主色' if a['layer']=='main'else '后处理' if a['layer']=='post' else '截图'if a['platform']=='iPhone'else '128 × 96 代理'if a['platform']=='小样' else '连续帧' if 31<=j<=270 else '定点读回')
 if j in (314,315,316,317,312,313):a['caption']='固定截图 '+Path(raw[j,"L"]).stem
 info=dict(id=aid,source=s,kind=a['kind'],platform=a['platform'],shot=a['serial'],pose_seconds=a['time'],period=a['period'],layer=a['caption'],L=a['left'],R=a['right'],changed=a['count'],max_delta=a['peak'])
 walk.append(dict(**info,delta=a['test']+'-'+('R' if a['test']=='L' else 'L'),reading='原盲审。未明确标明方向时按从左到右读。' if j<=270 else '已知版本观察。按侧别读。',G1=a['reviews'][0],G2=a['reviews'][1],G3=a['reviews'][2],ref=aid+'-L.png / '+aid+'-R.png'))
 catalog.append(dict(**info,first=a['first'],reversed=int(a['uidL']!=g[int(a['first'])-1]['uidL']),note=a['note'],related=' '.join('%03d'%n for n in a['related']),L_png='originals/'+aid+'-L.png',R_png='originals/'+aid+'-R.png'))
 for i,(pt,col)in enumerate(zip(a['points'],a['rgb'])):
  x1,y1,*d=pt;assert all((col[n]-col[n+3])*(1 if a['test']=='L' else -1)==d[n]for n in range(3)) and d[3]==0
  pts.append(dict(id=aid,x=x1,y=y1,L_rgb=' '.join(map(str,col[:3])),R_rgb=' '.join(map(str,col[3:])),signed=a['test']+'-'+('R'if a['test']=='L'else'L'),dr=d[0],dg=d[1],db=d[2],da=d[3],full_image_or_sample='sample'if a['dense']else 'all',first_peak=int(i==a['peakIndex']),dense_anchor=int(i==a['denseIndex'])))
 assert not a['count'] or max(map(abs,a['points'][a['peakIndex']][2:]))==a['peak']
assert g[2]['single']==831 and g[2]['at8']==35 and g[2]['at64']==1
save(E/"review-403.csv",walk);save(E/"photo-index.csv",catalog);save(E/"photo-points.csv",pts)
(A/'enriched.json').write_text(json.dumps(g,ensure_ascii=False,separators=(',',':')))
print(len(g),len(pts),collections.Counter(a['platform'] for a in g))
print(collections.Counter((a["kind"],bool(a["count"]))for a in g))
print('metrics',[(i,g[i-1]['denseCount'],g[i-1]['place'],g[i-1]['caption'])for i in(3,27,271,293,312,313,314,317)])

