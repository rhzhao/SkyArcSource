"""F1 R6. Pinned source handoff, static inventory and CPU evidence only."""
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

PARENT=index(P/'manifest.sha256','16c905a8ede963f37004f1a8e7a684eb5a271e2d77aa2a015c77f03b6022b572')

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
    print('R5 inherited evidence only: 18 source streams, 1784 lamps,',lamp_count,
          'lamp-cell memberships, 103 beacons, 1110 fixture sites, 22 planes, 3360 placed k4 vertices')
    print('219 historical FS 0/0, F 205/14 outside A, peak 5, no new images')



from assemble import NEW, BASE
from pathlib import Path

def provenance():
    src=records(ROOT/'selection.csv')
    assert len(src)==150
    changes=Counter()
    replay=records(ROOT/'evidence/replay.csv')
    assert len(src)==len(replay)
    for x,y in zip(src,replay):
        assert text_hash(ROOT/x['path'])==x['source_sha']==y['R6_sha']
        r=y['R5_reference']
        assert text_hash(P/r)==PARENT[r]==y['R5_sha']
        assert (y['identical']=='1')==(x['source_sha']==y['R5_sha'])
        assert x['selector_sha']==text_hash(ROOT/x['selector'])
        if x['family'] not in NEW:
            assert y['identical']=='1' and x['path']==r and x['revision']=='R5'
        elif y['identical']=='0':
            changes[x['family'],x['mode']]+=1
    assert changes=={('material','on'):3,('zero','split'):3,('zero','on'):3}
    ref={**functions(ROOT/'patch.py'),**functions(ROOT/'edits.py')}
    for key in KEYS+NEW:
        funcs=functions(ROOT/'jf1'/key/'patch.py')
        if key in KEYS:
            assert '_'+key in funcs
        for name,body in funcs.items():
            if name!='transform' and not (key in NEW and name=='_adapt'):
                assert body==ref[name],(key,name)
    assert text_hash(ROOT/'jf1_patch.py')==text_hash(ROOT/'jf1/bed/patch.py')
    for name in ('callers.csv','lineage.csv'):
        rel='evidence/'+name
        assert PARENT[rel]==text_hash(P/rel)==text_hash(ROOT/'history/R5'/rel)
        write(ROOT/rel,(P/rel).read_text())
    for f in (ROOT/'history/R5').rglob('*'):
        if f.is_file():
            assert text_hash(f)==PARENT[str(f.relative_to(ROOT/'history/R5'))]
    pairs=[]
    for x in records(P/'evidence/companion_replay.csv'):
        rel=x['path']
        assert PARENT[rel]==text_hash(P/rel)==text_hash(ROOT/rel)==x['R5']
        pairs.append((rel,x['R5'],text_hash(ROOT/rel)))
    assert len(pairs)==6
    write(ROOT/'evidence/companion_replay.csv',table('path frozen_R5 R6',pairs))
    print('PASS 120 R5 full, 6 companions and selected R5 records verbatim. 30 isolated sources, 9 changes vs matched A or FS')

def material():
    root=ROOT/'evidence/inherited'
    faces=records(root/'face_inventory.csv')
    fused=records(root/'fused_inventory.csv')
    emission=records(root/'emissive.csv')
    tags=(47,49,51,52,53)
    cols=('faces','triangles','gate_count','dome_count')
    def totals(rows):
        return tuple(sum(int(r[c]) for r in rows) for c in cols)
    assert totals(faces)==(4271111,8366240,319345,18401)
    src=sorted({r['source'] for r in faces},key=lambda x:Path(x).name)
    assert len(src)==8
    em=Counter((r['source'],int(r['k'])) for r in emission if r['index_type']=='face' and r['part']=='3.5')
    by_region=[]
    summary=[]
    for k in tags:
        subset=[r for r in faces if int(r['k'])==k]
        for f in src:
            data=[r for r in subset if r['source']==f]
            assert len(data)<=1
            row=data[0] if data else {}
            assert totals(data)[0]==em[(f,k)]
            by_region.append((f,k,*totals(data),em[(f,k)],*(row.get(n,'') for n in
                               ('witness_0','gate_witness_0','dome_witness_0'))))
        vertices=sum(int(r['vertices']) for r in fused if float(r['k'])==k)
        lit=sum(1 for r in emission if r['index_type']=='vertex' and float(r['k'])==k)
        assert all(r['source_part'] in ('3.51','3.52') for r in fused if float(r['k'])==k)
        summary.append((k,*totals(subset),vertices,lit))
    assert summary==[(47,4260,8520,172,20,9336,9336),(49,0,0,0,0,5540,0),
                     (51,0,0,0,0,0,0),(52,480,960,0,0,0,0),(53,0,0,0,0,5792,5792)]
    write(ROOT/'evidence/material_by_region.csv',table('source k faces triangles gate dome emissive_faces witness_0 gate_0 dome_0',by_region))
    write(ROOT/'evidence/material_inventory.csv',table('k faces triangles gate dome excluded_fused_vertices excluded_emissive_vertices',summary))
    print('PASS 8 regions x 5 IDs, 4740/4271111 faces, 20/18401 dome, exclude fused 3.51/3.52')


def costs():
    costs=records(P/'costs.csv')
    assert len(costs)==120
    old={(r['family'],r['mode'],r['lib']):r for r in costs}
    active={(x['key'],x['requested'],x['library']):x for x in records(ROOT/'evidence/active_closures.csv')}
    risks={
        'material':('三项入口条件与五次材料比较。布尔值跨求交存活','主图3.5有直射且五个精确标签。仅显式噪声与云量','低覆盖或原编译已下沉，分歧和寄存器风险'),
        'zero':('额外函数及三个标量，位域七项并核对视图','原求交后双正零和有限近距。仅两项衰减','全阴影组稀少，保留全部光追，比较可能更贵')}
    new=[]
    for row in records(ROOT/'selection.csv'):
        f,mode,lib=[row[k] for k in ('family','mode','library')]
        if f not in NEW:
            assert old[f,mode,lib]['source_bytes']==row['bytes']
            continue
        if row['effective_mode']=='off':
            a=old['F','off',lib]
            fs,vs=a['fs_functions'],a['vs_functions']
            notes=('A原始加载','A原文','无新键')
        else:
            cl=active[f,mode,lib]
            assert cl['sha']==row['source_sha']
            fs,vs=cl['fragment_functions'],cl['vertex_functions']
            notes=risks[f] if mode=='on' else ('保留抽取与完整前向','FS原式' if f=='material' else '同签名的原求交与原衰减','抽取本身可能改变编译')
        new.append((f,mode,lib,row['bytes'],fs,vs,*notes,'未测','未测','未测','整臂A'))
    assert len(new)==30
    write(ROOT/'costs.csv',table(' '.join(costs[0]),[tuple(x.values()) for x in costs]+new))
    root=D/'baseline'
    base=index(root/'218.sha256','82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6')
    verified=[]
    for name in ('pipeline','scene','frame'):
        rel='graphics/src/apple/'+name+'.rs'
        path=root/'src218'/rel
        assert text_hash(path)==base[rel]
        verified.append((str(path),base[rel]))
    write(ROOT/'evidence/loader.csv',table('src218 sha256',verified))
    code=Path(verified[0][0]).read_text()
    scene=Path(verified[1][0]).read_text()
    assert 'd.new_render_pipeline_state(&p)' in code
    start=code.index('fn compile(d:')
    compile_fn=code[start:code.index('\n    }',start)]
    entries=re.findall(r'^            (\w+): (.+),$',compile_fn,re.M)
    assert len(entries)==34 and len(dict(entries))==34 and compile_fn.count('new_library_with_source')==2
    assert [k for k,v in entries if 'rt.then' in v]==['solar']
    assert dict(entries)['facade']=='pipe("facade_vs", "facade_fs")?'
    assert 'make(d, &shader, "settlement_vs", "land_fs", false)' in code
    baseline=('apple','hardware','nocturnal','night','daylight','clear_dusk')
    calls=('new(d, false)','new(d, true)','nocturnal(d)','night_town(d)','daylight(d)','clear_dusk(d)')
    preconditions=('raster','trace','rt and mobile','nocturnal failed','rt','daylight ready')
    start=scene.index('let raster = Programs::new(d, false)')
    order=[scene.index('Programs::'+x,start) for x in calls]
    assert order==sorted(order)
    # Source-level calls on each successful path, not simultaneously live library counts.
    post=(BASE/'post.metal').stat().st_size
    cold=[]
    for name,call,condition,offset in zip(baseline,calls,preconditions,order):
        size=(BASE/(name+'.metal')).stat().st_size
        fallback=name=='night'
        fields=(name,scene[:offset].count('\n')+1,call,condition,size,0 if fallback else post,
                1 if fallback else 2,1 if fallback else len(entries)-int(name=='apple'))
        deltas=[]
        for family in NEW:
            for mode in ('split','on'):
                deltas.append((ROOT/'jf1'/family/mode/(name+'.metal')).stat().st_size-size if name!='apple' else 0)
        cold.append((*fields,*deltas,'未测','未测','未测','未测'))
    write(ROOT/'evidence/cold_start.csv',table('lib scene_line constructor conditional A_bytes post_bytes library_calls_if_success make_calls_if_success material_split_delta_B material_on_delta_B zero_split_delta_B zero_on_delta_B compile_ms first_display_ms peak_resident_B final_drain_ms',cold))
    print('PASS 150 costs, 6 loader attempts by condition, successful RT Programs has 34 make calls including post. All actual costs unmeasured.')

def coverage():
    rows=[]
    for quality in ('balanced','native'):
        for period in ('clear_dusk','daylight'):
            for idx in range(258,288):
                rows.append((quality,period,idx,60+idx,str(idx)+'/30',*(['NA']*11)))
    write(ROOT/'evidence/coverage_pending.csv',table('quality period formal_index0 stages_index0 nominal_s actual_library primary_fragments tag47 tag49 tag51 tag52 tag53 terminal_cuts town_products zero_gate_pass zero_gate_full_SIMD',rows))
    print('PENDING 120 pose slots, no actual counts, no performance data')



def backface():
    out=[]
    for lib in LIBS[:3]:
        text=(ROOT/'off'/(lib+'.metal')).read_text()
        clauses=['float visibility_2 = _e9 ? 0.0 : sunlit;',
                 'float _e13 = sat(n_3.y);',
                 'float skyVis = visibility_2 * (jet + penumbra);',
                 'ambient = _e253 * (1.0 - ((0.26 * (1.0 - _e241)) * (0.46 + (0.54 * _e13))));',
                 'ground_radiance(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0, 1.0, g, height_tex)',
                 'land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex)']
        line=[]
        for c in clauses:
            assert text.count(c)==1,(lib,c)
            line.append(text[:text.index(c)].count('\n')+1)
        assert line==sorted(line)
        # A counterexample at one ambient multiplier, not a simulated pixel.
        for sunlit in (.06,1.):
            gain=1.-.26*(1.-sunlit)*.46
            assert abs(gain-(.887576 if sunlit<1 else 1.))<1e-12
            out.append((lib,'38..45 or 64',line[-1],line[3],0,0,1,0,sunlit,gain,'deny'))
    write(ROOT/'evidence/backface.csv',table('lib wall_line_material wall_line ambient_line incidence normal_y jet penumbra sunlit ambient_multiplier backface_shortcut',out))
    print('PASS back-facing wall counterexample at skyVis ambient term, 3 libraries')

def boundaries():
    dual=records(ROOT/'evidence/m1/dual.csv')
    assert len(dual)==20 and sum(x['M1_check_exit']=='1' for x in dual)==17
    assert all(x['M1_check_exit']==x['local_apply_exit'] for x in dual)
    assert all(x['wrote_offline']=='False' and x['local_apply_exit']=='1' for x in dual if x['family'] in NEW)
    assert len(records(ROOT/'evidence/m1/identity_rejections.csv'))==8
    tools=[]
    for rel in ('evidence/tools/msl219.py','evidence/tools/apply219.py','host.py','jf1_caps.rs','jf1_route.rs',
                'route_check.rs','caps_check.rs','guard.py','check_period.py','check_keys.py','verify.py','vertex_check.py'):
        assert text_hash(ROOT/rel)==PARENT[rel]
        tools.append((rel,PARENT[rel],text_hash(ROOT/rel)))
    write(ROOT/'evidence/tool_sources.csv',table('path R5 R6',tools))
    print('PASS strict admission remains blocked for 17 of 20 groups, all four new groups refused')

def impact():
    base=records(P/'impact.csv')
    assert len(base)==45 and base[-1]['change']=='NF1-R4-05'
    base[-1]['evidence']=base[-1]['evidence'].replace('evidence/replay.csv','history/R5/evidence/replay.csv')
    extra=[
        ('JF1-R4-01a','主图3.5五种精确标签','47与52共4740面，49/51/53仍保留','分类不早退，隐式比较和命中不变','只略过非返回依赖的显式噪声和云量','每帧按当前插值、法线、视图、阳光重判，编辑使所有引用和接收体失效','evidence/material_inventory.csv + evidence/material_by_region.csv + evidence/traces.csv','实际像素覆盖、边界、发射、负收益','F1/M5/Q'),
        ('JF1-R4-01b','干湿镜、混合页、夜路、远近过渡','主图以外及非目标分支','保留足迹、翻面、光追、低频细节和雾','禁用整段前置返回，镜面用本视图输入','水线、投影、材质、太阳和遮挡变时同帧更新，无外部缓存','evidence/effects.csv + evidence/active_closures.csv','镜面差异、AIR 和同图','F1/M1/Q'),
        ('JF1-R4-02','首秒与退出','218场景加载器，普通A管线','同步库和管线调用按成功路径分列','暂缓异步切入，默认A','只有实选、编译回执、世界及全资源同代且上传清空才可另行评估','evidence/loader.csv + evidence/cold_start.csv + evidence/host.log','加载、首显、峰值、切换、排空时间全部缺测','C03/C05/I2/主线程'),
        ('JF1-R4-03a','主图城市阴影乘积','双正零及有限近距','保留本次查询和重试，限定正有限因子','只改求交后的两项衰减，任一不符沿原式','按当帧飞机树影、街区及AS重算，不缓存命中或遮挡','evidence/zero_edges.csv + evidence/mutations.csv + jf1/zero/delta.diff','零占比、整组命中、快算和净收益','F1/M1/M5'),
        ('JF1-R4-03b','背光墙体、穹顶和玻璃','38至45及64、54至60、32及37及63','即使入射为零环境项可变','不设背光白名单','保留各面各视图原始法线、扰动、高光与局部遮挡依赖','evidence/backface.csv + off/daylight.metal','不接受几何法线推定的漏光风险','F1/Q'),
        ('F1-R6-门禁','两套新键的日昏三库和两夜库','四个激活组合','两夜库逐字A，严格特化不通过','拒绝接线，回退整组A','换源或工具需独立重审，不复用旧时段或旧包许可','evidence/m1/dual.csv + evidence/m1/identity_rejections.csv + evidence/tool_sources.csv','夜库、同图和发布未授权','F1/M1/M4/主线程')]
    fields=' '.join(base[0])
    out=[tuple(x.values()) for x in base]+extra
    lighting=(P/'lighting.csv').read_text().replace('R5运行时未验','R6运行时未验')
    write(ROOT/'lighting.csv',lighting)
    assert len(records(ROOT/'lighting.csv'))==20
    for row in out:
        assert len(row)==len(base[0])
        for name in row[6].split(' + '):
            assert (ROOT/name).is_file(),name
    write(ROOT/'impact.csv',table(fields,out))
    print('PASS',len(out),'impact and invalidation rows, 20 light families')

def main():
    if not __debug__:
        raise SystemExit('enable assertions')
    provenance()
    inventory()
    material()
    costs()
    coverage()
    backface()
    boundaries()
    impact()
    patchfile('static.patch',['assemble.py','host_check.py','package_check.py','proof6.py','replay_readonly.py','handoff.py'])
    print('PASS static.patch replayed in memory. No host integration.')

if __name__=='__main__':
    main()

