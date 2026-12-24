from pathlib import Path
import json,csv,os
from boundary import adjacent
r=Path(os.environ['R'])
fixture=json.loads((r/'dynamic_fixture.json').read_text())
fixture['schema']="F2-R6-fixture-1"
for tag in (47,49,51,52,53):
    lo,exact,hi=adjacent(float(tag))
    fixture["objects"][f"Quad{tag}"]=dict(material=tag,revision=1,part=3.5,
       box=[-5, -2, 12, 5, 32, 14], distance_max=620,
       corners=[exact,lo,hi,exact], interpolation="center_perspective",
       check="每案单独替换同一测试面。核对同一图元真实片元 paint.w、存活掩码、叶影与机影，不能从顶点值推定实际码。")
for e in fixture['events']:
    if e["id"] in ("E07","E10"):
        e["op"]+=" 同图元内精确码与邻近 f32 值混排，在近处直射、飞机投影、树影边界和海镜 y=0 两侧分视图比对。"
        for name in ("P","Tree","Mirror","Quad47","Quad49","Quad51","Quad52","Quad53"):
            if name not in e["receivers"]: e["receivers"].append(name)
Path("dynamic_fixture.json").write_text(json.dumps(fixture,ensure_ascii=False,indent=2)+"\n")
def rows(name):
    with (r/name).open() as f:
        return list(csv.DictReader(f))
def save(name,data):
    with Path(name).open("w") as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(data)
imp=rows("impact.csv")
for q in imp:
    if q["variant"]=="entry" and q['receiver'] in ("49 软天空","material-47","material-51","material-52","material-53"):
        q['action']="先按原判定执行投影比较采样和能见度，再按原始码返回，核查同图元相邻浮点、遮挡、雾和色调。"
for v in fixture["builds"]["variants"]:
    for tag in (47,49,51,52,53):
        imp.append(dict(imp[0],variant=v,receiver=f"Quad{tag}",region="同图元四像素及海镜裁剪交界",event="E07/E10",
            effect="飞机投影、树影、街区影及玻璃反射",action="分开核对阴影比较、投影射线和玻璃反射，逐片元比对足迹、可见度、颜色和命中。",
            static_evidence="shadow_audit.py + paths.py",owner="F2+M5+主线程"))
for i,q in enumerate(imp,1): q['change_id']=f"F2-R6-{i:03d}"
save("impact.csv",imp)
prior=rows("frame_gate.csv")
bykey={(q['variant'],q['mode'],q['case'],q['fixture_id']):q for q in prior}
data=[]
for v in fixture['builds']['variants']:
    for m in ('split','on'):
        for e in fixture['events']:
            for name in e['receivers']:
                row=dict(bykey.get((v,m,e['id'],name),prior[0]),variant=v,mode=m,case=e['id'],fixture_id=name,source_epoch=e['from'],target_epoch=e['to'])
                if name.startswith("Quad"):row["owner"]="M5+C05+主线程"
                del row["ray_count"]
                for k in ("run_id","frame_index","submission_id","required_commands","completed_commands","route_binding","snapshot_binding",
                          "flight_compare_count","leaf_compare_count","district_compare_count","shadow_ray_count","glass_ray_count",
                          "shadow_hit_id","glass_hit_id","glass_distance","glass_weight","footprint","visibility","quad_active_mask","frame_color"):
                    row[k]="待采"
                data.append(row)
save('frame_gate.csv',data)
print(len(imp),len(data))
