from pathlib import Path
import os,json,csv
r=Path(os.environ["R"])
f=json.loads((r/"dynamic_fixture.json").read_text())
f['schema']='F2-R3-fixture-1'
f['builds']={'variants':['probe','strict','power'],'modes':['split','on'],'exclusive_slot':'F2'}
f['objects']['A2']={"material":32,"box":[8,0,14,18,100,24],"revision":3,"born":"E02"}
for name,material in dict(Ground="旧址和新址地面投影",Street="跨区街道长影",Indirect="邻楼间接光及反射接收面",
                         Map="静止地图最终帧与停绘标记",Lake="湖泊水体",Mirror="镜像裁剪带和海面",
                         Tree="风动树木",Lights="独立灯、火焰、闪电，逐发光体细分核销",Terrain="画外山脊和高度图").items():
    f['objects'][name]=dict(material=material,revision=1)
for i,(name,mat,op) in enumerate([("Old","part<1.5","普通墙窗 window_1 正值与零两侧"),("K",59,"kovik_surface"),
                               ("Terminal","part=8","航站楼"),("Brick",3,"砖墙窗"),("Low",1.375,"低眩光塔"),
                               ("D2",2,"窗墙2"),("D4",4,"窗墙4"),("D5",5,"窗墙5"),("Soft",49,"软天空")]):
    f['objects'][name]=dict(material=mat,revision=1,box=[55+i*15,0,25,65+i*15,80,35],check=op)
f['events'] += [dict(id='E10',op='对照物逐一切换日照、视角和窗格边缘，登记独立机位及真实对象。低眩光标签覆盖0.3125两侧。',to=11,**{'from':10}),
                dict(id='E11',op='调整画外山脊和高度图，核对三点采样、地形求交及反射。',to=12,**{'from':11})]
f['requires']+=' 各组分别从初态开始，镜像与主图分开记录。先证实分派和命中。组内每个实际对象与每个独立光源须复制并细分核销行，集合不代签。'
rows=list(csv.DictReader((r/'frame_gate.csv').open()))
out=[]
for e in f['events']:
    ids=[x['fixture_id'] for x in rows if x['case']==e['id']]
    extra={"E01":"Ground Street Indirect W W2","E02":"Ground Street Indirect W W2","E03":"Ground Street Indirect W W2",
           "E04":"M Indirect","E05":"M Indirect","E06":"M Indirect","E07":"Tree Lights Ground Street Indirect B A2",
           "E08":"Lake Mirror Terminal Ground Street","E09":"R M Map Indirect","E10":"Old K Terminal Brick Low D2 D4 D5 Soft Mirror Lake R M W W2 B A2",
           "E11":"Terrain Ground Street Mirror Lake M R B W A2"}
    e['receivers']=ids+extra[e['id']].split()
    assert len(set(e['receivers']))==len(e['receivers'])
    for v in f['builds']['variants']:
        for m in f['builds']['modes']:
            for id in e['receivers']:
                row=dict(variant=v,mode=m,case=e['id'],fixture_id=id,source_epoch=e['from'],target_epoch=e['to'])
                row.update({key:'待采' for key in 'actual_id old_version new_version old_bounds new_bounds swept_bounds affected_receivers period quality view light_id snapshot arm_digest required_id actual_lib full dynamic switch_back stable hits pixel_delta late_rejected map_final_frame map_idle_stopped'.split()})
                row.update(owner="C05+主线程",status="待验")
                out.append(row)
def write(name,rows):
    with open(name,'w') as file:
        w=csv.DictWriter(file,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
write('frame_gate.csv',out)
Path('dynamic_fixture.json').write_text(json.dumps(f,ensure_ascii=False,indent=2)+'\n')
data=list(csv.DictReader((r/'impact.csv').open()))[:26]
out=[]
for v in f['builds']['variants']:
    def append(x):
        x['variant']=v
        x['change_id']=f'F2-R3-{len(out)+1:03}'
        out.append(x)
    for i,orig in enumerate(data,1):
        x=orig.copy()
        x['static_evidence']='verify.check_power' if v=='power' else 'verify.check_schedule'
        if i in [1,2,3,4,5,7,8]:
            x['action']+=dict(probe='，仅目标玻璃先求交后完整环境',strict='，仅目标玻璃提前整理原合成项',power='，每次窗天空独立复用三项日盘幂')[v]
        if i in (6,16,17,18) and v=='power':
            x.update(effect="window_sky 直接或间接使用",action="逐片元重算三幂，保留本次调用输入和原合成次序")
        if i==18 and v!='power':
            x.update(action="window_1>0 时保留原序天空和求交，复查旧城共享合成封装及命中")
        if i==19 and v=='power':
            x.update(effect='sky_from 原式对照',action='走 false 包装，独立核查原日盘项与早退')
        append(x)
    def extra(name,effect,action,region='全图及镜像',event='视角、光源或编辑'):
        x=data[0].copy()
        x.update(receiver=name,region=region,event=event,effect=effect,action=action,static_evidence='dynamic_fixture + verify.tables',owner='F2+C05+主线程')
        append(x)
    extra('低眩光塔','窗墙首层天空','标签差>0.3125 时保留 0.072 天空，无膜层求交。'+('同次幂项复用' if v=='power' else '原式负对照'))
    for name in ('地面投影','街道投影','间接光接收面'):
        extra(name,'动态失效','旧址、新址、扫过区和画外跨区接收面全部刷新，按各光源分列','远至投影和间接光实际影响范围','E01–03 与 E07')
    extra('地图停绘','地图补帧','更新 W、W2、R、M 后补最终帧并确认空闲停绘','静止地图','E09')
    if v=='power':
        for name in ['skyBase','building_light','water_radiance','landscape part>=90','landscape part=88','standby']:
            extra(name,'sky_from 包装对照','非窗天空固定 false，按本次视图、方向、光源和几何重算，保留时段早退。')
write('impact.csv',out)
