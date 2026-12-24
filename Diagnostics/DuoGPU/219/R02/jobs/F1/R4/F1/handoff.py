"""Inventory and per-source handoff. Reads only frozen R2/R3 and this packet."""
import ast
from collections import Counter,defaultdict
from patch import _function
import csv
from pathlib import Path
from assemble import P,ROOT,BASE,D,LIBS,KEYS,packages,write,table,digest,patchfile

def records(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))

def text_hash(path):
    return digest(path.read_bytes())

def functions(path):
    src=path.read_text()
    return {t.name:ast.get_source_segment(src,t) for t in ast.parse(src).body if isinstance(t,ast.FunctionDef)}

def provenance():
    old=D/'reviews/R2/F1'
    m=old/'input.sha256'
    assert text_hash(m)=='d5eb7ebd2b49170f8c9e80f64e75ec150ebcf6fa472c2d98ebddde6e3f8ab669'
    manifest={r.split('  ',1)[1]:r[:64] for r in m.read_text().splitlines()}
    rows=[]
    for mode in ('off','split','on'):
        for lib in LIBS:
            rel=mode+'/'+lib+'.metal'
            r2=text_hash(old/'input/F1'/rel)
            assert r2==manifest['F1/'+rel]==text_hash(P/'control'/rel)
            r3,r4=text_hash(P/rel),text_hash(ROOT/rel)
            assert (r2==r4)==(mode!='on') and (r3==r4)==(mode=='off')
            rows.append((mode,lib,r2,r3,r4,r2==r4,r3==r4))
    write(ROOT/'evidence/lineage.csv',table('mode lib frozen_R2 frozen_R3 R4 R4_eq_R2 R4_eq_R3',rows))
    ref={**functions(ROOT/'patch.py'),**functions(ROOT/'edits.py')}
    for k in KEYS:
        fs=functions(ROOT/'jf1'/k/'patch.py')
        assert '_'+k in fs and all(ref[n]==v for n,v in fs.items() if n!='transform')
    assert text_hash(ROOT/'jf1_patch.py')==text_hash(ROOT/'jf1/bed/patch.py')
    companions=[]
    for mode in ('split','on'):
        for lib in LIBS[:3]:
            rel='page/companion/'+mode+'/'+lib+'.metal'
            prev=(P/rel).read_text()
            cur=(ROOT/rel).read_text()
            removed=int(mode=='on')
            assert prev.count('bool f1_at_night(')==removed
            result=prev
            if removed:
                result=prev.replace(_function(prev,'bool f1_at_night')+'\n\n','').replace('f1_at_night(g)','at_night(g)')
            assert result==cur and 'f1_at_night(' not in cur
            companions.append((rel,digest(prev),digest(cur),removed))
    write(ROOT/'evidence/companion_restore.csv',table('path R3_sha R4_sha removed_wrapper',companions))
    print('PASS 6 companion sources vs R3, 3 runtime predicate removals in on, 3 identical split')
    print('PASS R2 frozen 15/15 vs R3 controls, R4 FS 5/5 matches R2, R4 F 0/5 matches R2')
    print('PASS exact repeated helper source comparison incl bed alias')
    for name in ('msl219.py','apply219.py'):
        assert text_hash(ROOT/'evidence/tools'/name)==text_hash(P/'evidence/m1-release/tools'/name)
    rows=records(ROOT/'evidence/m1/gates.csv')
    assert len(rows)==24 and sum(int(x['failures']) for x in rows)==13
    for r in rows:
        failed=r['failures']=='1'
        assert failed==(r['mode']!='off' and r['family']!='vs_closure' and
                        not (r['family']=='page' and r['mode']=='split'))
        if failed:
            assert r['reasons'].startswith('night ') and '进包前须对 night.metal' in r['reasons']
    print('UNRESOLVED 13 family/mode rows with M1 package failures retained; no waiver')

def inventory():
    frozen=P/'evidence'
    copy=('lights.csv','light_sources.csv','face_inventory.csv','fused_seams.csv','near_pairs.csv',
          'tiles.csv','fused_inventory.csv','emissive.csv','fixtures.csv','fixtures.log','parked_instances.csv','parked_lights.csv','b219.csv')
    files=[]
    for name in copy:
        src=frozen/name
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
    assert len(records(frozen/'fixtures.csv'))==1110
    models=Counter(r['model'] for r in records(frozen/'parked_lights.csv'))
    fleet=records(frozen/'parked_instances.csv')
    assert len(fleet)==22 and sum(models[x['model']] for x in fleet)==3360
    old=records(frozen/'b219.csv')
    assert len(old)==20 and all(x['a_samples']=='5' for x in old)
    assert [sum(int(x['beyond']) for x in old if x['period']==p and x['arm']==arm)
            for arm in ('FS','F') for p in ('0','1')]==[0,0,205,14]
    assert max(int(x['peak']) for x in old)==5
    print('Frozen R3 evidence only: 18 source streams, 1784 lamps,',lamp_count,
          'lamp-cell memberships, 103 beacons, 1110 fixture sites, 22 planes, 3360 placed k4 vertices')
    print('219 historical FS 0/0, F 205/14 outside A, peak 5, no new images')

def impact():
    old=records(P/'impact.csv')
    assert len(old)==36
    inherit={p.name for p in (ROOT/'evidence/inherited').iterdir()}
    replace={
        'final-period.log':'evidence/period.log','m1-release/callpaths.csv':'evidence/closures.csv',
        'm1-release/closure.json':'evidence/closures.csv','host.diff':'host.py',
        'final-host.log':'evidence/host.log','final-keys.log':'evidence/keys.log',
        'evidence/m1-release/msl.log':'evidence/m1/gates.csv','hooks.md':'jf1_caps.rs',
    }
    result=[]
    for r in old:
        r['change']=r['change'].replace('-R3-','-R4-')
        refs=[]
        for src in r['evidence'].split(' + '):
            refs.append('evidence/inherited/'+src if src in inherit else replace.get(src,src))
        r['evidence']=' + '.join(refs)
        r['action']=r['action'].replace('保留运行期昼夜和原灯光','保留原库常量或动态昼夜与原灯光')
        if r['change']=='JF1-D06':
            r['evidence']='evidence/vertex_inputs.csv + evidence/host.log'
        if r['change']=='JF1-D07':
            r['evidence']='jf1_caps.rs + evidence/host.log + evidence/guarded_picked.rs'
        result.append(list(r.values()))
    for row in [
        ('VS-01','紧凑门面顶点','24 B 第0流及各页全部3.5面','坐标法线材质纹理与遮蔽',
         '保留有符号解包和7个输出字段','原始顶点索引材质布局变更时整页撤回',
         'evidence/vertex.csv + evidence/vertex.log','MSL编译及寄存器与插值','F1/M1'),
        ('VS-02','主图及干湿镜','每视图独立 Globals 与裁切','水线及低太阳照明',
         '每次使用本通道的vp与眼位和原点','几何可按版本复用，投影与可见性随镜位重算',
         'evidence/vertex_inputs.csv + evidence/vertex.log','飞行和镜面水线逐像素','F1/C03/Q'),
        ('VS-03','地形及深度','地形山脊、树、海、非3.5与深度管线','原来的阴影接收者',
         '只改facade_vs，保留原place和全部片元','地高、太阳、树姿与接收面变更重算依赖',
         'evidence/vertex.csv + evidence/m1/vs_closure-on.json','静态采样差和AIR待审','F1/M1/M5'),
        ('JF1-01','停用专用PSO','3库×2模式及各页来源','错误入选将漏反射或昼夜照明',
         '没有发布、封印或回调时禁止接线并撤回整臂','只在同一提交中按页和世界凭据核对',
         'page/pairs.csv + jf1_route.rs + evidence/host.log','C03和C05未实现该接线','F1/C03/C05'),
    ]:
        result.append(row)
    lights=records(P/'lighting.csv')
    assert len(lights)==20
    for r in lights:
        r['verification']='R3冻结清单沿用，'+r['verification']+'。R4运行时未验'
    write(ROOT/'lighting.csv',table(' '.join(lights[0])+' owner',[list(r.values())+['F1/C03/Q'] for r in lights]))
    for row in result:
        for name in row[6].split(' + '):
            assert (ROOT/name).is_file(),name
    write(ROOT/'impact.csv',table(' '.join(old[0]),result))
    print('PASS 40 reference and action rows incl D01-D07, 20 lighting families; runtime pending')

if __name__=='__main__':
    if not __debug__: raise SystemExit('enable assertions')
    provenance()
    inventory()
    impact()
    patchfile('page/minimal.patch',['page_patch.py'])
    patchfile('host.patch',['host.py','jf1_caps.rs','jf1_route.rs'])
    patchfile('static.patch',['guard.py','verify.py','flow_check.py','companion.py','check_period.py','host_check.py',
                              'caps_check.rs','route_check.rs','vertex_check.py','edits.py','package_check.py',
                              'assemble.py','handoff.py'])
    print('PASS host/page/static textual replay against frozen R3')
