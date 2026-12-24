"""Evidence by object and by receiver. No runtime or packaging changes."""
from common import *
from collections import Counter
q=R/'quality/222'
vis=rows(q/'views.csv');pix=rows(q/'pixels.csv');oracle=rows(q/'oracle.csv');sc=rows(q/'scene.csv')
assert len(vis)==192 and all(x['ok']=='True' for x in oracle)
out=[]
def note(obj,change,old,new,swept,main,sh,ref,bvh,mat,light,reuse,proof,pending,owner,link,**kw):
 f=D/link[1:] if link.startswith('@') else R/link
 assert f.is_file(),f
 out.append(dict(object_id=obj,action=change,old=old,new=new,swept_and_receivers=swept,primary_and_background=main,shadow=sh,mirror_water_glass=ref,AS_and_hit_id=bvh,material_texture=mat,indirect_and_lights=light,permitted_reuse=reuse,observed=proof,not_verified_or_stop=pending,owner=owner,evidence=str(f),**kw))
loc='old(1822.2971,-2633.6389)'
near='near(+60,+25)'
far='far(+400,-300)'
states={'base':(loc,loc,'base'),'remove':(loc,'removed','base'),'move':(loc,near,'base'),'rebuild':(loc,far,'base'),'paint':(loc,loc,'base'),'undo':(near,loc,'base'),'redo':(loc,near,'move'),'reject':(loc,loc,'base')}
for batch in ['r9daya','r9duska','r9dayf','r9duskf']:
 a=[x for x in vis if x['batch']==batch]
 if not a:continue
 for mode,(old,new,ref) in states.items():
  rows6=sorted([x for x in a if x['mode']==mode],key=lambda x:x['id'])
  assert len(rows6)==6
  z=rows6[0];p=z['period'];arm=z['arm']
  assert all(x['run']==z['run'] for x in rows6)
  delta=[x for x in pix if x['batch']==batch and x['edit']==mode and x['purpose']!='material']
  assert len(delta)==(0 if mode=='base'else 6)
  assert all(x['source_edit']==ref for x in delta)
  same=[x for x in pix if x['edit']==mode and x['period']==p and x['purpose']=='material']
  assert len(same)==6 and all(x['same_file']=='True'for x in same)
  o=[x for x in oracle if x['batch']==batch and x['edit']==mode]
  grade=[x for x in sc if x['batch']==batch and x['mode']==mode]
  assert len(grade)==int(mode!='base')
  diff=' | '.join(x['id']+'='+x['changed'] for x in sorted(delta,key=lambda e:e['id'])) or 'base'
  move=mode in ('move','undo','redo','rebuild'); c=mode=='paint';d=mode=='remove'or move
  note('K06-340 / 06:465473..467098',mode,old,new,
  '旧址、新址、两址之间扫过区和两侧接收区均须检查，实拍只有冷建端点' if move else ('06包同键楼与受光邻楼' if c else '旧址、后排可见面、画外投影区'),
  '全量重建22页，重判露底与遮挡' if d else '按原几何冷建并对比颜色',
  ('重算日向' if p=='0'else '重算昏向长影') if d else '仅几何、透明与投影属性同版可用',
  '反射格、玻璃与水面须从本次相机重算，反射像素不跨帧用',
  '核843个class0及命中表，需绑定同代实例' if d else '几何未动，核同代命中材质',
  '共享键448+118169面，壳0，其他同键也变' if c else '保持源材质和UV，重验各页归属',
  '重评相邻反弹、灯光接收与远影，实拍未单独隔离',
  '冷建未复用旧帧，只允许相同源图、材质、UV和编码版本',
  '六图同模式A/F同字节。参考 '+ref+' 的差点 '+diff,
  ('原选址未通过真实地面水位。'if move else '')+'未证实时发布、扫过区、GPU命中与部件回收',
  'C05/C01/C03/I2/Q1–3','quality/222/pixels.csv',batch=batch,period=p,arm=arm,run=z['run'],photos='|'.join(x['file']for x in rows6),num_oracle=len(o),scene=grade[0]['verdict']if grade else 'reference',arm_match=6)
assert len(out)==32,Counter(x['batch']for x in vis)
def add(s):
 for l in s.strip().splitlines():
  x=l.split('；')
  assert len(x)==16,(len(x),x)
  note(*x)
add("""
K06-340；新干地方案；原址；近(+80,-72)远(-16,-496)；两端+扫过区+新暴露面；CPU八包重建；须按新地块重算；CPU反射格随楼变化；未建GPU AS；基准材质不变；间接光须重算；不沿用旧DYN机位；CPU八种重建；手机及连续过程未验；C05/C01；quality/dry/RUN.md
F1-R2；老城正向材质；A；FS与F；港铁至穹顶及东岸相同材质与镜像；同源墙体和窗格逐像素；按原投影逐次查；干镜像独立uniform，水面原查询；原查询顺序与ID；固定贴图UV与材质；原照明不降档；纯底色可复用，受光与反射不缓存；221日昏300对运动同文件；首秒缺同上传及全程P99风险；F1/M1/M5；quality.md
V-A；建筑段视锥；整段；屏外细段；港铁与07/21保留玻璃；每个视图重算，不删投影源；画外投影者保留；镜像用独立相机；原几何不可随主图裁；原材质；保留画外灯光；仅重用无变动网格；7图超界2677点；停用；V1/C04；quality.md
V-B；保守深度；全画；原序间接；屋脊门洞与近裁面；本帧深度逐样本须覆盖；独立投影；禁止移用主视图结论；按原几何；不透明资格重核；不略外部光源；旧帧仅可排序；离线模型与旁路；退出和文件实绑未证；V2/V3；@jobs/05/R8/V3/report.md
G；玻璃；原始反射；后移着色与复核；东岸幕墙及画外目标；检查保留玻璃像素；原日照；海湖与窗体重算；同距顺序、距离、材质和ID必须全同；核位相同也不能只看色；各光源逐帧；只保静态几何；GS七图超界；全组关闭；G1/G2/G3/M3；quality.md
Sun-day；转向；白天旧方向；当天新方向；新旧投影及全接收面；重建日上界；撤旧近挡证据；主镜分别查；同代AS；纯色UV未变；另算树光和反弹；仅同戳格；R31静读；预算恒拒绝；C02/S1/S4/P1；solar/README.md
Sun-dusk；近地平；黄昏；长影及换向；远端接收区越出可见界；按昏下界；保留最近距离渐隐；水面和玻璃各重算；同代AS；纯色可留；暮光夜间仍算其他光源；不能借白天格；R31静读；全向失效未验；S2/S5/M2；solar/README.md
S-pages；局部拆建与换灯；旧票；新票；新旧投影并集与后方；脏页重建；缺页回原；禁止跨代复用；发布前冻结世界和载荷；透明改动全引用失效；重建受影响反弹；仅同票同源；R31静读；S6严格门未接；S3/S6/P2/M2；solar/README.md
F2；幕墙近远切换；普通库；专用候选；窗棂与邻楼；原导数；不越过隐式导数；独立视图；同代命中表；原UV；原受光；只读同帧；静态资料；同帧信任链未验；F2；@jobs/F2/R7/F2/report.md
F3；邻楼命中换色；原地址；按需取色；同色异ID与反射区；查实址；不改遮挡；反射重算；必须核命中ID；表37与63相同；反射与间接光重验；只复用同一行；CPU反例；M1拒附件；F3；@jobs/F3/R7/F3/report.md
F4；地表接触；原格址；近坡裁减；岩面铺装岸线；按接触地形重判；重算山脊；远山镜像独立；地形变化失效；核纹理格边；重算地形反弹；仅原图复用；CPU静态；快算错格；F4；@jobs/F4/R7/F4/report.md
F5；水体视角变化；原序；备选；岸线码头与飞机越窗；重算水面；独立投影；不可复用旧反射；最近胜者原序；保留坐标；原光；无旧像素；CPU反例；位差和错命中；F5/M3；@jobs/F5/R7/F5/report.md
F6；切机；Arc07；其他机型；机影扫区与座舱；实例贴花同代；按机型重投；反射按新变换；换实例与材质；重绑槽12；机灯和受光重算；同机型静态网格；CPU负控；实际实参未验；F6；@jobs/F6/R7/F6/report.md
lighting；树风、车灯、火、爆炸、闪电；上帧；本帧；移动光和树扫区及反射接收面；各效果独立；投影重算；水面与玻璃重算；透明和变形触发AS更新；无变材质可复用；重算照明与反弹；不借历史颜色；动态约束审查；未独立触发；C02/C03；solar/README.md
map；突切和停绘；飞行或冷启；地图稳定；整视图与流送区域；正呈现才确认；重判机位；重建可见集；按视图绑定；只复用已验证资源；重判当帧；不借前次呈现；8次无稳定正呈现；保持未通过；I2/C03；@reviews/measure/map-221.md
frame；压力和迟到；最后完整代；试用或回滚；全部在途引用；拒混代；同票；同票；同票；同票；同票；完好且仍持有才可回退；R10双向联测；编码器与真实故障待验；C01/C05；@jobs/CORE/R10/C01/report.md
03；排序和重建；原像素；队列槽；急转、掠射、拆楼、闪电；按原ID写回；不变查询；镜面运动与历史丢弃；帧号和命中同源；辅助法线粗糙度同帧；照明变化须清历史；仅当帧；CPU模型；迟写和量化风险；X1；@jobs/03/R7/X1/report.md
""")
output(R/'impact.csv',out)
print('impact',len(out))
