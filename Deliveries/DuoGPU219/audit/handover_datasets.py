"""Build the two cross-reference tables from immutable stage records."""
from common import *
from collections import Counter
revs=rows(R/'iterations.csv')
last={z['track']:z for z in revs if not z['successor']}
assert len(last)==13
out=[]
def add(k,track,who,hyp,scope,signal,flaw,repair,stop,alt,port,docs,perf=None):
 rev=last[track]
 roots=[D/Path(rev['snapshot']).parent/'input'/t/'report.md' for t in who.split('+')]
 refs=[(R/p if p[:1]!='@' else D/p[1:]) for p in docs.split('|')]
 assert all(f.is_file()for f in roots+refs),(k,[str(f)for f in roots+refs if not f.is_file()])
 z=dict(id=k,track=track,owner=who,hypothesis=hyp,observed_scope=scope,observation=signal,misjudgment=flaw,revision=repair,stop_reason=stop,alternative=alt,proposed_return=port,evidence='|'.join(map(str,refs)),handoff_round=rev['round'],handoff_manifest=rev['manifest'],handoff_report='|'.join(map(str,roots)),enabled='否',delta_gpu_ms='缺测',noise_gpu_ms='缺测',threshold_gpu_ms='缺测',net_gpu_ms='缺测')
 z.update(perf or {})
 out.append(z)
def item(s):
 for line in s.strip().splitlines():
  x=line.split('；')
  assert len(x)==12,x
  add(*x)
item("""
V0；05；V1；同序拆段全画可保持图像；219 VS 日及昏；超界36088与28084点；全画仍能变图；221收紧分段并复查28张；旧稿有新增差点；先对照完整一段；A1实验；quality.md
VA；05；V1+C04；按页内连续面边界保守裁画外；221 V 港铁与全景；28图中7图超界2677点；只查被删段会漏保留段的玻璃差异；定位到保留段并隔离尾缩；峰差74且原因未清；全画原序或按原页延迟绑定；A1暂缓；quality.md|@reviews/measure/edge-stop-221.md
VB；05；V2+V3；本帧反向深度层级和原序间接提交减少绘制；旁路VO与离线原型；旁路未见候选获胜不能证明正式跳绘；零命中不能排除改单次提交影响；补原序证据与收尾检查；真实绑定与GPU同图未知；维持原序直接绘制；A1隔离；quality.md
G-A；02；G1+G3；先求最终胜者再着色；221 GS及独立GC3；GS七图超界2871点；命中相等不能消除着色偏差；隔离诊断分叉与首错；空对照有差；先复原同库同序空对照；A1封存；quality.md|@reviews/measure/glass-stop-221.md
G-B；02；G2+M3；仅可能同距时做共面复核；220及221诊断；东岸两时段30姿态各4700843个胜者对照；仅地形飞机胜者也会满足旧检查；补城市和玻璃接收绑定及地形上界；同距硬件枚举与正式命中未证；原查询和原排序；A1封存；@reviews/measure/east-221.md
G-M；02；M3；按岸线余量跳过无用查询；仅算术及负控；放宽区间有错剔除反例；构造区间内样本不能证明硬件返回范围；增加越界样本与舍入对照；区间及共面约定未证；保留原查询次序；Dev数学模型待证；@jobs/02/R7/M3/report.md
F-old；F1；F1；老城完整前向改写；219日昏；五图分别超界205与14点；旧版与新库不能混用；退旧稿再测221常规R2；旧稿未过同图；回原材质；A1禁用；quality.md
FS；F1；F1；拆分函数可减主片元工作；221固定30Hz诊断；A减FS日4.438昏5.338毫秒；固定姿态无实时帧率证据；追加FS对F专门比较；未预登记为候选；保留消融对照；A1诊断；@reviews/measure/stages-221.md
F-native；F1；F1；将常规F推广到原生档；221 q2日昏；只有A；不同档位不能套用均衡收益；原生实跑同码并核缺箱；均衡未过尾帧门；先重做均衡确认；无回移；native.md
F1-next；F1；F1；同代切换及零权材质路径；R8离线；失效普通A与错号早释模型修订；错回执会释放在用资源；按代整组回退与拒绝；夜库未通过且两键退役；继续全库原文核对；A1独立实验；@jobs/F1/R8/F1/report.md
F2；F2；F2；幕墙窗格与照明复用；219和220替补图及R7静稿；旧抽样无新增差点；自造帧登记能误收；九类反例改为拒收；未触发替补且同代实证不足；保留导数和采样顺序；A1暂缓；quality.md
F3；F3；F3；延后邻楼命中取色；R7离线；同色37与63无法区分；错ID可能同色；改进错号负控；M1拒附件且普通管线实读未知；保持原ID与取色；A1禁用；@jobs/F3/R7/F3/report.md
F4；F4；F4；反射地表共享格址并裁近坡无效计算；R7离线；岩纹复用撤回；快算翻格及岸线色差；拒绝不合格出件；夜库和远山未证；只保留近坡CPU界；Dev保守界待证；@jobs/F4/R7/F4/report.md
F5；F5；F5；水体复用与零权早退；R7离线；快算终色位差与交错错命中；区间变化可换胜者；撤回交错和采样复用；原序与同色未证；保留原求交；无回移；@jobs/F5/R7/F5/report.md
F6；F6；F6；机型与座舱材质跨着色复用；R7离线；45库输出沿用父稿；贴花槽漏记重复；补槽位与同帧校验；逐绘制实绑缺证；保留原机型路径；A1暂缓；@jobs/F6/R7/F6/report.md
S-day；07；S1+S4；日向保守上界证空；R31仅静读；接口和默认回原；不能据格心判整格；统一坏值和双臂终签；严格预算未闭；逐射线退原；通用界拟Dev与MSL留A1；solar/README.md
S-dusk；07；S2+S5；昏向全覆盖下界证近挡；R31仅静读；保留远端最近与渐隐；不能把远挡等同全暗；补黄昏分项和候选拒装；实峰与硬件未证；缺证走原查；通用界拟Dev与MSL留A1；solar/README.md
S-pages；07；P1+P2+S3；共用连续稀疏页降低驻留；R31仅静读；每向示例池8.25MiB；池大小不等于峰值；回执标原票及缺测位；未观测项恒在；先逐项证明硬上界；Dev候选未接；solar/README.md
S-live；07；M2+S6+C02；按方向更新与撤回；R31仅静读；双臂终签已接；无凭据不能从错误猜方向；预算解析单入口；S6与C02凭据未全接；iOS均走A且混代不交；A1集成待验；solar/README.md
CORE；CORE；C01+C05；同代发布与在途退租；R10同源CPU；两方分别17和12场景；过期许可可能越过回滚；单独占入口并等排空证明；未绑定渲染器；保完好代与全量重建；Dev待验；quality/closing.md
DYN；CORE；C05；局部拆移可复现全量；222两臂两时段；仅全量冷建1760项相符；地形旧采样误判；新地点完整CPU加载；两处原选址涉水且未热更；保旧并用修正夹具复查；仅诊断；quality/closing.md|quality/dry/RUN.md
MSL；MSL；M1+M5；双入口核对可约束变体；R10离线；186项同判；文本相同不代表执行或独立发布；补能见度与夜库实票；56条缺证；实际绑定后独立取证；A1工具；@jobs/MSL/R10/M5/report.md
METER；01；I1+I2+C03；轻量标尺识别漂移；221手机；快48全200且坏期望拒收；标尺不能修正FPS；取消后重进及全关对照；硬件故障与纯净时长未证；飞行不插核；仅开发包；meter/README.md
MAP；01；I2+C03；地图稳定后停绘；221手机；8次均缺稳定正呈现；完成回调不等于显示；R8新增实际提交完成呈现分辨；未重上设备；正时间与同次启动同时具备再认；开发工具；@reviews/measure/map-221.md
X1；03；X1；同向射线分组及后续降噪超分；R7离线；标量模型与错误注入；异或不能证明写回齐全；保原像素及迟写拒收；未接队列或新重建；先测原序队列再做2乘2；Apple实验；@jobs/03/R7/X1/report.md
""")
for key,t,a,h,b in [('dispatch','05','V1','按原材质首个可达谓词分派','须证明分支与导数等价'),('stream','05','V2','延后非必需上传','16趟未证明任何安全可延后块'),('retire','05','V3','保留恢复证据','不能用旧代封口'),('late','02','G1','街道接触按需读取','编译器可能已后移'),('counter','02','G2','光照反例约束','负控不能证明硬件等价'),('scalar','02','G3','拆分标量缩短生命周期','没有寄存器与机器码证据')]:
 add('SupportF-'+key,t,a,h,'221后续独立支援','未改锁包',b,'单独交支援稿','未实测','保留原A及F常规对照','A1后续','@jobs/'+t+'/SupportF/'+a+'/report.md|@reviews/measure/selection-221.md')
pa={(x['block'],x['cut_ms'],x['metric']):x for x in rows(R/'steady/paired.csv')if x['scope']=='first_valid_per_order'}
for z in rows(R/'timing/group-signals.csv'):
 if z['primary']!='True' or z['candidate']=='A':continue
 assert z['candidate']=='F'and z['window']=='dome'
 valid=not z['block_issues']
 perf=dict(order=z['order'],heat=z['heat'],power=z['power'],block_sha=z['block_sha'],A_gpu_ms=z['mean_A'],delta_gpu_ms=z['delta_ms']if valid else '不计',noise_gpu_ms=z['N']or'缺测',threshold_gpu_ms=z['T']or'缺测',net_gpu_ms=z['net']or'不计',controls=z['controls'],drift=z['drift'])
 for cut in ('0','500','1000','2000'):
  for m in ('fps','p99_ms','worst'):
   g=pa.get((z['block'],cut,m))
   assert (g is not None)==valid
   for field in ['A','B','gain','N']:
    perf[m+'_'+cut+'_'+field]=g[field] if g else '不计'
 add(z['block'],'F1','F1','常规R2整帧穹顶8.60–9.60','221 均衡 '+('白天'if z['p']=='0'else'黄昏')+' '+z['stage'],'各截点正值为改善'if valid else z['block_issues'],'额外分类不能独占全部收益','保留原顺序与失败记录',z['block_issues']or ('黄昏全程尾帧风险且无独立确认'if z['p']=='1'else'白天复测全程P99退化且有漂移'),'独立同码，优先验证稳态及入场','仅A1备选','timing/group-signals.csv|steady/paired.csv|@reviews/measure/stages-221.md',perf)
assert len([z for z in out if z.get('order')])==10
output(R/'candidates.csv',out)
print('candidates',len(out))
