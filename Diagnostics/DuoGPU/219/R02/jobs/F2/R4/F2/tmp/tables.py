from pathlib import Path
import csv,json,os
r=Path(os.environ['R'])
def save(name, rows):
    with open(name,'w') as out:
        w=csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
variants=['probe','strict','power','entry']
f=json.loads((r/'dynamic_fixture.json').read_text())
f['schema']='F2-R4-fixture-1'
f['builds']['variants']=variants
newlights=dict(Moving='移动灯',Flame='火焰',Flash='闪电',Blast='爆炸光')
for key,desc in newlights.items():
    f['objects'][key]=dict(material=desc, revision=1,check='逐光源核对独立版本及受影响接收者，不支持时不得记为通过')
del f['objects']['Lights']
for i,n in enumerate([47,51,52,53,33,38,64,31,24]):
    x=200+15*i
    f['objects']['Mat'+str(n)]=dict(material=n,revision=1,box=[x,-1,20,x+10,80,30],check='主图与镜像，材质交界、连续运动和裁剪线两侧')
frames=[]
headers=next(csv.reader((r/'frame_gate.csv').open()))
for e in f['events']:
    group=e['receivers']
    if e['id'] in ('E01','E02','E03'):
        group.extend(['Lake','Mirror'])
    if e['id']=='E07':
        group.remove("Lights")
        group.extend(list(newlights)+['Old','K','Terminal','Lake','Mirror','Soft','Brick','Low','D2','D4','D5'])
        e['op']+='。爆炸光与其他光源分别登记，各接收者按光源再拆行。'
    if e['id'] in ('E07','E10'):
        group.extend(k for k in f['objects'] if k.startswith('Mat'))
    assert len(set(group))==len(group)
    for v in variants:
        for mode in ('split','on'):
            for obj in group:
                row=dict.fromkeys(headers,'待采')
                row.update(variant=v,mode=mode,case=e['id'],fixture_id=obj,source_epoch=e['from'],target_epoch=e['to'],owner='C05+主线程',status='待验')
                row.update({key:'待采' for key in ('scene_epoch','shadow_epoch','tlas_epoch','blas_epoch','hits_epoch','material_epoch','mirror_epoch','retire_after_last_use')})
                frames.append(row)
save('frame_gate.csv',frames)
Path('dynamic_fixture.json').write_text(json.dumps(f,ensure_ascii=False,indent=2)+'\n')
data=list(csv.DictReader((r/'impact.csv').open()))[:31]
rows=[]
def add(v,x):
    x['variant']=v
    x['change_id']=f'F2-R4-{len(rows)+1:03}'
    x['static_evidence']={'probe':'check_schedule','strict':'check_schedule','power':'check_power','entry':'check_entry'}[v]+' + tables'
    rows.append(x)
for v in variants:
    for i,base in enumerate(data,1):
        x=base.copy()
        x['action']=x['action'].split('，仅目标玻璃')[0]
        if i<=8 or i in (16,17,18,19,27):
            if i<=8 or i in (16,17,18):
                x['action']='原式按同代视图、光源和几何更新。'
            x['action']=x['action'].replace('原式负对照','')
            change='原式对照，核查包装边界与命中。'
            if v=='probe' and i in (2,4,5,7,8):
                change='仅原门内先求交再完整计算环境。'
            if v=='strict' and i==2:
                change='有框幕墙提前保存三项角度，暖光和双幂仍在求交后。'
            if v=='power' and (i<=8 or i in (16,17,27)):
                change='有直射时在本次窗天空分支内共用三幂，无直射走原窗天空。'
            if v=='entry' and i not in (17,18):
                change='仅固定 part=3.5 的入口，保留导数及夜间出口，按原日照着色。'
                if i==19:
                    change='固定立面入口在导数和夜间出口后提前按原式取天空、雾与色调，其他入口原序。'
            x['effect']=x['receiver']+' 光照及反射'
            x['action']+=change
        if i in (21,22):
            fn='sea_fs' if i==22 else 'water_radiance'
            x.update(effect='水面反射与画外楼影',action=fn+' 仍直调原 sky_from。独立重算水面反射，核验楼体变更、镜像分区和时段。')
        if i==23:
            x['action']='原 y<0 丢弃，固定 part=3.5，经导数后独立重算环境与山脊，禁止复用主图。'
        if i==26:
            x.update(receiver='apple 与 post',effect='独立光栅及后处理对照',action='保持两份冻结指纹，核查渲染档、尺寸与空间超分。')
        add(v,x)
    if v=='power':
        for fn in ['skyBase','building_light','water_radiance','landscape part>=90','landscape part=88','sea_fs']:
            x=data[0].copy()
            x.update(receiver=fn,effect='原 sky_from 直接使用者',action='原文对照，去除旧包装影响。独立核查天空、消光和相关倒影随动。')
            add(v,x)
    if v=='entry':
        for n in [47,51,52,53,33,38,64,31,24]:
            x=data[0].copy()
            x.update(receiver='material-'+str(n),effect='固定立面及镜像入口',
                     action='核查导数后早退的雾、动态噪声和色调。' if n in (47,51,52,53) else '原光照与分派完整，保留街道接触、遮挡和雾化出口。')
            add(v,x)
save('impact.csv',rows)
print(len(rows),len(frames))
