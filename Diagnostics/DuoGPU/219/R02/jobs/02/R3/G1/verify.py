"""CPU-only acceptance. No app creation, GPU, device, timing or workspace writes."""
from pathlib import Path
from collections import Counter
import io
import json
import os
import re
import runpy
import struct
import subprocess
import sys
import zlib
from unittest.mock import patch as mock

import patch
import copy
from gc3_sources import IMAGES,SUN_BITS
import host_hooks
import decode

D = patch.D
HERE = Path(__file__).resolve().parent


def require(test, reason):
    if not test:
        raise AssertionError(reason)


def rejects(fn, *a):
    try:
        fn(*a)
    except ValueError:
        return
    raise AssertionError(f'{fn.__name__} accepted invalid data')


def check_metal():
    sys.path.insert(0, str(D/'jobs/MSL/R3/M1'))
    import apply219
    manifest = json.loads((HERE/'fingerprints.json').read_text())
    for mode in ('split','on'):
        bases, targets, notes = apply219.build(patch.transform,D/'baseline/A1',mode,('reflectedHit',))
        fails=[n for n in notes if n['level']=='FAIL']
        require(not fails, str(fails[:5]))
        warnings = Counter(n['cat'] for n in notes if n['level']=='WARN')
        print(f'M1 {mode}: FAIL=0, WARN={dict(warnings)}, reflectedHit explicitly reviewed')
        for i,name in enumerate(patch.LIBS,1):
            a,b = bases[name], targets[name]
            require(patch.sha256(b.encode()).hexdigest()==manifest[str(i)][mode],name+' digest')
            require(re.findall(r'\[\[.*?\]\]',a)==re.findall(r'\[\[.*?\]\]',b),'resource/output attributes changed')
            require(a.count('g.direction')==1 and a.index('g.direction')>a.index('fragment glass_fsOutput glass_fs('),
                    'replay marker overlaps an original opaque reader')
            # Remove only added, thread-local observations. The physical RT
            # body must then match the baseline byte for byte, including ties.
            def reflected(s):
                p = s.index('__attribute__((noinline)) metal::float2 reflectedHit(')
                return s[p:s.index('\n}',p)]
            stripped = '\n'.join(l for l in reflected(b).splitlines() if 'gp.' not in l and 'GP219& gp' not in l)
            require(stripped==reflected(a),'changed intersection kernel')
            for fn in patch.CHAIN:
                require(b.count('= '+fn+'(')==b.count('= '+fn+'(gp, ')+b.count('= '+fn+'(gpUnused, '),fn)
            require(b.count('GP219 gpUnused = {};')==3, 'missing isolated ignored call')
            require(b.count('gp219_pack(gp, g.direction.w,')==sum(a.count('return '+n+'Output { ') for n in patch.FRAG.values()), 'unlabelled opaque return')
            for n in patch.FRAG.values():
                f = b.split('fragment '+n+'Output '+n+'(',1)[1].split('\n}',1)[0]
                require('constant Globals& g' in f and f.count('GP219 gp = {};')==1,n)
            if mode=='on':
                for mark in ('gp.bits |= 1u << 11u;', 'gp.bits |= 1u << 12u;', 'gp.bits |= 1u << 13u;',
                             'gp.bits |= 1u << 14u;', 'gp.winner = 3u;', 'gp.weight = _e41.weight *',
                             'gp.weight = _e38.weight *','gp.weight = coverage;'):
                    require(b.count(mark)==1,mark)
            rejects(patch.transform,a+' ',mode)
            rejects(patch.transform,b,mode)
    for lib in ('apple','post'):
        a=(D/'baseline/A1'/f'{lib}.metal').read_text()
        for mode in ('off','on','split'):
            require(patch.transform(a,mode)==a,'apple/post drift')
            rejects(patch.transform,a+' ',mode)
            rejects(patch.transform,'GARBAGE',mode)
        require(patch.transform(a,'off')==a,'off changed frozen raster/post')
    print('five GP libraries match frozen fingerprints; exact 218 kernel after stripping observations')


def check_hosts():
    def tool(name):
        return runpy.run_path(str(D/'jobs'/name/'patch.py'))
    i1,i2,v1,v3,c3=(tool(k) for k in ('01/R3/I1','01/R3/I2','05/R3/V1','05/R3/V3','01/R3/C03'))
    base=D/'baseline/src218/graphics/src/apple'
    f={n:(base/n).read_text() for n,_,_ in patch.host_edits()}
    f['trial.rs']=i2['trial'](f['trial.rs'])
    f['geometry.rs'], f['scene.rs']=v1['transform']((base/'geometry.rs').read_text(),f['scene.rs'])
    f['render.rs']=i2['render'](f['render.rs'])
    for n in ('mod.rs','render.rs'):
        f[n]=i1['hooks_source'](n,f[n],False)
    for rel,old,new in c3['_edits']():
        n=Path(rel).name
        if n in f:
            f[n]=patch.one(f[n],old,new)
    def third(files):
        hooks=v3['hooks'](files['mod.rs'],files['scene.rs'],files['render.rs'])
        hooks['v219.rs'],hooks['scene.rs']=v3['tap']((D/'jobs/05/R3/V1/v219.rs').read_text(),hooks['scene.rs'])
        hooks['pipeline.rs']=v3['pipeline'](files['pipeline.rs'])
        hooks['geometry.rs']=v3['draw_tap'](files['geometry.rs'])
        return {**files,**hooks}
    a=patch.host_sources(f)
    b=third(a)
    pair=third(patch.host_sources(f,g3=True,gc3=True))
    require(pair['gp219.rs'].count('struct G3Observation {')==21,'expected 20 GC3 shaders')
    require('const VARIANT: &str = "GC3";' in pair['gp219.rs'],'wrong variant')
    for flag,bad in ((False,True),(True,False),(True,'GC3'),('GC3',True)):
        rejects(patch.host_sources,f,flag,bad)
    rejects(patch.host_sources,dict(f,**{'trace.rs':f['trace.rs']+' g2_generation'}),True,True)
    require('g3_glass_ray(' not in pair['gp219.rs'],'earlier candidate in GC3')
    picker=pair['gp219.rs'].split('pub(super) fn pick(')[1].split('pub(super) fn crc')[0]
    require('lib_sha(' not in picker and 'item.0 == plane' in picker and
            'item.1 == lib as u8' in picker,'GP plane must survive a second Programs::new')
    require(b['trace.rs'].count('gp219_pages: Vec::new()')==3,'incomplete TraceBuilder constructors')
    require('gp219_install();' in b['render.rs'] and 'Renderer.pending.try_recv' in b['scene.rs']
            and 'gp219_binding' in b['trace.rs'] and 'gp219_catalog' in b['inputs.rs']
            and 'digest' in b['geometry.rs'] and 'shadow_binding.set' in b['scene.rs']
            and b['scene.rs'].count('gp.mirror_reader(')==2,'missing source tap')
    require('const VARIANT: &str = "D";' in b['gp219.rs'],'default not off')
    require('super::gp219::pick(lib, lab::pick(lib, a))' in pair['pipeline.rs'], 'G3 selection')
    require('const EXTRA: &[Plane] = &[];' in b['gp219.rs'],'unexpected G3 source')
    for key in ('trial.rs','mod.rs','scene.rs','render.rs','geometry.rs','trace.rs','v219.rs'):
        require(b[key] == pair[key], 'host drift '+key)
    require('warmup/route218.csv' in a['trial.rs'] and
            'std::iter::once(row).enumerate()' in a['trial.rs'], 'cold route mismatch')
    for file,source in (('normal',a),('paired',pair)):
        require('night_pair219(d)' in source['scene.rs'] and
                'self.gp219_night.as_ref()' in source['scene.rs'] and
                'let raw = if super::gp219::active()' in source['pipeline.rs'],'night replay '+file)
    print('GC3 four planes, D, G2 isolation, repeated selection and source anchors checked')
    for key in ('pipeline.rs','gp219.rs'):
        subprocess.run([os.environ.get('FMT','rustfmt'),'--edition','2021','--config',
                        'skip_children=true','--emit','stdout'],input=pair[key].encode(),
                       stdout=subprocess.DEVNULL, check=True)
    rejects(patch.host_sources,a)
    rejects(patch.apply,D/'baseline/src218')
    for name,text in b.items():
        fmt=os.environ.get('FMT','rustfmt')
        cmd = [fmt,'--edition','2021','--config','skip_children=true','--emit','stdout']
        subprocess.run(cmd,input=text.encode(),stdout=subprocess.DEVNULL,check=True)
        print('Rust parse',name,patch.sha256(text.encode()).hexdigest()[:16])
    s=b['scene.rs']
    require(s.index('GP219 opaque')<s.index('let e = pass("Survey and flight"'), 'replay ordering')
    require('gp.confirm(cmd, self.gp219_snapshot(' in s and 'gp.requested.get() && measured' in s,'missing capture gate')
    require('GP219 requires an RT photo trial' in b['trial.rs'] and
            'matches!(mode, "photos" | "nora-photos")' in b['trial.rs'], 'unsafe modes')
    require('targets.verified.take()' in ''.join(b['gp219.rs'].split()) and 'MTLCommandBufferStatus::Completed' in b['gp219.rs'], 'unsafe read')
    for k,vs in patch.PSO.items():
        require(b['pipeline.rs'].count(f'"{vs}", "{patch.FRAG[k]}"') >= 2, 'PSO pair '+k)
    nora=(D/'jobs/01/R3/I2/duo-nora.py').read_text()
    flight=i2['flight']((D/'baseline/src218/platform/Apple/duo-flight.py').read_text())
    v3host=runpy.run_path(str(D/'jobs/05/R3/V3/host_hooks.py'))['forward']
    for order in ((host_hooks.forward,v3host),(v3host,host_hooks.forward)):
        left,right=nora,flight
        for fn in order: left,right=fn(left,right)
        compile(left,'nora','exec')
        compile(right,'flight','exec')
        rejects(host_hooks.forward,left,right)
    print('I2/I1/V1/C03, GP then V3: anchors, host composition, timing exclusion, duplicate rejection OK')


def word(code,*flags,win=0,n=0,weight=0.):
    bits=0xd0000000|code|(win<<19)|(n<<24)
    for flag in flags:
        bits |= 1<<flag
    return struct.pack('<If',bits,weight)


def payload(raw):
    return raw + struct.pack('<I',zlib.crc32(raw))


def check_decode():
    # Branch fixtures only. Never use these values as measured coverage.
    tracing=(10,11,12,13,15,16)
    cases=[
        word(32,9,*tracing,14,17,n=2,win=3,weight=.75),
        word(37,9,*tracing,17,n=15,win=2,weight=.125),
        word(63,9,10,11,18,win=1,weight=.25),
        word(1,8,9,22,10,11,12,13,n=1), # first hit failed material
        word(2,8,9,22,10,11,12,13,15,n=1), # valid but at limit
        word(3,8,22),word(4,8,21,22),word(5,8,9,22),word(49,8),
        word(7,8,*tracing,win=2,weight=.375),word(31,8),word(118,10,17,win=3),
        word(119,8,10),word(120,8),word(59,9),word(100),word(108,9),word(0),
        word(7,23,*tracing,win=2,weight=.5),word(32,23),
    ]
    c=decode.summarize(io.BytesIO(payload(b''.join(cases))),5,4)
    r={(x['group'],x['code']):x for x in decode.rows(c)}
    curtain=r['curtain','all']
    require([curtain[k] for k in ('visible','emitted','city_first_hit','rechecked','changed_id',
                                 'city_displaced','rechecks_ge_15','winner_terrain','winner_aircraft',
                                 'winner_city','weight_sum')]==[4,3,2,2,1,1,1,1,1,1,1.125],str(curtain))
    require(r['window_wall','all']['nested_sky']==3 and r['window_wall','all']['emitted']==2,'window')
    require(c[7]['weight_sum']==.875 and c[49]['sky_only_49']==1 and c[118]['zero_on_ray']==1,'water')
    for raw in (b'',bytes(8),word(32,9,10),word(37,9,10,11,12),word(7,8,weight=.5),
                word(49,8,10,11),word(32,9,10,11,17,win=3,weight=float('nan')),
                word(32,9,10,11,17,win=3,weight=1.5),word(0)+b'x'):
        rejects(decode.summarize,io.BytesIO(payload(raw)),1,1)
    other=decode.summarize(io.BytesIO(payload(word(100,23)+word(108,23)+word(121)+word(122))),2,2)
    require(other[100]['night_path']==other[108]['night_path']==1,'night receivers')
    for x in decode.rows(other):
        if x['code'] in (121,122):
            require(x['visible']==1 and x['emitted']=='','excluded ray counts')
    print('decoder: 24 synthetic lanes, exact weight, non-emission, first/valid/accepted differences, 9 invalid payloads OK')


def add_sources(stamp):
    t=stamp['trace']
    t.update(vehicle_triangles=5,proxy=stamp['aircraft'][2],indexed=False,
             pages=[[False,stamp['city'][0]],[True,stamp['land']]])
    image=[]
    for i,name,dim,fmt,stride in IMAGES:
        crc={1:3,4:4}.get(i,17)
        image.append([i,[name,dim,fmt,stride,dim[0]*dim[1]*stride,crc]])
    tex=dict(images=image,samplers=[[0,True],[1,False]],grid=[16,5])
    direct=stamp['period']<2
    ray=dict(generation=1,sizes20=[16,160,368],scene2=10,colors3=160,relief5=6,
             vehicle6=5,paint7=368,vehicle_input=[4,5])
    attachments=[[i,16,16,70,i==6 or (direct and i in (5,9))] for i in (5,6,7,9,10)]
    main=dict(globals=stamp['globals'],static=tex,attachments=attachments,ray=ray)
    marker=list(stamp['globals'])
    marker[119]=0x435b0000
    events=dict(main=main,probe=dict(main,globals=marker),mirror=dict(main,globals=stamp['mirror']['globals']),
                mirror_readers=2,shadow_ray=ray if direct else None)
    assets=dict(block_count=1,water=[1,6,7],cars=[[40,2,12,4]],lights=48,trees=44,
                sun_channels=[list(SUN_BITS[i][:3]) for i in (2,0,1)])
    page=[240,1,12,2,2,0]
    events['producers']=[dict(slot=x,globals=stamp['globals'],static=tex) for x in ([6,9] if direct else [6])]
    draw=dict(fine=[[0,[4,5,6],page,6]],water=[[0,6]],grid_bytes=24)
    events['draws']=[draw,copy.deepcopy(draw)]
    packed=dict(city=[page],aircraft=[page]*5,land=page,active=[[0,page]])
    obj=dict(trace=t,world=stamp['world'],city=[[stamp['city'][0],page]],land=[stamp['land'],page],
             aircraft=[[r,page] for r in stamp['aircraft']],assets=assets,
             images=dict(textures=[r for _,r in image],blocks=tex['grid']))
    stamp['sources']=dict(assets,packed=packed,bindings=events,
                         installed=dict(site='Renderer.pending.try_recv',serial=2,objects=copy.deepcopy(obj),
                                        content='e'*16,resources='abcdef0123456789'))


def sample_meta(plane='D',period=1,quality=1,lib=3,cold=False,mixed=False,variant='GC3'):
    nora=not cold
    serial=550 if nora else 1
    shot=4 if nora else 14*period+7
    t='16.30000' if nora else '0.00000'
    run='fixture-'+plane
    root=HERE/'tmp'/run/'data'
    entry=root/'GP-East'/'frame-0550.gp219' if nora else root/'warmup'/f'{shot:02}.gp219'
    w,h=decode.SIZES[quality]
    sha=decode.hash_for(plane,lib,variant)
    resources='abcdef0123456789'
    line=f'GP219v1 {w} {h} {serial} {shot} {period} {t} {lib} {sha} {resources} {int(nora)} {int(cold)} {run}\n'.encode()
    m=decode.parse_header(line,plane,variant)
    row=dict(id=str(shot),period=str(period),t=t,status='4',rt='1',interrupted='0',low_power='0',
             mist_test='0',full_mirror='0',weather='0',quality=str(quality),w=str(w),h=str(h),
             out_w='2853',out_h='2007',fx=str(int(quality==1)),streaming='0',skips='0',scene='fixture')
    row.update({k:'0' for k in ('x','y','z','speed','mach','bank','yaw','pitch')})
    arm=dict(serial=str(serial),arm='GP',requested='GP',actual='GP',library_origin='GP',
             library=str(lib),library_sha256=sha,resources=resources,planar='1',uploads='0',charged='0',hidden_sea='0')
    tele=dict(serial=str(serial),id='04',t=t,aircraft='Arc07',shot='0',cx='0',cy='0',cz='0',
              planar='1',gear='0',throttle='0',uploads='0',charged_bytes='0')
    folder=root if nora else root/'warmup'
    tables={folder/'flight.csv':[row]*(690 if nora else 1),folder/'route218.csv':[arm]*(690 if nora else 1),
            root/'nora.csv':[tele]*690}
    if cold:
        tables[root/'route218.csv']=[{**arm, 'library':'5','planar':'0'}]
    else:
        for j in range(690):
            tick=j-60
            tick_id=1+sum(2*tick>=a+b for a,b in zip(decode.SHOTS,decode.SHOTS[1:]))
            base={'id':f'{tick_id:02}','t':f'{tick/30:.5f}'}
            tables[root/'flight.csv'][j]=dict(row,**base)
            tables[root/'route218.csv'][j]=dict(arm,serial=str(j+1))
            tables[root/'nora.csv'][j]=dict(tele,**base,serial=str(j+1),shot=str(int(tick in decode.SHOTS)))
    g=[0.]*192
    g[173]=g[180]=1.
    g[177]=1. if period==2 else 0.
    g[183]=23. if period==2 else 0.
    for idx in (0,5,10,15,16,21,26,31): g[idx]=1.
    g[112],g[113],g[172]=w,h,1.
    globals_bits=list(struct.unpack('<192I',struct.pack('<192f',*g)))
    globals_bits[88:92]=SUN_BITS[period]
    town=5 if mixed else lib
    stamp=dict(trace=dict(generation=1,vehicle=[4,5],terrain=[6,7,8],city=[[2,3,4]]*5),
               world=[1,2,3,4,5],city=[[2,3,4]],land=[1,2,3],active=[[0,[4,5,6]]],
               aircraft=[[1,2,3]]*5,globals=globals_bits,camera=0,quality=quality,
               period=period,library=lib,town=town,planar=True,uploads=[0,0],traffic=[1,1],
               selection=[lib in (2,3),lib==3,lib==4,mixed])
    reflected=globals_bits.copy()
    reflected[5]=reflected[21]=0xbf800000
    reflected[87]=0x3f800000
    stamp.update(shadow=dict(generation=1,globals=globals_bits.copy()) if period<2 else None,
                 mirror=dict(generation=1,globals=reflected),
                 foliage=dict(center=[0]*4,clear=lib==3,specialized=lib in (2,3),trees=2,
                              casters=[[0,[4,5,6]]]) if period<2 else None)
    add_sources(stamp)
    receipt=dict(schema='GP219-R2',variant=m['variant'],run=run,shot=shot,serial=serial,cold=cold,plane=plane,same_command=True,
                 seal='f'*16,resources=resources,library_sha256=sha,town_sha256=decode.hash_for(plane,town,variant),
                 payload_crc32=0,inputs=stamp)
    lab=dict(seal_version=2,content='e'*16,actual='GP',requested='GP',partial='',resources=resources,post=decode.POST,
             libs={name:dict(id=i,origin='GP' if i else 'A',loaded=True,note='',
                  sha256=decode.hash_for(plane,i,variant) if i else decode.RASTER)
                   for i,name in enumerate(decode.LIBS)})
    lab['libs']['nocturnal' if mixed else 'night'].update(loaded=False,origin='-',sha256='')
    lab['seal']=receipt['seal']=decode.seal(lab)
    receipt['lab']=lab
    app=dict(build='221',rows=690,end_low_power=0,interrupted=False,selectors=1,recovery=False,gpu='fixture',os='fixture',model='fixture',run=run,mode='nora-photos',quality=quality,
             period=period,lab=lab)
    texts={entry.with_suffix('.gp219.json'):receipt,root/'nora219.json':app}
    return entry,m,line,tables,texts


def check_gc3():
    """No older candidate material or shader adaptation is used in this verifier."""
    src=D/'jobs/02/R3/G3'
    for name in ('gc3.json','gc3_deltas.json','gc3_production.json'):
        require((HERE/name).read_bytes()==(src/name).read_bytes(),'frozen input drift '+name)
    prod=json.loads((HERE/'gc3_production.json').read_text())
    require(patch.sha256((src/'probe.py').read_bytes()).hexdigest()==patch.PROBE and
            patch.sha256((src/'patch.py').read_bytes()).hexdigest()==prod['patch']=='a8d0bdc563be49d842976eba214eb89d2ebdbc89d834718cb3a935012917f9c2','G3 creator drift')
    tools=runpy.run_path(str(src/'probe.py'))
    engine=runpy.run_path(str(src/'patch.py'))
    fn=engine['_function']
    c03=runpy.run_path(str(D/'jobs/01/R3/C03/check.py'))['validate']
    sys.path.insert(0,str(D/'jobs/MSL/R3/M1'))
    import msl219
    groups,bases,seen={}, {}, set()
    for plane,i,sha,value in patch.pair_sources('GC3'):
        lib=patch.LIBS[i-1]
        raw=(D/'baseline/A1'/(lib+'.metal')).read_text()
        bases[lib]=raw
        groups.setdefault(plane,{})[lib]=value
        full=tools['diagnostic'](raw,plane[0],'M5-ID' if plane[-1]=='E' else 'G3-MAT')
        require(full==value==(src/'diagnostic/GC3'/plane/(lib+'.metal')).read_text()
                and sha==decode.hash_for(plane,i,'GC3'),'wrong GP candidate')
        require(c03(value.encode(),raw)==(True,''),'C03 rejected '+plane+' '+lib)
        require(re.findall(r'\[\[.*?\]\]',value)==re.findall(r'\[\[.*?\]\]',raw),'GC3 binding drift')
        require(value.count('g3_commit(obs, winner, _e41.d);')==1 and
                value.count('= scene_ray(')==2 and 'g3Unused' not in value,'invalid final commit or water entry')
        for sig in ('Bounce scene_ray','Bounce flying','Bounce air_intersection','Bounce terrainReturn',
                    '__attribute__((noinline)) metal::float2 reflectedHit','metal::float3 water_radiance'):
            require(fn(raw,sig)==fn(value,sig),'shared body changed '+sig)
        seen.add(sha)
    require(len(seen)==20,'incomplete GC3 source matrix')
    for key,group in groups.items():
        for name,value in group.items():
            for sig in ('Bounce g3obs_flying','Bounce g3obs_air_intersection','CityHit g3obs_city_ray',
                        'CityHit g3obs_city_query','Bounce g3obs_terrainReturn'):
                require(fn(value,sig)==fn(groups['A-E'][name],sig),'asymmetric helper '+sig)
        notes=msl219.check_texts(bases,group)
        fails=[item for item in notes if item['level']=='FAIL']
        require(not fails,repr(fails[:4]))
        print('M1 GC3',key,'FAIL=0 WARN',dict(Counter(item['cat'] for item in notes if item['level']=='WARN')))
    for arm,mode,tag in (('G','on','GC3'),('GS','split','GCS3')):
        for i,lib in enumerate(patch.LIBS):
            raw=bases[lib]
            expected=engine['transform'](raw,mode)
            require(patch.sha256(expected.encode()).hexdigest()==patch.GC3_FORMAL[arm][i]==prod['production'][tag][str(i+1)],'formal drift')
            entry='metal::float3 city_reflection'
            require(expected.replace(fn(expected,entry),fn(raw,entry))==raw,'change outside city_reflection')
    with mock.object(Path,'is_symlink',lambda _:False), mock.object(Path,'exists',lambda p:p.parent.name=='G'), \
            mock.object(Path,'read_bytes',lambda _:b'older candidate'):
        rejects(patch.reject_foreign_arms,HERE/'tmp')
    for old in ('G','GI','GC','GH'):
        rejects(list_guard,old)
    print('20/20 GC3 byte matches, C03 20/20, common water/flying/intersections intact, 10 formal hashes checked')


def list_guard(name):
    list(patch.pair_sources(name))


def check_forwarding():
    import argparse
    # Exercise only argument declarations. No code paths that contact an app.
    for old in ("", "ap.add_argument('--experiment219',dest='arm',choices=('A','G','GS'))",
                "ap.add_argument('--experiment219', choices=ARMS)"):
        src,insert,alias=host_hooks.arm_option(old)
        parser=argparse.ArgumentParser()
        env={'ap':parser,'argparse':argparse,'ARMS':('A','G','GS')}
        exec((src+'\n'+insert.strip()).strip(),env)
        for value in ('A','G','GS','GP'):
            args=parser.parse_args(['--experiment219',value])
            if alias:
                exec('if True:\n'+alias,dict(opts=args))
            require(args.arm==value,'lost arm choice '+value)
        require(sum('--experiment219' in item.option_strings for item in parser._actions)==1,'duplicate GP flag')
    rejects(host_hooks.arm_option,old+'\n'+old)
    print('existing named/literal and absent arm parser: exactly one registration, A G GS GP preserved')


def check_metadata(variant="GC3"):
    from contextlib import ExitStack
    import pair
    def fake(tables,texts,raw):
        stack=ExitStack()
        stack.enter_context(mock.object(decode,'read_csv',lambda p:tables[p]))
        stack.enter_context(mock.object(Path,'read_text',lambda p,*a,**k: json.dumps(texts[p]) if p in texts else original(p,*a,**k)))
        stack.enter_context(mock.object(Path,'open',lambda p,*a,**k: io.BytesIO(raw[p]) if p in raw else op(p,*a,**k)))
        return stack
    original,op=Path.read_text,Path.open
    def prefix():
        return b'\x89PNG\r\n\x1a\n'+bytes(8)+struct.pack('>II',*decode.SIZES[2])
    # No picture is written. Only a 24-byte dimension header feeds the parser.
    for period,quality,lib,mixed in ((0,1,2,False),(1,1,3,False),(2,1,1,False),
              (3,1,4,False),(3,1,1,True),(3,2,1,False),(0,2,1,False),(1,2,1,False),(2,2,1,False)):
        p,m,line,tables,texts=sample_meta(period=period,quality=quality,lib=lib,cold=True,mixed=mixed)
        with fake(tables,texts,{p.with_suffix('.png'):prefix()}):
            result=decode.validate(p,m)
            require(result['town']==(5 if mixed else lib),'wrong night PSO')
            receipt=texts[p.with_suffix('.gp219.json')]
            receipt['town_sha256']='c'*64
            rejects(decode.validate,p,m)
            receipt['town_sha256']=decode.hash_for('D',result['town'])
            receipt['inputs']['selection']=[True,False,False,False] if period!=0 else [False,False,True,False]
            rejects(decode.validate,p,m)
    for period,q,lib,mix in ((1,2,3,False),(1,1,1,False),(3,1,1,False),(2,2,4,False)):
        p,m,line,tables,texts=sample_meta(period=period,quality=q,lib=lib,cold=True,mixed=mix)
        with fake(tables,texts,{p.with_suffix('.png'):prefix()}):
            rejects(decode.validate,p,m)
    p,m,line,tables,texts=sample_meta()
    receipt=texts[p.with_suffix('.gp219.json')]
    pixels=word(32,9,10,11,12,13,15,16,win=2,n=1,weight=.5)+word(0)*(1536*1081-1)
    receipt['payload_crc32']=zlib.crc32(pixels)
    with fake(tables,texts,{p:line+payload(pixels)}):
        meta,totals=decode.decode(p)
        require(totals[32]['winner_city']==1 and totals[32]['weight_sum']==.5
                and totals[0]['visible']==1536*1081-1,'full-resolution decode')
        for k,v in (('run','wrong'),('resources','a'*16),('serial',551),('period',0),('t','16.30001'),('library','1')):
            rejects(decode.validate,p,{**m,k:v})
        src=receipt['inputs']['sources']
        event=src['bindings']
        installed=src['installed']
        for obj,k,v in ((src,'water',[0,0,0]),(src['packed'],'active',[]),
                         (event,'mirror_readers',1),(event,'producers',[]),(event['draws'][1],'water',[]),(event['probe'],'globals',[0]*192),
                         (event['main']['static']['images'][0][1],5,123),
                         (event['shadow_ray'],'vehicle6',6),(installed,'serial',1),(installed,'content','b'*16),
                         (receipt['lab'],'content','d'*16),(receipt['lab'],'seal_version',1),
                         (installed['objects'],'assets',{}),(installed['objects'],'trace',{}),
                         (receipt['inputs']['mirror']['globals'],5,0x3f800000),
                         (tables[p.parent.parent/'route218.csv'][2],'serial','1'),
                         (tables[p.parent.parent/'flight.csv'][534],'low_power','1'),
                         (tables[p.parent.parent/'nora.csv'][5],'shot','1'),
                         (receipt['lab']['libs']['night'],'sha256','a'*64),
                         (receipt['inputs']['mirror'],'generation',2),
                         (receipt['inputs']['shadow']['globals'],32,4),
                         (receipt['inputs']['foliage'],'casters',[[0,[1,1,1]]]),
                         (receipt,'same_command',False),(receipt['inputs']['trace'],'generation',0),
                         (receipt['inputs'],'active',[[1,[1,1,1]]]*2),
                         (tables[p.parent.parent/'nora.csv'][549],'cy','1'),
                         (receipt['inputs']['globals'],84,0x3f800000)):
            old=obj[k]; obj[k]=v
            rejects(decode.validate,p,m)
            obj[k]=old
        root=p.parent.parent
        ref=root/'paired'
        for k in ('flight.csv','nora.csv'):
            tables[ref/k]=tables[root/k]
        tables[ref/'route218.csv']=[dict(x,arm='A',actual='A',requested='A',library_origin='A',
                                            library_sha256=patch.DIGESTS[2]) for x in tables[root/'route218.csv']]
        a_app=copy.deepcopy(texts[root/'nora219.json'])
        a_app['run']='fixture-A'
        lab=a_app['lab']
        lab.update(actual='A',requested='A')
        for i,name in enumerate(decode.LIBS):
            src=lab['libs'][name]
            if src['loaded']:
                src.update(origin='A',sha256=patch.DIGESTS[i-1] if i else decode.RASTER)
        lab['seal']=decode.seal(lab)
        texts[ref/'nora219.json']=a_app
        require(decode.compare(p,meta,ref)=='pose_only','A pose check')
        a_app['end_low_power']=1
        rejects(decode.compare,p,meta,ref)
        a_app['end_low_power']=0
        tables[ref/'route218.csv'][5]['resources']='stale'
        rejects(decode.compare,p,meta,ref)
        tables[ref/'route218.csv'][5]['resources']=meta['resources']
        tables[ref/'route218.csv'][549]['resources']='stale'
        rejects(decode.compare,p,meta,ref)
        files=decode.select(root,True)
        require(len(files)==30 and files[15].name=='Nora-04.gp219','east numbering')
    print('cold-only row, differing steady route, 4 periods, mixed night PSO, q2 hardware-only, 30 east poses OK')
    print('q1 1536x1081 synthetic payload+CRC, stale resource/command, shadow, foliage, mirror, camera, page and generation negative fixtures OK')
    files,raw,tables,texts=[],{},{},{}
    for plane in pair.PLANES:
        p,m,line,table,text=sample_meta(plane,variant=variant)
        files.append(p)
        tables.update(table); texts.update(text)
        code=0xe0000000 if plane[-1]=='E' else 0xc0000000
        row=struct.pack('<If',code|0x05000003,8.25 if plane[-1]=='E' else 131117.)+struct.pack('<II',code,0)*(1536*1081-1)
        raw[p]=line+payload(row)
        texts[p.with_suffix('.gp219.json')]['payload_crc32']=zlib.crc32(row)
        rejects(decode.parse_header,line)
    with fake(tables,texts,raw):
        rejects(pair.compare,files,variant,222)
        report=pair.compare(files,variant,221)
        require(report['pixels']['city']==1 and report['status']=='DIAGNOSTIC_ONLY','paired G3')
        state=texts[files[1].with_suffix('.gp219.json')]['inputs']
        for target,k in ((state['globals'],0),(state['trace'],'generation'),(state['world'],3)):
            target[k]+=1
            rejects(pair.compare,files,variant)
            target[k]-=1
        rejects(pair.compare,files[::-1],variant)
        rejects(pair.compare,files,'GI')
    good=[(0xe5000003,0x40c00000)]*2+[(0xc5000003,0x48000000)]*2
    def record(kind,idx,d,tag):
        def bits(x):
            return struct.unpack('<I',struct.pack('<f',x))[0]
        a=(kind<<24)|idx
        return [(0xe0000000|a,bits(d))]*2+[(0xc0000000|a,bits(tag))]*2
    for kind in range(7):
        words=record(kind,0,0 if kind<2 else 6.,0 if kind<2 else 1 if kind==6 else 131072.)
        require(pair.inspect(words,(10,6,5))==kind,'bad glass winner')
    for case in ((5,10,6,131072),(6,6,6,1),(5,3,1100,131072),(6,1,5,1),
                 (2,5,7,131072),(2,0,7,65536),(5,1,6,45),(5,1,6,65536.5),(6,1,6,4),(7,0,6,1)):
        rejects(pair.inspect,record(*case),(10,6,5))
    print('G3 wire: all seven valid kinds, ten equal-but-invalid ID, reach or tag examples rejected')
    for index,delta in ((1,(1,0)),(1,(0,1)),(3,(0,1)),(3,(1,0)),(2,(1<<28,0))):
        bad=list(good)
        bad[index]=tuple(a^b for a,b in zip(bad[index],delta))
        rejects(pair.inspect,bad,(10,6,5))
    for value in (0,0x01000000):
        rejects(pair.inspect,[(0xe0000000|value|1,0)]*2+[(0xc0000000|value|1,0)]*2,(10,6,5))
    rejects(decode.summarize,io.BytesIO(payload(word(0))),1,1,3)
    blank=dict.fromkeys(pair.KINDS,0)
    blank['no_ray']=12
    for shot in (46,49):
        night=dict(period=3,shot=shot,nora=False,w=4,h=3)
        rejects(pair.observation,night,blank)
        require(pair.observation(night,blank,True)==(0,'NIGHT_NEGATIVE_ONLY'),'night negative')
        rejects(pair.observation,night,dict(blank,miss=1,no_ray=11),True)
    rejects(pair.observation,dict(night,shot=48),blank,True)
    rejects(pair.observation,dict(night,shot=4,nora=True,period=1),blank,True)
    rejects(pair.observation,dict(night,shot=21,period=1),blank,True)
    print('Explicit night 46/49 negative controls only, misses and empty east rejected')
    print(variant, 'four full-size G3 planes and exact words; ID, 1-bit distance/material, dirty miss and stale pose rejected')


def check_native():
    import pair
    # Real native row count/stride with a tiny synthetic stream; no output image.
    w,h=decode.SIZES[2]
    class Rows:
        def __init__(self,plane):
            top,second=(0xe6000005,6.25) if plane[-1]=='E' else (0xc6000005,2.)
            self.row=struct.pack('<If',top,second)+struct.pack('<II',top&0xf0000000,0)*(w-1)
            self.crc=0
            self.remaining=h
        def read(self,n):
            if self.remaining:
                require(n==8*w,'q2 width')
                self.remaining-=1
                self.crc=zlib.crc32(self.row,self.crc)
                return self.row
            require(n==5,'q2 footer')
            return struct.pack('<I',self.crc)
    streams=[Rows(k) for k in pair.PLANES]
    sums=[]
    for stream in streams:
        crc=0
        for _ in range(h):
            crc=zlib.crc32(stream.row,crc)
        sums.append(crc)
    out=pair.compare_rows(streams,w,h,sums,(10,6,5))
    require(out['terrain']==h and out['no_ray']==(w-1)*h,'q2 native word mismatch')
    print('Synthetic q2 2853x2007 four full RG32 rows per scanline, 2007 terrain winners, CRC OK')


if __name__=='__main__':
    check_gc3()
    check_metal()
    check_forwarding()
    check_hosts()
    check_decode()
    check_metadata()
    check_native()
