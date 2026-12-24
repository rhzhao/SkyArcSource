"""F1 R5. Pinned source handoff, static inventory and CPU evidence only."""
import ast
import csv
import re
from collections import Counter,defaultdict
from itertools import groupby
from assemble import P, ROOT, D, LIBS, KEYS, write, table, digest, patchfile

def records(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))

def text_hash(path):
    return digest(path.read_bytes())

def functions(path):
    src=path.read_text()
    return {t.name:ast.get_source_segment(src,t) for t in ast.parse(src).body if isinstance(t,ast.FunctionDef)}

def index(path,sha):
    assert text_hash(path)==sha
    return {s.split('  ',1)[1]:s[:64] for s in path.read_text().splitlines()}

PARENT=index(P/'manifest.sha256','6830e61ef762cc8eea05e129bd571a03f4fabfad825c5ed2b78c4156456d47af')

def provenance():
    r2dir=D/'reviews/R2/F1'
    r3dir=D/'reviews/R3/F1'
    r2ref=index(r2dir/'input.sha256','d5eb7ebd2b49170f8c9e80f64e75ec150ebcf6fa472c2d98ebddde6e3f8ab669')
    r3ref=index(r3dir/'input.sha256','b0a217e74348e9cbe42fd5f7cda892624cabb732d20bf5e0649ddb4601c40f8f')
    rows=[]
    replay=records(ROOT/'evidence/replay.csv')
    selection=records(ROOT/'selection.csv')
    assert len(replay)==len(selection)==120
    for row,generated in zip(replay,selection):
        rel=generated['path']
        assert text_hash(ROOT/rel)==generated['source_sha']==row['R5_sha']
        assert text_hash(P/rel)==PARENT[rel]==row['R4_sha']
        assert (row['R4_sha']!=row['R5_sha'])==(row['marker_only']=='1')
        assert text_hash(ROOT/generated['selector'])==generated['selector_sha']
    for mode in ('off','split','on'):
        for lib in LIBS:
            rel=mode+'/'+lib+'.metal'
            r2=text_hash(r2dir/'input/F1'/rel)
            r3=text_hash(r3dir/'input/F1'/rel)
            r4,r5=text_hash(P/rel),text_hash(ROOT/rel)
            assert r2==r2ref['F1/'+rel]==text_hash(r3dir/'input/F1/control'/rel)
            assert r3==r3ref['F1/'+rel]
            assert (r2==r5)==(mode!='on') and (r3==r5)==(mode=='off')
            assert (r4==r5)==(mode!='on')
            rows.append((mode,lib,r2,r3,r4,r5,r2==r5,r3==r5,r4==r5))
    write(ROOT/'evidence/lineage.csv',table('mode lib frozen_R2 frozen_R3 frozen_R4 R5 R5_eq_R2 R5_eq_R3 R5_eq_R4',rows))
    ref={**functions(ROOT/'patch.py'),**functions(ROOT/'edits.py')}
    for k in KEYS:
        fs=functions(ROOT/'jf1'/k/'patch.py')
        assert '_'+k in fs and all(ref[n]==v for n,v in fs.items() if n!='transform')
    assert text_hash(ROOT/'jf1_patch.py')==text_hash(ROOT/'jf1/bed/patch.py')
    companions=[]
    for mode in ('split','on'):
        for lib in LIBS[:3]:
            rel='page/companion/'+mode+'/'+lib+'.metal'
            cur=(ROOT/rel).read_text()
            assert PARENT[rel]==text_hash(P/rel)==text_hash(ROOT/rel)
            assert 'f1_at_night(' not in cur
            companions.append((rel,PARENT[rel],digest(cur)))
    write(ROOT/'evidence/companion_replay.csv',table('path frozen_R4 R5',companions))
    print('PASS 120 full sources checked against R4 and R5, 6 byte-identical companions')
    print('PASS 15 historical F rows: FS matches R2 and R4, F differs from R2/R3, R4 marker only')
    print('PASS exact repeated helper source comparison incl bed alias')
    tools=[]
    for name in ('msl219.py','apply219.py'):
        rel='evidence/tools/'+name
        a,b=text_hash(P/rel),text_hash(ROOT/rel)
        assert a==PARENT[rel] and (a==b)==(name=='msl219.py')
        tools.append((name,a,b,a==b))
    write(ROOT/'evidence/tool_sources.csv',table('name R4 R5 identical',tools))
    rows=records(ROOT/'evidence/m1/gates.csv')
    dual=records(ROOT/'evidence/m1/dual.csv')
    assert len(rows)==24 and sum(int(x['failures']) for x in rows)==13
    assert len(dual)==16 and len({r['identical_group'] for r in rows})==12
    results={(r['family'],r['mode']):r for r in dual}
    for r in rows:
        failed=r['failures']=='1'
        assert failed==(r['mode']!='off' and r['family']!='vs_closure' and
                        not (r['family']=='page' and r['mode']=='split'))
        if failed:
            assert r['reasons'].startswith('night ') and '进包前须对 night.metal' in r['reasons']
        if r['mode']!='off':
            q=results.pop((r['family'],r['mode']))
            assert q['local_apply_exit']==q['M1_check_exit']==r['failures']
            assert q['wrote_offline']==str(not failed) and q['warnings']==r['warnings']
    assert not results and len({r['identical_group'] for r in rows if r['failures']=='1'})==8
    print('BLOCK 13/16 active groups (8 distinct) with M1 failures. Both gates agree, no waiver')

def page_totals(tiles,tri):
    out=[]
    for (d,p),group in groupby(tiles,lambda t:(t['district'],int(t['page_0']))):
        page=list(group)
        assert [int(x['tile_0']) for x in page]==list(range(len(page)))
        assert int(page[0]['first'])==0
        assert all(b['first']==a['end'] for a,b in zip(page,page[1:]))
        assert all(0<int(x['end'])-int(x['first']) and
                   (int(x['end'])-int(x['first']))%3==0 for x in page)
        slim=[x for x in page if x['short_PSO']=='1']
        runs=sum(1 for _ in groupby(page,lambda x:x['short_PSO']))
        out.append((d,p,len(page),len(slim),tri(page),tri(slim),1,runs))
    assert len(out)==22 and [r[1] for r in out]==list(range(22))
    assert [sum(r[i] for r in out) for i in range(2,8)]==[455,259,8366240,4021377,22,117]
    write(ROOT/'evidence/page_totals.csv',table('district page_0 tiles short triangles short_triangles all_visible_A_runs all_visible_split_runs',out))
    print('PASS 22 ordered pages, 22 -> 117 all-visible CPU runs, no view occupancy inferred')

def inventory():
    frozen=P/'evidence/inherited'
    copy=('lights.csv','light_sources.csv','face_inventory.csv','fused_seams.csv','near_pairs.csv',
          'tiles.csv','fused_inventory.csv','emissive.csv','fixtures.csv','fixtures.log','parked_instances.csv','parked_lights.csv','b219.csv')
    files=[]
    for name in copy:
        src=frozen/name
        assert text_hash(src)==PARENT[str(src.relative_to(P))]
        target=ROOT/'evidence/inherited'/name
        write(target,src.read_bytes().decode())
        assert text_hash(src)==text_hash(target)
        files.append((name,text_hash(src),str(src)))
    write(ROOT/'evidence/inherited.csv',table('file sha frozen_path',files))
    s=records(frozen/'lights.csv')
    streams=records(frozen/'light_sources.csv')
    assert len(streams)==18
    for name,count in [('lamps',1784),('lights',103)]:
        items=[x for x in s if x['stream']==name]
        assert [int(x['global_0']) for x in items]==list(range(count))
        if name=='lamps':
            assert all(len(set(x['grid_cells_0'].split())) in (4,6,9) for x in items)
    todo=defaultdict(list)
    for x in s:
        todo[x['source'],x['stream']].append(x)
    for row in streams:
        data=todo.pop((row['source'],row['stream']))
        assert [int(x['local_0']) for x in data]==list(range(int(row['count'])))
        assert digest(b''.join(bytes.fromhex(x['raw_le']) for x in data))==row['payload_sha256']
    assert not todo
    gates={x['vertex_0']:x['k'] for x in records(frozen/'fused_seams.csv') if x['box']=='gate'}
    counts=Counter(gates.values())
    assert (len(gates),counts['33.0'],counts['34.0'],counts['35.0'])==(592,4,92,0)
    print('Frozen gate region: 592 distinct IDs, tag 33/34/35 = 4/92/0, mixed shading always A')
    tiles=records(frozen/'tiles.csv')
    eligible=[r for r in tiles if int(r['short_PSO'])]
    assert len(tiles)==455 and len(eligible)==259
    for q in eligible:
        assert set(map(int,q['materials'].split()))<=set([0,33,34,35,*range(38,49),53,61,64,65,66,67])
    tri=lambda rows:sum((int(q['end'])-int(q['first']))//3 for q in rows)
    assert (tri(tiles),tri(eligible))==(8366240,4021377)
    print('Frozen candidate upper counts only: 259/455 tiles, 4021377/8366240 triangles')
    lamp_count=sum(len(x['grid_cells_0'].split()) for x in s)
    assert lamp_count==7935
    page_totals(tiles,tri)
    assert len(records(frozen/'fixtures.csv'))==1110
    models=Counter(r['model'] for r in records(frozen/'parked_lights.csv'))
    fleet=records(frozen/'parked_instances.csv')
    assert len(fleet)==22 and sum(models[x['model']] for x in fleet)==3360
    old=records(frozen/'b219.csv')
    assert len(old)==20 and all(x['a_samples']=='5' for x in old)
    assert [sum(int(x['beyond']) for x in old if x['period']==p and x['arm']==arm)
            for arm in ('FS','F') for p in ('0','1')]==[0,0,205,14]
    assert max(int(x['peak']) for x in old)==5
    print('R4 inherited evidence only: 18 source streams, 1784 lamps,',lamp_count,
          'lamp-cell memberships, 103 beacons, 1110 fixture sites, 22 planes, 3360 placed k4 vertices')
    print('219 historical FS 0/0, F 205/14 outside A, peak 5, no new images')


def boundaries():
    # Count actual callers, not occurrences in declarations or comments.
    from companion import m
    import guard
    counts={}
    callers=[]
    for lib in LIBS:
        a=m.Analysis((ROOT/'off'/(lib+'.metal')).read_text())
        counts[lib]=len(guard.reachable(a)),len(guard.reachable(a,'facade_vs'))
        for fn in ('unpack_survey','place'):
            owners=sorted(name for name,body in a.bodies.items() if any(f==fn for f,_,_ in body.calls))
            assert owners==(['facade_vs','ridge_vs','settlement_vs'] if fn=='unpack_survey'
                            else ['facade_vs','settlement_vs']),owners
            callers.append((lib,fn,len(owners),' '.join(owners)))
    write(ROOT/'evidence/callers.csv',table('library callee count A1_callers',callers))
    risks={
        'F':('加载完整前向函数和原资源','主图及干镜的3.5片元，仍含阴影和玻璃光追','原标签已是常量，外层选择可能已折叠'),
        'page':('加载至多3个伴随源，逐页建表并预检','独立主图，按全部可见模拟为22至117段','不透明命中不足或切换和绘制段增加，任一页不明即撤回'),
        'bed':('三个变体函数与两个跨函数值','遮挡和地面辐照同次调用的同一点','高度与就绪位跨光追延寿，绿穹顶遮挡可能让复用稀少'),
        'wall':('墙体权重及额外守卫','墙体和屋脊精确零权端点','细节可见时分歧，前移权重有融合及舍入风险'),
        'paving':('五个权重及分支','地砖及灰缝的严格零或一端点','非端点收益为空，近水平法线及混合端点待验'),
        'contact':('专用接触路径和循环','路面接触只消费可见度','市场遮阳屏幕盒后判，可能多算OBB距离'),
        'corner':('地高选择函数和额外依赖','格内两个公共角加按对角线选出的第三角','地址选择阻塞读取，边界舍入及缓存命中待验'),
        'vs_closure':('顶点直线路径与保留的资源形参','主图和干湿镜所有紧凑门面顶点','原始常量可能已折叠，七输出原样，未证明插值减少'),
    }
    counts_active={(x['family'],x['mode'],x['lib']):x for x in records(ROOT/'evidence/closures.csv')}
    rows=[]
    for r in records(ROOT/'selection.csv'):
        name,mode,lib=r['family'],r['mode'],r['library']
        if mode=='off':
            fs,vs=counts[lib]
        else:
            x=counts_active[name,mode,lib]
            assert x['sha']==r['source_sha']
            fs,vs=x['fragment_functions'],x['vertex_functions']
        rows.append((name,mode,lib,r['bytes'],fs,vs,*risks[name],'未测','未测','未测','独立撤回至A'))
    assert len(rows)==120
    write(ROOT/'costs.csv',table('family mode lib source_bytes fs_functions vs_functions family_startup_risk family_active_region family_counterexample first_second_cost compiled_registers net_saving fallback',rows))
    print('PASS independent cost ledger, A1 unpack_survey has 3 callers, place has 2 in each library')

def impact():
    old=records(P/'impact.csv')
    assert len(old)==40
    for r in old:
        r['change']=r['change'].replace('-R4-','-R5-')
        if r['change']=='JF1-D07':
            r['evidence']='jf1_caps.rs + evidence/host.log + route_check.rs'
            r['owner']='F1/C03/C05/主线程'
        if r['change']=='JF1-01':
            r['evidence']='page/pairs.csv + jf1_route.rs + evidence/guarded_picked.rs'
            r['pending']='实际PSO、C03回调与C05多页发布均未接线'
    result=[list(r.values()) for r in old]
    result.extend([
        ('NF1-R4-01','启动选库和逐帧主图','六种普通库及三种伴随来源','地图切回和昼夜共同冻结',
         '普通只读A，伴随来源另存，主图只在实际选中且时段允许时请求','场景资源就绪后固化，改库需重启，逐帧不写进程记录',
         'jf1_route.rs + evidence/guarded_picked.rs + evidence/host.log','真实标签和回读、干湿镜、切档、可选库故障','F1/C03/I2'),
        ('NF1-R4-02','紧凑页和接收面','22页有序发布及14项依赖','漏绘或迟到回写',
         '任一页缺失错序跨代撤回整臂，零资格页与隐藏页独立计数','编辑撤销旧快照，原页保留至命令终态，重新核对全部发布',
         'jf1_caps.rs + evidence/page_totals.csv + route_check.rs','真实上传绑定、完整命令回执和并发销毁','F1/C05/C03'),
        ('NF1-R4-03','顶点和片元开销','八套五库的首秒和实际覆盖','寄存器活跃期及尾帧',
         '只保留离线稿，按键分开登记','源码与编译配置或映射改变即废弃旧性能数据',
         'costs.csv + evidence/callers.csv + evidence/closures.csv','AIR、寄存器、溢出、启动及同包收益','F1/M1/M5/主线程'),
        ('NF1-R4-04','时段及顶点入口','五库主函数与六份伴随来源','导数与夜间照明',
         '按闭包和函数位置拒绝漂移，两个本地入口强制夜库门禁','每次换源或改工具重做两种入口对照，未授权不得豁免',
         'evidence/negative_controls.csv + evidence/m1/dual.csv + evidence/night_review.csv','M1公共工具与独立夜库复核','F1/M1/M4'),
        ('NF1-R4-05','版本与归因','30份仅改标记，90份复用，6份伴随复用','同文误认同图',
         '保留八套模板与SSA锚点，指纹逐键核对','改生成器重算发布指纹，编译器和组合切换须另立稿',
         'evidence/replay.csv + evidence/lineage.csv + evidence/companion_replay.csv','新编译源的同图和组合影响','F1/主线程'),
    ])
    lights=records(P/'lighting.csv')
    assert len(lights)==20
    for r in lights:
        r['verification']=r['verification'].replace('R3冻结清单沿用','R4继承原料').replace('R4运行时未验','R5运行时未验')
        assert 'R5运行时未验' in r['verification']
    write(ROOT/'lighting.csv',table(' '.join(lights[0]),[list(r.values()) for r in lights]))
    for row in result:
        assert len(row)==len(old[0])
        for name in row[6].split(' + '):
            assert (ROOT/name).is_file(),name
    write(ROOT/'impact.csv',table(' '.join(old[0]),result))
    print('PASS 45 evidence and action rows including D01-D07 and NF1-R4-01..05, 20 lighting families; runtime pending')

if __name__=='__main__':
    if not __debug__: raise SystemExit('enable assertions')
    provenance()
    inventory()
    boundaries()
    impact()
    patchfile('apply219-local.patch',['evidence/tools/apply219.py'])
    patchfile('host.patch',['host.py','jf1_caps.rs','jf1_route.rs'])
    patchfile('static.patch',['guard.py','verify.py','flow_check.py','companion.py','check_period.py','host_check.py',
                              'caps_check.rs','route_check.rs','vertex_check.py','edits.py','package_check.py',
                              'assemble.py','handoff.py'])
    print('PASS host, local apply and static textual replay against frozen R4')

