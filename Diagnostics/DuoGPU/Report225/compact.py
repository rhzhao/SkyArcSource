import os, csv, hashlib, json, base64, subprocess, io
from pathlib import Path
from PIL import Image
import numpy as np
R,H,L,T,W,B=[Path(os.environ[k]) for k in ['R','H','L','T','W','B']]
def rows(path):return list(csv.DictReader(path.open()))
V={int(r['number']):r for r in rows(L/'visual.csv')}
fixed=rows(R/'quality/still_comparisons.csv')
dyn=rows(R/'quality/222/pixels.csv')
photos=[];pairs=[]
def add(i,path,cap,sha='',large=False):
 assert len(photos)+1==i
 f=f'{i:02d}.jpg'
 orig=Path(path)
 h=hashlib.sha256(orig.read_bytes()).hexdigest()
 if sha:assert h==sha,(path,sha,h)
 if not (W/"small"/f).exists():
  subprocess.run(['sips','-Z',str(1700 if large else 960),'-s','format','jpeg','-s','formatOptions','84' if large else '72',str(path),'--out',str(W/"small"/f)],check=True,stdout=subprocess.DEVNULL)
 photos.append(dict(id=i,file=f,cap=cap,path=str(path),sha=h))
def loc(n,idx,large=False):
 r=V[idx];add(n,H/r['left_file'],'225 · '+['白天','黄昏'][int(r['period'])]+' · '+r['scene']+' · A',r['left_sha'],large)
loc(1,26,True)
for i in range(2,7):loc(i,i+27)
def record(i,tag,name,x,y,title,txt,kind,expected=None):
 a,b=[np.asarray(Image.open(p['path']).convert('RGB')) for p in photos[i-1:i+1]]
 assert a.shape==b.shape
 diff=np.max(np.abs(a.astype(np.int16)-b),axis=2)
 delta=int((diff>0).sum());peak=int(diff.max())
 if expected is not None:assert delta==int(expected),(i,delta,expected)
 if x is None:y,x=map(int,np.unravel_index(diff.argmax(),diff.shape)) if peak else (930,1426)
 x0=max(0,min(x-60,a.shape[1]-120));y0=max(0,min(y-40,a.shape[0]-80))
 region=[base64.b64encode(src[y0:y0+80,x0:x0+120].tobytes()).decode() for src in [a,b]]
 print(i,title,delta,peak,x,y)
 pairs.append(dict(i=i,tag=tag,name=name,x=x,y=y,x0=x0,y0=y0,w=a.shape[1],h=a.shape[0],peak=peak,delta=delta,region=region,title=title,txt=txt,kind=kind))
def still(i,build,t,arm,file,period,tag,title,txt):
 r=next(r for r in fixed if r['build']==str(build) and r['table']==t and r['image']==file+'.png' and r['arm']==arm and int(r['period'])==period)
 a=next(a for a in fixed if a['run']==r['reference'] and a['sha256']==r['base_sha'] and a['image']==r['image'])
 k=str(build)+' · '+['白天','黄昏'][period]+' · '+file
 add(i,a['path'],k+' · A',r['base_sha']);add(i+1,r['path'],k+' · '+arm,r['sha256'])
 record(i,tag,arm,None,None,title,txt,'控制' if r['changed']=='0' else '异常',r['changed'])
still(7,219,'wall219','F','Nora-01',0,'老城初稿','手写照明在进港时已经变图','219 初稿手写照明并重复材质分支。仅这一站就有 140 个像素超出五次 A 的范围。整套写法撤回，保留原来的光照表达式。')
still(9,221,'facade','F','Nora-02',0,'老城修订','绿穹顶同图，速度另看实飞','221 常规 F 只拆函数、提前分类。这里 A 与 F 同文件。五段连续画面共 300 对也同文件，其中 4 对黄昏入场帧仍缺相同上传记录。')
still(11,221,'splitF','FS','Nora-04',0,'只拆函数','东岸对照只改变函数组织','FS 保持材质判断和原顺序。这一帧没有新增差点，不能据此认定它在整条航线上比 F 更快。')
still(13,221,'fixedFive','VS','21',1,'全画','分段后仍画全部建筑','修订版 VS 在 28 个固定机位上都没有超出 A。它把提交方式的改变和真正裁掉建筑的改变分开。')
still(15,221,'fixedFive','V','21',1,'建筑裁剪','裁掉画外区间后，局部像素改变','同为黄昏第 21 站，V 出现 356 个超界点，最大色差 74。整组 7 / 28 张超界。即便漏掉的点很少，也不能以旁路模拟通过替代最终画面。')
still(17,221,'splitG','GS','Nora-04',0,'玻璃','连只拆分的对照也改变了窗面','GS 不应改变求交结果。东岸这一帧有 1,488 个超界点，峰差 19。先排除编译路径和输入差异之前，无法区分这是着色变化还是命中错误。')
def solar(i,idx,tag,title,txt,kind):
 r=V[idx]
 for j,s in enumerate(('left','right')):add(i+j,H/r[s+'_file'],r['build']+' · 原号 '+r['number']+' · '+r['scene']+' · '+r[s+'_mode'],r[s+'_sha'])
 record(i,tag,r['right_mode'],None,None,title,txt,kind,r['pixels'])
solar(19,101,'旧冲突','坡林上的 32 点仍没有定论','223 版 Nora 第五站，18.300 秒。A 上传两项且队列为空，S 尚有排队。差异集中在 x 449–456、y 64–73。重拍恢复同图，流送顺序是可能解释，未证实。','异常')
solar(21,107,'正常流送','复拍同一站，普通画面一致','225 正常流送的原号 107、等待流送的 33 和 223 重拍的 102 都一致。没有删除上一个异常样本。','控制')
solar(23,20,'黄昏查表','原版对普通查表','黄昏低密度住宅。普通 S 使用查表，无法确定的光线走原硬件查询。这个结果不包含调试计数器。','控制')
solar(25,144,'诊断干扰','探针本身也改变画面','这里比较的是原库与写计数的诊断库 P。盲审 61 组差异中有 60 组属于这类跨库对照。P 的画面和耗时都不能代替普通 S。','诊断')
def scene(i,period,edit,view,tag,title,txt):
 r=next(r for r in dyn if int(r['period'])==period and r['arm']=='A' and r['source_arm']=='A' and r['edit']==edit and r['source_edit']=='base' and r['view']==view)
 for j,s in enumerate(('a','b')):add(i+j,r[s+'_path'],'222 · '+['白天','黄昏'][period]+' · '+r['id']+' · '+['原址',tag][j])
 record(i,tag,tag,None,None,title,txt,'场景',r['changed'])
scene(27,0,'remove','old_front','拆楼','拆除 K06-340，露出后方建筑','同一路径 A，两次独立加载。主图移去 3,245 个三角形，光追加速结构在这一档只少 843 个。前方空间清空，背景仍应保留。')
scene(29,0,'move','move_front','近移','移到近址，图像变对了，地基却错了','近移后新屋出现在机位内。地面判定误用了测绘高度，两个角在水下。照片保留为冷建实验，不能作为可用的落地案例。')
scene(31,0,'paint','old_front','换色','紫色窗棂为何出现在多栋楼上','修改的是共享键。目标楼 448 面，另有 118,169 面也用同一个键。全天这一机位 21,517 点发生变化，其中 9,872 点位于目标投影内。'.replace('全天','白天'))
scene(33,0,'remove','move_front','日间画外','同一处删除，白天只差 58 点','旧楼并不在画面内，水面峰值仍未归因。对照下一组黄昏的差异面积，可以看出仅凭相机视锥决定谁参与投影并不可靠。')
scene(35,1,'remove','move_front','黄昏长影','黄昏有超过十九万点变动','849 个离线抽样点中，按黄昏方向回溯有 837 条穿过旧楼，改成白天方向为零。支持长影解释，仍缺 GPU 逐像素获胜者。')
scene(37,0,'undo','old_front','撤销','撤销后恢复基准图','恢复组共 72 对，逐字节相同。各模式重新启动并全量构建，无法证明在线撤销时不会出现一帧错代。')
for i,n in enumerate(['01-Meter','02-Quick','03-Full']):add(39+i,R/'meter/Build221'/(n+'.png'),'221 · '+['标尺入口','快速测试','完整测试'][i])
for i,n in enumerate([32,35,46,49]):
 r=next(r for r in rows(R/'quality/222/photos.csv') if r['file']==str(n)+'.png')
 add(42+i,r['original'],'222 · '+('暮光' if n<40 else '夜间')+' · 原号 '+str(n),r['sha256'])
for i,n in enumerate([3,7,12,17,21,35,37,8,10,14,1,6]):loc(46+i,n)
(W/'photos.json').write_text(json.dumps(dict(photos=photos,pairs=pairs),ensure_ascii=False))
with (B/'images.csv').open('w',encoding='utf-8-sig') as f:
 w=csv.DictWriter(f,fieldnames=list(photos[0]));w.writeheader();w.writerows(photos)

