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
    sys.path.insert(0, str(D/'jobs/MSL/R2/M1'))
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
    i1,i2,v1,v3,c3=(tool(k) for k in ('01/R2/I1','01/R2/I2','05/R2/V1','05/R2/V3','01/R2/C03'))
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
        hooks['v219.rs'],hooks['scene.rs']=v3['tap']((D/'jobs/05/R2/V1/v219.rs').read_text(),hooks['scene.rs'])
        hooks['pipeline.rs']=v3['pipeline'](files['pipeline.rs'])
        hooks['geometry.rs']=v3['draw_tap'](files['geometry.rs'])
        return {**files,**hooks}
    a=patch.host_sources(f)
    b=third(a)
    pair=third(patch.host_sources(f,g3=True))
    gi=third(patch.host_sources(f,g3=True,gi=True))
    require(gi['gp219.rs'].count('struct G3Observation {')==21,'20 GI sources')
    require('const VARIANT: &str = "GI";' in gi['gp219.rs'] and
            'const VARIANT: &str = "G";' in pair['gp219.rs'],'variant selection')
    rejects(patch.host_sources,f,'GI')
    rejects(patch.host_sources,f,False,True)
    rejects(patch.host_sources,f,True,'GI')
    require('g3_glass_ray(' not in gi['gp219.rs'],'old G in GI')
    require('const VARIANT: &str = "D";' in b['gp219.rs'],'default not off')
    require(pair['gp219.rs'].count('struct G3Observation {')==21, '20 G3 sources')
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
    print('independent G3 A/G and A/GI × ID/material and ordinary GP assembled in memory after R2 C03')
    for key in ('pipeline.rs','gp219.rs'):
        subprocess.run([os.environ.get('FMT','rustfmt'),'--edition','2021','--config',
                        'skip_children=true','--emit','stdout'],input=gi[key].encode(),
                       stdout=subprocess.DEVNULL, check=True)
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
    nora=(D/'jobs/01/R2/I2/duo-nora.py').read_text()
    flight=i2['flight']((D/'baseline/src218/platform/Apple/duo-flight.py').read_text())
    v3host=runpy.run_path(str(D/'jobs/05/R2/V3/host_hooks.py'))['forward']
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


def sample_meta(plane='D',period=1,quality=1,lib=3,cold=False,mixed=False,variant='G'):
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
             out_w='2853',out_h='2007',fx=str(int(quality==1)),streaming='0',scene='fixture')
    row.update({k:'0' for k in ('x','y','z','speed','mach','bank','yaw','pitch')})
    arm=dict(serial=str(serial),arm='GP',requested='GP',actual='GP',library_origin='GP',
             library=str(lib),library_sha256=sha,resources=resources,planar='1',uploads='0',charged='0')
    tele=dict(serial=str(serial),id='04',t=t,aircraft='Arc07',shot='0',cx='0',cy='0',cz='0',
              planar='1',gear='0',throttle='0',uploads='0',charged_bytes='0')
    folder=root if nora else root/'warmup'
    tables={folder/'flight.csv':[row]*(690 if nora else 1),folder/'route218.csv':[arm]*(690 if nora else 1),
            root/'nora.csv':[tele]*690}
    if cold:
        tables[root/'route218.csv']=[{**arm, 'library':'5','planar':'0'}]
    g=[0.]*192
    g[112],g[113],g[172]=w,h,1.
    globals_bits=list(struct.unpack('<192I',struct.pack('<192f',*g)))
    town=5 if mixed else lib
    stamp=dict(trace=dict(generation=1,vehicle=[4,5],terrain=[6,7,8],city=[[2,3,4]]*5),
               world=[1,2,3,4,5],city=[[2,3,4]],land=[1,2,3],active=[[0,[4,5,6]]],
               aircraft=[[1,2,3]]*5,globals=globals_bits,camera=0,quality=quality,
               period=period,library=lib,town=town,planar=True,uploads=[0,0],traffic=[1,1],
               selection=[lib in (2,3),lib==3,lib==4,mixed])
    reflected=globals_bits.copy()
    reflected[87]=0x3f800000
    stamp.update(shadow=dict(generation=1,globals=globals_bits.copy()) if period<2 else None,
                 mirror=dict(generation=1,globals=reflected),
                 foliage=dict(center=[0]*4,clear=lib==3,specialized=lib in (2,3),trees=2,
                              casters=[[0,[4,5,6]]]) if period<2 else None)
    receipt=dict(schema='GP219-R2',variant=m['variant'],run=run,shot=shot,serial=serial,cold=cold,plane=plane,same_command=True,
                 seal='f'*16,resources=resources,library_sha256=sha,town_sha256=decode.hash_for(plane,town,variant),
                 payload_crc32=0,inputs=stamp)
    lab=dict(actual='GP',requested='GP',partial='',resources=resources,post=decode.POST,
             libs={name:dict(id=i,origin='GP' if i else 'A',loaded=True,note='',
                  sha256=decode.hash_for(plane,i,variant) if i else decode.RASTER)
                   for i,name in enumerate(decode.LIBS)})
    lab['seal']=receipt['seal']=decode.seal(lab)
    receipt['lab']=lab
    app=dict(build='220',gpu='fixture',os='fixture',model='fixture',run=run,mode='nora-photos',quality=quality,
             period=period,lab=lab)
    texts={entry.with_suffix('.gp219.json'):receipt,root/'nora219.json':app}
    return entry,m,line,tables,texts


def check_gi():
    """Byte-for-byte check of pinned GI only. No old-G adapter or output accepted."""
    src=D/'jobs/02/R2/G3'
    gi=src/'inplace.py'
    for name in ('gi.json','gi_deltas.json'):
        require((HERE/name).read_bytes()==(src/name).read_bytes(),'GI source drift '+name)
    require(patch.sha256(gi.read_bytes()).hexdigest()==patch.INPLACE,'inplace source drift')
    tools=runpy.run_path(str(gi))
    c03=runpy.run_path(str(D/'jobs/01/R2/C03/check.py'))['validate']
    seen=set()
    sys.path.insert(0,str(D/'jobs/MSL/R2/M1'))
    import msl219
    groups,bases={},{}
    for plane,i,sha,value in patch.pair_sources('GI'):
        raw=(D/'baseline/A1'/(patch.LIBS[i-1]+'.metal')).read_text()
        bases[patch.LIBS[i-1]]=raw
        groups.setdefault(plane,{})[patch.LIBS[i-1]]=value
        full=tools['diagnostic'](raw,plane[0],'M5-ID' if plane[-1]=='E' else 'G3-MAT')
        require(full==value and sha==decode.hash_for(plane,i,'GI'),'wrong GI candidate')
        require(c03(value.encode(),raw)==(True,''),'C03 rejected GI source')
        require(sha!=decode.hash_for(plane,i,'G'),'old G contamination')
        require(value.count('= scene_ray(g3Unused, ')==2 and value.count('= scene_ray(obs, ')==1,
                'bad water or glass entry')
        require(re.findall(r'\[\[.*?\]\]',value)==re.findall(r'\[\[.*?\]\]',raw),'GI ABI change')
        seen.add(sha)
    require(len(seen)==20,'incomplete GI matrix')
    for key,group in groups.items():
        notes=msl219.check_texts(bases,group)
        fails=[item for item in notes if item['level']=='FAIL']
        require(not fails,repr(fails[:4]))
        print('M1 GI',key,'FAIL=0 WARN',dict(Counter(item['cat'] for item in notes if item['level']=='WARN')))
    for arm,mode in (('G','on'),('GS','split')):
        for i,lib in enumerate(patch.LIBS):
            raw=(D/'baseline/A1'/(lib+'.metal')).read_text()
            expected=tools['transform'](raw,mode)
            require(patch.sha256(expected.encode()).hexdigest()==patch.GI_FORMAL[arm][i],'GI formal identity')
    # Prove assembly would refuse an installed prior-generation G slot.
    with mock.object(Path,'is_symlink',lambda _:False), mock.object(Path,'exists',lambda p:p.parent.name=='G'), \
            mock.object(Path,'read_bytes',lambda _:b'older candidate'):
        rejects(patch.reject_foreign_arms,HERE/'tmp')
    print('GI creator',patch.INPLACE)
    print('GI only: 20/20 rehydrated byte-identical to R2/G3/inplace.py, C03 20/20, no old G overlap, 10 formal hashes guarded')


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


def check_metadata(variant="GI"):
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
              (3,1,4,False),(3,1,1,True),(3,2,1,False),(0,2,1,False),(1,2,3,False)):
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
        for obj,k,v in ((receipt['lab']['libs']['night'],'sha256','a'*64),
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
        texts[ref/'nora219.json']=texts[root/'nora219.json']
        require(decode.compare(p,meta,ref)=='pose_only','A pose check')
        tables[ref/'route218.csv'][549]['resources']='stale'
        rejects(decode.compare,p,meta,ref)
        files=decode.select(root,True)
        require(len(files)==30 and files[15].name=='Nora-04.gp219','east numbering')
    print('cold-only row, differing steady route, 4 periods, mixed night PSO, generic and gate-selected q2, 30 east poses OK')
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
        report=pair.compare(files,variant)
        require(report['pixels']['city']==1 and report['status']=='DIAGNOSTIC_ONLY','paired G3')
        state=texts[files[1].with_suffix('.gp219.json')]['inputs']
        for target,k in ((state['globals'],0),(state['trace'],'generation'),(state['world'],3)):
            target[k]+=1
            rejects(pair.compare,files,variant)
            target[k]-=1
        rejects(pair.compare,files[::-1],variant)
        rejects(pair.compare,files,'G' if variant=='GI' else 'GI')
    good=[(0xe5000003,0x40c00000)]*2+[(0xc5000003,0x48000000)]*2
    def record(kind,idx,d,tag):
        def bits(x):
            return struct.unpack('<I',struct.pack('<f',x))[0]
        a=(kind<<24)|idx
        return [(0xe0000000|a,bits(d))]*2+[(0xc0000000|a,bits(tag))]*2
    for kind in range(7):
        words=record(kind,0,0 if kind<2 else 6.,0 if kind<2 else 1 if kind==6 else 131072.)
        require(pair.inspect(words,(10,6))==kind,'bad glass winner')
    for case in ((5,10,6,131072),(6,6,6,1),(5,3,1100,131072),(6,1,5,1),
                 (2,0,7,65536),(5,1,6,45),(5,1,6,65536.5),(6,1,6,4),(7,0,6,1)):
        rejects(pair.inspect,record(*case),(10,6))
    print('G3 wire: all seven valid kinds, nine equal-but-invalid ID, reach or tag examples rejected')
    for index,delta in ((1,(1,0)),(1,(0,1)),(3,(0,1)),(3,(1,0)),(2,(1<<28,0))):
        bad=list(good)
        bad[index]=tuple(a^b for a,b in zip(bad[index],delta))
        rejects(pair.inspect,bad,(10,6))
    for value in (0,0x01000000):
        rejects(pair.inspect,[(0xe0000000|value|1,0)]*2+[(0xc0000000|value|1,0)]*2,(10,6))
    rejects(decode.summarize,io.BytesIO(payload(word(0))),1,1,3)
    print(variant, 'four full-size G3 planes and exact words; ID, 1-bit distance/material, dirty miss and stale pose rejected')


if __name__=='__main__':
    check_gi()
    check_metal()
    check_forwarding()
    check_hosts()
    check_decode()
    check_metadata()
