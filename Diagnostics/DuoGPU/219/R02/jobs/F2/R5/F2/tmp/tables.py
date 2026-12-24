import os, csv, json
from pathlib import Path
from boundary import adjacent
r=Path(os.environ['R'])
fixture=json.loads((r/'dynamic_fixture.json').read_text())
fixture['schema']="F2-R5-fixture-1"
fixture['builds']['variants'].append('fog')
added={}
for idx,(label,tag,ny) in enumerate([("Near31Lo",adjacent(31.)[0],0.),("Near31Hi",adjacent(31.)[2],0.),
        ("SlopeLo",1.,adjacent(.58)[0]),("SlopeEq",1.,adjacent(.58)[1]),("SlopeHi",1.,adjacent(.58)[2]),
        ("Mat28",28.,0.),("Mat46",46.,0.),("Mat48",48.,0.),("Mat35",35.,0.),("Mat45",45.,0.)]):
    x=335+idx*15
    added[label]=dict(material=tag,normal_y=ny,box=[x,-1,20,x+10,80,30],revision=1,
                      check="part=3.5，记录实际传入 paint.w 与处理后 n.y，跨 y=0 裁剪带，原入口与透传入口分别核销。")
fixture['objects'].update(added)
fixture['events'].append({'id':'E12','from':12,'to':13,'op':'混排幕墙、墙窗、斜面、原始 31 及邻近码，检查雾、色调、街道接触和地面受光各一次。四像素组跨海镜裁剪线。', 'receivers':list(added)+['B','R','W','W2','Mat31','Mat24','Mirror','Lake','Street','Ground']})
Path('dynamic_fixture.json').write_text(json.dumps(fixture,ensure_ascii=False,indent=2)+'\n')
def read(n):
    with (r/n).open() as f:
        return list(csv.DictReader(f))
def save(n,rows):
    with Path(n).open("w") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
rows=read("impact.csv")
for q in rows.copy():
    if q['variant']!="entry": continue
    row=dict(q,variant="fog",static_evidence="check_fog + tables")
    t=row['receiver']
    if t.startswith("material-") or t in ("49 软天空","低眩光塔","59 kovik_surface"):
        tag=t.split("-")[-1]
        row.update(effect="part=3.5 的颜色出口、雾与色调")
        if tag in ('32','37','63'):
            row['action']="幕墙按原式完成反射和合成后才交共享雾出口，不执行墙窗。"
        elif tag in ('1','2','3','4','5') or t=='低眩光塔':
            row['action']="原窗格、低眩光和砖墙分支，按严格坡度门决定共享雾或地面路径。"
        elif tag=='31':
            row['action']="仅 paint.w 精确等于 31 走独立水面出口。邻近码按原式落地面。"
        else:
            row["action"]="原材质分支，核对独立返回或街道接触后地面受光，无重复雾。"
    rows.append(row)
for v in ('entry','fog'):
    for label in added:
        row=next(q for q in rows if q['variant']==v and q['receiver']=='material-24')
        rows.append(dict(row,receiver=label,event='E12',effect='街道接触、斜屋面及水面分界',
                action='核实原始码及法线相邻浮点值、导数、地面光照与雾的出口次数。',owner='F2+M5+主线程'))
for i,row in enumerate(rows,1):
    row['change_id']=f'F2-R5-{i:03d}'
    if row['variant']=='entry' and row['receiver']=='49 软天空':
        row['action']='固定立面入口在导数和夜间出口后提前按原式取天空、雾与色调，其他入口原序。'
save("impact.csv",rows)
prior=read("frame_gate.csv")
rows=[]
for v in fixture["builds"]["variants"]:
    for m in ("split","on"):
        for e in fixture['events']:
            for name in e['receivers']:
                template=next(q for q in prior if q['fixture_id']==name) if name not in added else prior[0]
                row=dict(template,variant=v,mode=m,case=e['id'],fixture_id=name,source_epoch=e['from'],target_epoch=e['to'])
                for k in ('pipeline_epoch','instances_epoch','lights_epoch','terrain_epoch','execution','fog_count','pre_fog_rgb','clip_quad','normal_y','raw_paint','mask','ray_count'):
                    row[k]='待采'
                rows.append(row)
save("frame_gate.csv",rows)
