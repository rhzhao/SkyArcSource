from pathlib import Path
import os,csv,json,hashlib
Q=Path(__file__).resolve().parents[1]
D=Q.parent
P=Path('/Volumes/SkyArcStorage/Deliveries/DuoGPU231')
T=Q/'stage'
def rows(p):
 with open(p,encoding='utf-8-sig') as f: return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def pin(p,h=''):
 p=Path(p).resolve(strict=True)
 assert str(p).startswith('/Volumes/SkyArcStorage/')
 hh=sha(p)
 if h: assert h==hh,(p,h,hh)
 return dict(path=str(p),sha=hh)
cases=[]
def add(family,src,serial,layer,left,right,L,R,note,ref,kind='路线',period='白天',expect=None,peak=None,place='',related=None):
 n=276+len(cases)
 if not str(ref).startswith('/'):ref=D/ref
 assert Path(ref).is_file(),ref
 cases.append(dict(id=str(n),family=family,source=src,serial=serial,layer=layer,left=left,right=right,L=L,R=R,note=note,ref=str(ref),kind=kind,period=period,expect=expect,peak=peak,place=place,related=related or []))
h=P.parent/'DuoGPU228'/'photos.csv'
photos=rows(h)
def handset(build,arm,period,index,note,kind='路线',related=None):
 a,b=[[o for o in photos if (o['build'],o['period'],o['nora'],o['arm'])==(str(build),str(period),str(index),m)][0] for m in ['F',arm]]
 add('历代材质',str(build)+' '+arm,[211,325,490,565,610][index-1],'手机截图','旧 F',arm,pin(a['original'],a['sha256']),pin(b['original'],b['sha256']),note,h,kind,['白天','黄昏'][period],int(b['changed']),int(b['peak']),b['scene'],related)
for j in range(1,6):
 handset(228,'FB',0,j,'合并材质分支。五张中前四张共 2,140 个差点，东岸占 1,561 个。最后一个机位同图。仅凭固定回放的局部省时不足以放行。','路线',[280,284])
for j in range(1,6):
 handset(229,'FH',0,j,'同版 FT 与 FH 在这五个机位的候选 PNG 逐张相同。前四张共 2,067 个差点，不能重复计数。相同差分不能指认共同成因。','路线',[[23,13,8,27,12][j-1]])
for a,p in [('FR',0),('FW',0),('FW',1),('FC',0),('FC',1)]:
 handset(228 if a=='FR' else 230,a,p,2,{'FR':'拆出反射。十个机位都同图，实飞老城 GPU 反而多用约 0.86 ms。','FW':'线程分流。日昏固定回放同图，实飞八个窗口都慢，停在性能关。','FC':'高度采样。两次老城配对一正一负，上传量也不同。这个 230 FC 与本轮 Mac 函数常量实验名称相近，代码不同。'}[a],'同图对照')
assert len(cases)==15
old=D.parents[1]/'219/R02/images/b221'
for table,arm in [('fixedFive','V'),('splitG','GS')]:
 r=rows(old/(table+'.csv'))
 for b in r:
  if b['arm']!=arm or (arm=='V' and b['changed']=='0'):continue
  a=next(x for x in r if x['run']==b['reference'] and x['image']==b['image'])
  assert a['sha256']==b['base_sha']
  period=int(b['period'])
  idx=int(b['image'][-6:-4])
  serial=idx if arm=='V' else [211,325,490,565,610][idx-1]
  note='实际裁剪建筑。28 个固定机位有 7 个超过五次 A 的范围，共 2,677 点。这里收齐这 7 个机位。差点本身不能证明漏掉了一整栋楼。' if arm=='V' else ('玻璃拆分对照。按五次 A 的范围，共七张超界 2,871 点。本张超界 '+b['beyond']+' 点。'+('这里对照首拍 A，右图与另一拍 A 相同，不能把原版波动算成回归。' if idx==5 else ('白天与 229 FT 对应机位差分相同，不能由此确定成因。' if period==0 else '黄昏独立判读。')))
  add('历史裁剪与玻璃','221 '+arm,serial,'手机截图','A 首拍',arm,pin(a['path'],a['sha256']),pin(b['path'],b['sha256']),note,old/(table+'.csv'),'自身波动' if arm=='GS' and idx==5 else '路线',['白天','黄昏'][period],int(b['changed']),int(b['peak']),('定点 ' if arm=='V' else 'Nora ')+f'{idx:02}',([308+period] if idx==5 else ([[23,13,8,27][idx-1]] if period==0 and arm=='GS' else [])))
assert len(cases)==32
for per in (0,1):
 aa=[o for o in r if o['image']=='Nora-05.png' and o['period']==str(per) and o['arm']=='A']
 a=aa[0];j,b=next((k,c) for k,c in enumerate(aa) if int(c['changed'])>0)
 add('历史裁剪与玻璃','221 A 重拍',610,'手机截图','A 第 1 拍','A 第 %d 拍'%(j+1),pin(a['path'],a['sha256']),pin(b['path'],b['sha256']),'同一时段的五拍原版出现两种结果。波动集中在越顶机位，右图也与该时段的 GS 截图一致。',old/'splitG.csv','自身波动',['白天','黄昏'][per],int(b['changed']),int(b['peak']),'Nora 05',[302+5*per])
sol=D.parents[1]/'223/Solar01'
srows=rows(sol/'results/blind-key.csv')
for num in ('101','107','05','143','19','157','97','98'):
 b=next(o for o in srows if o['number']==num)
 L,R=[pin(sol/b[t+'_file'],b[t+'_sha']) for t in ['left','right']]
 diagnostic=b['right_mode'] in ['P','I']
 note={'101':'实时流送的两个版本差 32 点，后续对照没有稳定复现。不能指认太阳查表造成。','107':'另一次实时流送在越顶机位同图。跨包回看，不能用这张覆盖之前的记录。','97':'写入诊断数据的 P 版与 A 不同。317 在相同机位禁写计数，仍得到与这里相同的右图。','98':'保留诊断库和查表，禁止写计数。启动记录为 flags=1、control=2。右图与 316 的 P 图相同，无法将这些变化指认为正式查表误差。'}.get(num,'这是写入诊断数据的 P 版，与普通路线不同。请同时看相同机位、不带探针的 S 版本。' if diagnostic else '不带探针的 S 版。28 个固定机位均与 A 同图，首轮四种条件的实飞都变慢，因此搁置。')
 add('历史探针对照',b['build']+' '+b['right_mode']+(' 诊断' if diagnostic else ' 无探针'),int(b['left_serial']),'手机截图','A',{'S':'S 无探针','P':'P 探针','I':'I 禁写计数'}[b['right_mode']],L,R,note,sol/'results/blind-key.csv','探针干扰' if diagnostic else ('流送差异' if num=='101' else '同图对照'),['白天','黄昏'][int(b['period'])],int(b['pixels']),int(b['peak']),b['scene'],[len(cases)+276+(-1 if len(cases)%2 else 1)])
assert len(cases)==42
def rb(run,s,rep,layer):
 path=D/'maclab'/run/('main' if layer=='main' else '')/f'{s}-{rep:04d}.bgra'
 return pin(path)
def arm(family,src,s,lr,rr,l,r,note,ref,kind='路线',reps=(1,1),layer='定点读回',related=None):
 add(family,src,s,layer,l,r,rb(lr,s,reps[0],layer),rb(rr,s,reps[1],layer),note,ref,kind,related=related)
for run,k,label in [('d3cut01-split',1,'单断点'),('d3reloc01',1,'原缓冲 O'),('d3reloc01',2,'同偏移 S'),('d3reloc01',3,'零偏移 Z'),('d3cut01-f2',1,'F 复画')]:
 arm('分段与入口','D3 '+label,490,'d3cut01-f1',run,'F 不切段',label,'只切第 7 页一次，面数和顺序保留。三种缓冲位置各两读，六次与同一切段图逐字节相同。对未切段的 F 都差 614 点。' if run!='d3cut01-f2' else '相邻两次未切段 F 同图，保留参照。','jobs/D3/r4/report.md','路线' if run!='d3cut01-f2' else '同图对照',(1,k),related=[3,318,322])
for ss in [211,325,565]:
 arm('分段与入口','P1B · FC(true)',ss,'r3a-f','r3a-fc','F','函数常量 true','没有删除着色逻辑。四批都在三个机位重复 6、1、1 个差点，最大只差 2 级。停用是因为重复不一致，尚无可见劣化的证据。','maclab/round3-close.md',related=[326,327])
for mode,label in [('true','字面 true'),('copy','复制入口')]:
 arm('分段与入口','P1 对照',211,'r3a-f','r3a-'+mode,'F',label,'本臂四批共 20 对均与 F 同图。请与相同机位的函数常量版本对照。','maclab/round3-close.md','同图对照',related=[323])
for mode,label in [('copy','COPY'),('hlp','HLP')]:
 arm('分段与入口','玻璃 '+label,565,'gl3d-f','gl3d-'+mode,'F',label,'复制入口对 F 的 30 对中，只有这 1 对出现 1 点蓝通道变化。' if mode=='copy' else 'HLP 与 F 配对 30 次均同图。暂停的依据是空改对照与同一 F 不稳定，无法可靠归因。','maclab/round3-close.md','基线检查' if mode=='copy' else '同图对照',related=[328,329])
assert len(cases)==54
for label,sub,l,r,note in [('X2 · 24 B','x2-check-01','00-f.raw','02-x24.raw','压缩存储的代理场景。136 个差点只占这块小样，不能换算为整机游戏差点。'),('X2 · 60 B','x2-check-01','00-f.raw','01-x60.raw','保留更多属性后，小样同图。完整场景还要单独看第 550 帧。'),('X3 · 队列','x3r2-01','direct_rgba.raw','x3_noop_rgba.raw','分桶重排与直接输出的代理颜色相同。16 个小型负载测试未显示稳定收益，不能据此判断完整着色器画质。')]:
 add('延迟着色',label,325,'128 × 96 小样','直接输出',label,pin(D/'maclab'/sub/l),pin(D/'maclab'/sub/r),note,'maclab/round3-close.md','代理小样',place='局部代理',related=[330,331,332,333])
def both(fam,src,ss,a,b,ix,iy,note,ref,kind='自身波动',lab=None):
 k=276+len(cases)
 for t in ['main','post']:
  l,r=lab or (a+' 第 '+str(ix+1)+' 遍',b+' 第 '+str(iy+1)+' 遍')
  arm(fam,src,ss,a,b,l,r,note,ref,kind,(ix,iy),t,[k+int(t=='main')])
for base in ('xmotion01','x550a','x550b','x550c'):
 both('延迟着色','X2 · 60 B '+{'xmotion01':'首次','x550a':'单帧 A','x550b':'单帧 B','x550c':'同轨'}[base],550,base+'-F1',base+'-D',0,0,'首次 123 帧中，只有 550 帧出现变化。三次 F 一致。两次单帧和一次同轨重试都未复现，保留首次反例。','maclab/round3-close.md','路线' if base=='xmotion01' else '未复现',('直接 F','片上延迟 D'))
for ss in (314,534):
 both('延迟着色','X2 · 60 B 同轨',ss,'x550c-F2','x550c-D',0,0,'第 550 帧没再出现相同变化，但另两个位置与同组末次 F 有差。仅说明这批画面不完全一致。','maclab/round3-close.md','路线',('末次 F','片上延迟 D'))
for ss in (523,530):
 both('延迟着色','X2 · F 自比',ss,'x550c-F1','x550c-F2',0,0,'同轨两次原 F 也有变化。这一处不能归因给延迟着色。','maclab/round3-close.md',lab=('首趟 F','末趟 F'))
assert len(cases)==73
for ss in [314,322,333,523]:
 both('旧 F 重复','F · 连续轨迹',ss,'stage1-a','stage1-b' if ss==523 else 'stage1-c',0,0,'相同着色代码沿同一航线重复。主色已有少量变化，单看后处理无法解释来源。','analysis/stage1/comparisons.csv',lab=('第 1 趟 F','第 '+('2' if ss==523 else '3')+' 趟 F'))
for ss in (322,558):
 both('旧 F 重复','F · 原位复画',ss,'i02','i02',0,3,'同一场景重画四次，第 4 次出现变化。八项可读输入及两级深度没有对应变化。','maclab/round4-close.md')
both('旧 F 重复','F · 历史切换',530,'i02','i04',0,0,'不同前序条件下的 F，有少量差异。它与同场景四次复画分开记录。','tools/inputs/report.md','跨批对照',('i02 首遍','i04 首遍'))
both('旧 F 重复','F · 跨批',575,'i03','n61-F',0,1,'早期批次对照第六轮多数结果。与同轮首遍的 333 点变化幅度不同，不能用跨批对照冲掉原记录。','maclab/round6-close.md','跨批对照',('i03 首遍','第六轮 F 第 2 遍'))
assert len(cases)==89
arm('玻璃与法线','W′ 玻璃记录',558,'obs4-W','obs4-W','W′ 第 4 遍','W′ 第 1 遍','图 275 对应的后处理。该组 37 处方向改变中，8 处与主色变化共址，其余 29 处主色不变。','maclab/round5-close.md','自身波动',(3,0),'post',[275])
for run,ss,x,y,label in [('obs1-F',322,0,2,'F'),('obs1-F',534,0,1,'F'),('obs1-F',534,0,2,'F'),('obs1-F',534,1,2,'F'),('obs1-F',550,0,3,'F'),('obs2-W',523,0,1,'W'),('obs2-W',545,0,1,'W'),('obs3-C',333,0,1,'C'),('obs3-C',523,0,1,'C'),('obs4-W',523,0,1,'W′')]:
 both('玻璃与法线','R5 · '+label,ss,run,run,x,y,'同一次启动、同一画面四遍中的不同结果。'+{'F':'未加附加写出，旧 F 也可能有差。','W':'记录玻璃查询的版本。首组方向变化没有与主色差点重合。','C':'只记录表面编号的版本，输出仍可细微变化。','W′':'同版 W 再启动。此帧两处主色变化没有立面记录。'}[label],'maclab/round5-close.md')
for run,ss,x,y,label in [('n62-N',333,0,1,'N'),('n62-N',524,0,1,'N'),('n62-N',558,0,1,'N'),('n63-C',322,0,1,'C'),('n64-N',523,0,2,'N′'),('n64-N',550,0,3,'N′'),('n64-N',575,0,2,'N′'),('n64-N',575,0,3,'N′'),('n64-N',575,2,3,'N′')]:
 both('玻璃与法线','R6 · '+label,ss,run,run,x,y,'同一机位重复读回。'+{524:'三个主色差点没有对应的立面记录。峰值 118 级，成因未明。',558:'这处颜色变化在上一轮两块玻璃的 258 个关注位置之外。',575:'重复的法线诊断组只有零星变化。对照图 271、272 时需区分不同程序。',523:'这一点主色不同，后处理后两张相同。'}.get(ss,'附加写出会影响运行。不能据此推断手机画面或实际帧率。'),'maclab/round6-close.md')
assert len(cases)==128, len(cases)
out=Q/'qa'/'plan.json'
blob=json.dumps(cases,ensure_ascii=False,indent=2)
if out.exists():assert out.read_text()==blob
else:out.write_text(blob)
for a in cases:print(a['id'],a['source'],a['serial'],a['layer'])

