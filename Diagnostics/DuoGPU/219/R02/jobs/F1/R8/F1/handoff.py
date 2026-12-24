"""R8 traceability. Parent text read-only. All emitted data stays in this folder."""
from collections import Counter,defaultdict
from pathlib import Path
from assemble import D,P,PARENT,ROOT,digest,rows,table,write,frozen,patchfile

E=ROOT/'evidence'
def inventory():
    assets=E/'inherited'
    lights=rows(assets/'lights.csv')
    streams=rows(assets/'light_sources.csv')
    by_key=defaultdict(list)
    for x in lights:by_key[x['source'],x['stream']].append(x)
    assert len(streams)==len(by_key)==18
    for r in streams:
        data=by_key.pop((r['source'],r['stream']))
        assert [int(x['local_0']) for x in data]==list(range(int(r['count'])))
        assert digest(b''.join(bytes.fromhex(x['raw_le']) for x in data))==r['payload_sha256']
    assert not by_key
    for name,n in [('lamps',1784),('lights',103)]:
        assert [int(x['global_0']) for x in lights if x['stream']==name]==list(range(n))
    assert sum(len(x['grid_cells_0'].split()) for x in lights)==7935
    assert len(rows(assets/'fixtures.csv'))==1110
    models=Counter(x['model'] for x in rows(assets/'parked_lights.csv'))
    parked=rows(assets/'parked_instances.csv')
    assert len(parked)==22 and sum(models[x['model']] for x in parked)==3360
    pages=rows(ROOT/'history/R6/evidence/page_totals.csv')
    assert len(pages)==22 and sum(int(r['tiles']) for r in pages)==455
    assert sum(int(r['short_triangles']) for r in pages)==4021377
    old=rows(assets/'b219.csv')
    assert len(old)==20 and [sum(int(x['beyond']) for x in old if x['arm']==k and x['period']==p)
                            for k in ('FS','F') for p in ('0','1')]==[0,0,205,14]
    assert max(int(x['peak']) for x in old)==5
    print('PASS archived 18 streams, 1784 lights in 7935 cell associations, 103 beacons, 1110 sites and 22 parked models / 3360 vertices.')
    print('PASS old 219 image table retained, FS 0/0, F 205/14, peak 5. No R8 capture.')
    light=rows(P/'lighting.csv')
    assert len(light)==20
    for x in light:
        x['verification']=x['verification'].replace('R7沿用静态证据','R8沿用静态证据')
    write(ROOT/'lighting.csv',table(' '.join(light[0]),[tuple(x.values()) for x in light]))
    costs=rows(P/'costs.csv')
    write(ROOT/'costs.csv',table(' '.join(costs[0]),[tuple(x.values()) for x in costs if x['family'] not in ('material','zero')]))
    assert len(rows(ROOT/'costs.csv'))==120

def impact():
    old=rows(P/'impact.csv')
    assert len(old)==61
    prior=[]
    for r in old:
        r['evidence']=' + '.join(str(P/name) for name in r['evidence'].split(' + '))
        r['state']='R7历史 · '+r['state']
        prior.append(tuple(r.values()))
    fresh=[
      ('NF1-R7-01a','普通 A 库与逐帧选择','所有库、画质和视图','A 漂移后仍走可绘制回退','独立 Reject 或持有快照的 A 计划','库来源、封印、选库、版本或命令缺失则停绘，保留已知一致帧','jf1_route.rs + evidence/parent_witness.log + evidence/faults.csv','真实选库与原子使用','F1/C03/I2','CPU修复'),
      ('NF1-R7-01b','全景页和同代依赖','22 页、14 依赖，含离屏投影和镜像','可见性回调中撤销或换代','前后核可用性，提交再核发布对象、页及凭据','异代拒收，同代异发布不得替换在建计划','jf1_caps.rs + evidence/generations.csv + route_check.rs','实际冻结与帧边界发布','F1/C05/C03','CPU修复'),
      ('NF1-R7-01c','伴随资源组三槽','硬件、白天与晴黄昏的两模式','一条合法配对放错槽','核本次选择、整组视图与有效代','仅单独伴随错误可退可信普通绘制，封印漂移停绘','route_check.rs + evidence/host.log','真实绑定和回读','F1/C03/I2','CPU负控'),
      ('NF1-R7-02a','命令所有者及旧页快照','多帧在途，同槽、跨槽和共享引用','错号取走持有','核终态身份后才取槽，普通与伴随共用','错号、非终态不释放，最后一次正确终态后才能回收','jf1_caps.rs + evidence/faults.csv + evidence/parent_witness.log','命令对象、漏回调和真实回收','F1/C03/C05','CPU修复'),
      ('NF1-R7-02b','统计回执与迟到结果','同号错载荷、回执缺失、失败和撤销','释放与结果采纳混淆','分开终态凭据与读回，命令终态后独立核当前性','失败可退役但不产生统计，重复无效','route_check.rs + evidence/host.log','原生回执和超时恢复','F1/C03/I2','CPU修复'),
      ('NF1-R7-03a','整库及页内夜路','两夜库和动态硬件库，含灯、窗、门洞、玻璃','误把短页程序覆盖普通入口','拒绝整库替换和夜间伴随','原 A 日夜按实选，分视图和逐三角重核','evidence/night.csv + evidence/gate_raw.csv + lighting.csv','独立合规及真实选择','F1/M1/M4/C03','拒收'),
      ('NF1-R7-03b','material 与 zero','三日照库，两夜库，全部页及进程入口','重启旧键或复用门禁例外','前者保留原文，后者无键，二者不进选择表','旧结论无授权，严禁重组、伪改或绕过','evidence/retired.csv + evidence/gate_difference.csv + evidence/boundaries.csv','无批准键','F1/M1','裁停'),
      ('JF1-R7-01a','老城直接光消费','06 区屋面 k0 和鼓座 k61、墙、金属、地砖、玻璃和最终尾部','非有限或非正零会改乘积','三库逐行核原式与所有出口，保留原始导数、采样和光追','仅同一片元同一输入，换光、天气、视图及材质立即重算','evidence/light_sites.csv + evidence/exits.csv + evidence/vis_flow.csv + evidence/vis_witnesses.csv','真实数域、编译数学及全出口同图','F1/M5/Q','暂缓'),
      ('JF1-R7-01b','天气、云影和原日照','低太阳、原风向、纹理和接收面','静态声明不足以证明有效采样','核显式层级和原调用位置，三个坐标修正仅针对 CPU 样例','任何纹理、采样器、子资源、驻留或命令持有未知则保留原计算','evidence/light_helpers.csv + evidence/projection_delta.csv + evidence/bindings.csv','实际上传与跨视图同代','F1/C03/C05','静态及CPU反例')]
    for line in prior+fresh:
        assert len(line)==len(old[0])
        for item in line[6].split(' + '):
            assert (ROOT/item).is_file(),item
    assert len({x[0] for x in prior+fresh})==70
    write(ROOT/'impact.csv',table(' '.join(old[0]),prior+fresh))
    print('PASS 61 frozen impact records, 9 current decisions, all evidence paths and 20 light families.')

def transitions():
    old=(E/'parent_witness.log').read_text().splitlines()
    log=(E/'host.log').read_text().splitlines()
    assert '41 isolated startup cases' in log[-1]
    for txt in (old,log):
        for line in txt:
            if line[64:66]==' /':
                assert digest(Path(line[65:]).read_bytes())==line[:64]
    prior={int(x.split()[1]):x for x in old if x.startswith('R7 ')}
    assert sorted(prior)==[24,25,26,31,32]
    items=rows(ROOT/'history/R7/evidence/generations.csv')
    for r in items:
        assert r['raw'] in log
        if int(r['case']) in (20,21):
            r['first_7_23']='reject revoked' if r['case']=='20' else 'reject outdated'
    write(E/'generations.csv',table(' '.join(items[0]),[tuple(x.values()) for x in items]))
    tests=[]
    for i in range(24,41):
        line,=[t for t in log if t.startswith(f'case {i} PASS ')]
        review='02' if 31<=i<=35 else '03' if i in (36,37) else '01'
        tests.append((i,'NF1-R7-'+review,prior.get(i,'not run'),line,log.index(line)+1,'CPU only'))
    write(E/'faults.csv',table('case review R7_private_driver R8_result R8_log_line scope',tests))
    before=rows(ROOT/'history/R7/evidence/cloud_projection.csv')
    after=rows(E/'cloud_projection.csv')
    delta=[]
    assert len(before)==len(after)==7
    for a,b in zip(before,after):
        x=a.pop('three_noise_coordinates')
        y=b.pop('three_noise_coordinates')
        assert a==b and (x!=y)==(a['case'] in ('day','low','drift'))
        delta.append((a['case'],x,y,x!=y,'fixture only'))
    write(E/'projection_delta.csv',table('case R7 R8 changed scope',delta))
    print('PASS 5 reproduced parent defects/scenarios, 17 additional cases, 3 corrected synthetic coordinate triples.')

def limits():
    from patch import _function
    selection=rows(ROOT/'selection.csv')
    assert len(selection)==120 and all(r['default']=='A' and r['gate']=='offline_only' for r in selection)
    retired=rows(E/'retired.csv')
    assert Counter(r['family'] for r in retired)=={'material':15,'zero':15}
    assert not {r['family'] for r in retired} & {r['family'] for r in selection}
    for r in retired:
        if r['family']=='material':
            assert r['status']=='archive' and digest((ROOT/r['isolated_text']).read_bytes())==r['R6_sha']
        else: assert not r['isolated_text'] and r['status']=='stop'
    group=rows(E/'gate_summary.csv')
    assert len(group)==20
    assert sum(int(r['check_fail']) for r in group)==25 and sum(int(r['apply_fail']) for r in group)==33
    diff=rows(E/'gate_difference.csv')
    assert len(diff)==8 and all(x['apply_minus_check']=='1' for x in diff)
    raw=rows(E/'gate_raw.csv')
    night={(r['family'],r['mode']) for r in raw if r['level']=='FAIL' and r['category']=='进包' and r['library']=='night'}
    assert len(night)==13
    limits=[]
    for r in group:
        name,mode=r['family'],r['mode']
        reason=('retired, both gates blocked' if name in ('material','zero') else
                'strict night review required' if (name,mode) in night else
                'text only, no public path or proof of use')
        limits.append((name,mode,r['check_fail'],r['apply_fail'],reason,'closed','trusted A or reject'))
    write(E/'boundaries.csv',table('family mode historical_check historical_apply reason runtime fallback',limits))
    snapshots=[]
    for lib in ('night','nocturnal','hardware'):
        for family,base in [('F','on'),('page','page/on')]:
            name=base+'/'+lib+'.metal'
            src=(ROOT/name).read_text()
            core='f1_landscape' if family=='F' else 'f1_opaque_core'
            ns='night_scene' if family=='F' else 'f1_page_night'
            body=_function(src,('inline ' if family=='F' else '')+'metal::float4 '+core)
            outer=_function(src,'fragment facade_fsOutput facade_fs')
            night_fn=_function(src,'metal::float3 '+ns)
            original=_function(src,'metal::float3 night_scene')
            assert 'city_ray(' in original
            if family=='page':
                assert 'city_ray(' not in night_fn and night_fn.count('lamp_irradiance(')==2
            assert ' = '+core+'(' in outer
            predicate='at_night()' if lib=='night' else 'at_night(g)'
            assert ' = '+predicate+';' in body
            assert ' = '+ns+'(' in body
            def line(f,anchor):
                return (src[:src.index(f)].count('\n')+f[:f.index(anchor)].count('\n')+1)
            snapshots.append((name,digest(src),line(outer,' = '+core+'('),core,
                  line(body,predicate),predicate,line(body,' = '+ns+'('),ns,
                  night_fn.count('city_ray('),night_fn.count('lamp_irradiance('),'forbid whole-library switch'))
    write(E/'night.csv',table('file sha facade_line callee predicate_line predicate night_line function city_ray_sites lamp_sites action',snapshots))
    print('PASS night call boundaries, 13 carried night failures, 8 writer-only differences, 4 retired groups, 0 runtime candidates.')

def main():
    if not __debug__:raise SystemExit('assertions required')
    refs=frozen(P,PARENT)
    assert len(refs)==265
    for name in ('host.py','caps_check.rs','page/pairs.csv','jf1_patch.py','edits.py','evidence/gate_raw.csv',
                 'evidence/gate_difference.csv','evidence/gate_summary.csv','evidence/retired.csv'):
        assert digest((ROOT/name).read_bytes())==refs[name]
    inventory()
    transitions()
    limits()
    impact()
    patchfile('minimal.patch',['jf1_route.rs','jf1_caps.rs'])
    patchfile('cpu.patch',['route_check.rs','host_check.py','assemble.py','counterexamples.py','handoff.py',
                           'light_audit.py','parent_witness.rs','repro_parent.py'])
    print('PASS replay of minimal and CPU patches against the pinned R7 parent.')

if __name__=='__main__':main()
