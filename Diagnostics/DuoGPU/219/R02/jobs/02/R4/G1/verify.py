"""CPU-only acceptance. No app creation, GPU, device, timing or workspace writes."""
from pathlib import Path
import io
import json
import os
import re
import runpy
import struct
import pair
from hashlib import sha256
import subprocess
from contextlib import ExitStack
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


def check_hosts():
    def tool(name):
        return runpy.run_path(str(D/'jobs'/name/'patch.py'))
    i1,i2,v1,v3,c3=(tool(k) for k in ('01/R3/I1','01/R3/I2','05/R3/V1','05/R3/V3','01/R3/C03'))
    base=D/'baseline/src218/graphics/src/apple'
    f={n:(base/n).read_text() for n,_,_ in patch.host_edits()}
    f['trial.rs']=i2['trial'](f['trial.rs'])
    f['render.rs']=i2['render'](f['render.rs'])
    for n in ('mod.rs','render.rs'):
        f[n]=i1['hooks_source'](n,f[n],False)
    f['geometry.rs'], f['scene.rs']=v1['transform']((base/'geometry.rs').read_text(),f['scene.rs'])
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
    return f,third,i2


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
    stamp=dict(selector_sha256=decode.policy.FROZEN,trace=dict(generation=1,vehicle=[4,5],terrain=[6,7,8],city=[[2,3,4]]*5),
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



R=D/'reviews/R3/02'
P=R/'input/G1'


def check_source_files():
    def digest(path):
        return sha256(path.read_bytes()).hexdigest()
    for file,expected in (
        (R/'input.sha256','cb1378318d2d866900e034b483deac7aa023075f2cc9331757402c0d85a587ec'),
        (D/'jobs/02/R3/N02/report.md','0053b30b35486d93f3eced99f9811d4592730217b676e5f36dca97d4bcaedebb'),
        (D/'jobs/02/R3/J02/report.md','33f943edb087d6c93d168b0365cf9d6afac97cc6d8c8856d71a55b9ed7c2d77f'),
        (D/'baseline/218.sha256','82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'),
        (D/'baseline/A1.sha256','03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513')):
        require(digest(file)==expected,'parent drift '+str(file))
    hashes={n:h for h,n in (line.split('  ',1) for line in (D/'baseline/218.sha256').read_text().splitlines())}
    files={'graphics/src/apple/'+name for name,_,_ in patch.host_edits()}
    files.update(['graphics/src/apple/route/nora.rs','platform/Apple/duo-flight.py'])
    for name in sorted(files):
        require(digest(D/'baseline/src218'/name)==hashes[name],'baseline drift '+name)
    print('FROZEN',len(files),'host files vs 218 manifest OK')
    for record in (R/'input.sha256').read_text().splitlines():
        h,name=record.split('  ',1)
        if name.startswith('G1/'):
            require(digest(R/'input'/name)==h,'bad frozen G1 '+name)
    for name in ('fingerprints.json','gc3.json','gc3_deltas.json','gc3_production.json'):
        require(digest(P/name)==digest(HERE/name),'sealed input drift '+name)
    print('FROZEN parent manifest, R3 G1 files, both original reviews and baseline manifest IDs OK')


def guards(scene):
    """Read the actual post-V3 hook sites. Reject any unrecognized invocation."""
    head,tail=scene.split('    fn encode_snapshot(')
    compact=''.join(tail.split())
    gate='letgp219_pass=t.gp219.as_ref().filter(|gp|measured&&gp.capturing(cmd));'
    new=gate in compact
    if new:
        decode.check(compact.count(gate)==1 and compact.index(gate)<compact.index('gp.produced(')
                     and 'gp.requested.get()' not in tail and 'ifletSome(gp)=&t.gp219' not in compact,
                     'measured gate bypass')
        decode.check('self.bind(e, &u, t, None);' in head and 'targets.gp219.as_ref()' not in head,
                     'prime or bind bypass')
        decode.check(compact.count('self.bind(e,&u,t,gp219_pass);')==2 and
                     compact.count('self.bind(e,&rev,t,gp219_pass);')==1,'bind sites')
        for call,count in (('produced(cmd,10,',1),('produced(cmd,6,',1),('produced(cmd,9,',1),
                           ('producer(',3),('fine(',2),('sea(',2),('mirror_reader(',2)):
            decode.check(compact.count('ifletSome(gp)=gp219_pass{gp.'+call)==count
                         and compact.count('gp.'+call)==count,'unguarded '+call)
        decode.check('iflet(Some(gp),Some(pipes))=(gp219_pass,pipes.gp219.as_deref())' in compact
                     and 'ifletSome(gp)=gp219_pass{letn=traffic.' in compact
                     and compact.count('=(gp219_pass,hardware)')==3,'replay, shadow or mirror path')
    else:
        decode.check('measured&&gp.requested.get()' in compact and
                     'ifletSome(gp)=&t.gp219{gp.produced(cmd,6,' in compact and
                     'let gp=targets.gp219.as_ref().filter(|x| x.requested.get());' in head and
                     compact.count('ifletSome(gp)=&t.gp219{gp.mirror_reader(')==2 and
                     compact.count('ifletSome(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get())')==7,
                     'unknown old hooks')
    return new


def trace_case(new,mac=False,request=True,cold=True,direct=True,mirror=True,
               shock=False,refresh=False,duplicate=False,wrong=False):
    """Small command/queue model only. It does not execute Rust or emulate a GPU."""
    command='cmd' if request else None
    bound=readers=draws=0
    producers=[]; writers=[]
    if mac and cold and request and not new:
        bound+=1  # clipped prime_first
    history=[]
    phases=(['before']+(['settle'] if mac else []) if cold else [])+['other' if wrong else 'cmd']
    for cmd in phases:
        measured=cmd in ('cmd','other')
        if new and measured and request and command!=cmd:
            command=None
        observe=request and (not new or (measured and command==cmd))
        if observe:
            leaf=direct and (not measured or refresh or not cold)
            slots=([10] if shock else [])+[6]+([9] if leaf else [])
            producers.extend(slots)
            for slot in slots+([6] if duplicate else []):
                if command!=cmd or slot in writers:
                    command=None
                else:
                    writers.append(slot)
            passes=1+int(measured)
            bound+=int(mirror)+passes
            readers+=passes
            draws+=passes
        history.append((cmd,command,len(writers),len(producers),bound,readers,draws))
    good=(request and command=='cmd' and not wrong and producers==writers
          and bound==2+int(mirror) and readers==draws==2)
    return good,history


def first_city(previous,current):
    for host in (previous,current):
        s,t,r,g=(host[n+'.rs'] for n in ('scene','trial','render','gp219'))
        require(r.index('gp.request(cmd,')<r.index('scene.encode(') and
                'self.photos && (self.nora.is_none() ||' in t and 'nora::PHOTOS.contains(' in t
                and 'self.first_city.take()' in s and 'self.prime_first(before,' in s,'request ordering')
        require(re.findall(r'self.encode_snapshot\(d, (\w+), t, v, session, (\w+)\);',s)==
                [('before','false'),('before','false'),('settle','false'),('cmd','true')],'snapshot ordering')
        require(all(k in g for k in ('self.command.get() != cmd as *const CommandBufferRef as usize',
            'self.command.set(0);','self.mirrors.get()!=2','draws.len()!=2',
            'bound.len()!=usize::from(mirror.is_some())','producers.len()!=slots.len()',
            'GP219 replay missing or scene/pose/trace generation changed','MTLCommandBufferStatus::Completed')),
            'mismatch and readback gates')
    s=current['scene.rs']
    require(not guards(previous['scene.rs']) and guards(s),'gate classification')
    require('self.gp219_leaf = self.gp219_leaf_inputs(&key);' in s and
            'self.gp219_leaf.as_ref()? != &current' in s,'cached foliage provenance')
    print('MODEL tuples=(encoder,registered,writer6/9/10_count,producer_count,binds,readers,draws)')
    for mac in (False,True):
        for new in (False,True):
            good,hist=trace_case(new,mac)
            require(good==new,'fixed cold path')
            print('MODEL',('iOS','macOS')[mac],('R3','R4')[new],hist,'eligible',good)
            require(not any(any(h[2:]) for h in trace_case(new,mac,False)[1]),'Nora first frame')
            require(trace_case(new,mac,cold=False)[0],'later Nora capture')
            for direct in (False,True):
                for mirror in (False,True):
                    for shock in (False,True):
                        for refresh in (False,True):
                            good,hist=trace_case(new,mac,True,True,direct,mirror,shock,refresh)
                            require(good==new,'conditional attachments')
                            if new:
                                require(all(h[1]=='cmd' and not any(h[2:]) for h in hist[:-1]),'warm writes')
    for key in ('wrong','duplicate'):
        require(not trace_case(True,**{key:True})[0],'accepted invalid '+key)
    for old in ('measured && gp.capturing(cmd)','self.bind(e, &u, t, None);',
                'self.bind(e, &rev, t, gp219_pass);','self.bind(e, &u, t, gp219_pass);',
                'gp219_pass {gp.produced(cmd,6,','gp219_pass {gp.produced(cmd,9,',
                'gp219_pass {gp.produced(cmd,10,','gp219_pass {gp.mirror_reader(',
                'gp219_pass {gp.sea(','gp.fine(','gp.producer('):
        require(old in s,'missing mutation '+old)
        rejects(guards,s.replace(old,'BYPASS',1))
    print('MODEL 32 fixed cold combinations per revision, uncaptured lead, later capture, wrong cmd, duplicate, 11 gate mutations OK')


def check_assembly():
    f,third,i2=check_hosts()
    old=third(runpy.run_path(str(P/'patch.py'))['host_sources'](f))
    a=patch.host_sources(f)
    b=third(a)
    extra=third(patch.host_sources(f,g3=True,gc3=True))
    for name in b:
        if name not in ('pipeline.rs','gp219.rs'):
            require(b[name]==extra[name],'four-plane changes shared host '+name)
    require('const EXTRA: &[Plane] = &[];' in b['gp219.rs'] and
            'const VARIANT: &str = "D";' in b['gp219.rs'],'unexpected default extra')
    require(extra['gp219.rs'].count('struct G3Observation {')==21 and
            'super::gp219::pick(lib, lab::pick(lib, a))' in extra['pipeline.rs'],'extra matrix')
    require(b['trace.rs'].count('gp219_pages: Vec::new()')==3 and 'gp219_install();' in b['render.rs']
            and 'Renderer.pending.try_recv' in b['scene.rs'] and 'gp219_binding' in b['trace.rs']
            and 'gp219_catalog' in b['inputs.rs'] and 'digest' in b['geometry.rs'],'binding anchors')
    require('warmup/route218.csv' in a['trial.rs'] and 'std::iter::once(row).enumerate()' in a['trial.rs']
            and 'GP219 requires an RT photo trial' in a['trial.rs'] and
            'matches!(mode, "photos" | "nora-photos")' in a['trial.rs'],'cold route and isolation')
    require('night_pair219(d)' in b['scene.rs'] and 'self.gp219_night.as_ref()' in b['scene.rs']
            and b['scene.rs'].index('GP219 opaque')<b['scene.rs'].index('let e = pass("Survey and flight"'),
            'night replay or draw order')
    for left,right in ((False,True),(True,False),(True,'GC3'),('GC3',True)):
        rejects(patch.host_sources,f,left,right)
    rejects(patch.host_sources,a)
    rejects(patch.host_sources,dict(f,**{'trace.rs':f['trace.rs']+' g2_generation'}))
    rejects(patch.reject_foreign_arms,R/'input/G3/diagnostic')
    route=i2['route']((D/'baseline/src218/graphics/src/apple/route/nora.rs').read_text())
    require('PHOTOS: [usize; 5] = [150, 264, 429, 504, 549]' in route
            and 'LEAD: f32 = 2.;' in route,'Nora lead')
    nora=(D/'jobs/01/R3/I2/duo-nora.py').read_text()
    flight=i2['flight']((D/'baseline/src218/platform/Apple/duo-flight.py').read_text())
    v3host=runpy.run_path(str(D/'jobs/05/R3/V3/host_hooks.py'))['forward']
    for order in ((host_hooks.forward,v3host),(v3host,host_hooks.forward)):
        left,right=nora,flight
        for fn in order:
            left,right=fn(left,right)
        compile(left,'nora','exec')
        compile(right,'flight','exec')
        rejects(host_hooks.forward,left,right)
    print('STATIC I2/I1/V1/C03/G1/V3 in memory, D default, 4x5 archived diagnostic, no formal arm, host hook orders OK')
    first_city(old,b)
    if os.getenv('FMT'):
        for name in ('gp219.rs','scene.rs','trial.rs','render.rs','pipeline.rs','inputs.rs','trace.rs','geometry.rs','mod.rs'):
            subprocess.run([os.environ['FMT'],'--edition','2021','--config','skip_children=true',
                            '--emit','stdout'],input=b[name].encode(),stdout=subprocess.DEVNULL,check=True)
        print('SYNTAX rustfmt stdin D host 9 files OK; no build/type check')
    return f['scene.rs']


def check_planes():
    for i,name in enumerate(patch.LIBS,1):
        src=(D/'baseline/A1'/(name+'.metal')).read_text()
        expected=decode.manifest('D')[str(i)]
        for mode in ('off','split','on'):
            value=patch.transform(src,mode)
            require(sha256(value.encode()).hexdigest()==expected['source' if mode=='off' else mode],name+mode)
        rejects(patch.transform,value)
    seen=set()
    for key,i,h,v in patch.pair_sources():
        require(h==decode.hash_for(key,i),'old plane')
        require(v==(R/'input/G3/diagnostic/GC3'/key/(patch.LIBS[i-1]+'.metal')).read_text(),'frozen mismatch')
        seen.add(h)
    require(len(seen)==20,'sealed matrix')
    for old,new in (('obs.kind = 7u;', 'obs.kind = 1u;'),
                    ('g3_commit(obs, winner, _e41.d);','obs = G3Observation {};'),
                    ('= g3obs_flying(winner,','= m3_flying(winner,')):
        rejects(patch.check_observation,v.replace(old,new,1))
    for key in ('G','GI','M3A-E','M3A-C','GS'):
        rejects(decode.hash_for,key,2)
        rejects(lambda: list(patch.pair_sources(key)))
    print('STATIC frozen D 5x3 SHA, archive-only GC3 4x5 byte equality, duplicate/air/source rejection OK')


def check_words():
    def bits(x):
        return struct.unpack('<I',struct.pack('<f',x))[0]
    def words(kind,index=0):
        a=(kind<<24)|index
        d=bits(20.) if kind>1 else 0
        m=bits(1. if kind==6 else 131073.) if kind>1 else 0
        return [(a|0xe0000000,d)]*2+[(a|0xc0000000,m)]*2
    limits=(10,6,5)
    for kind in range(2,7):
        bound=limits[0 if kind==5 else 1 if kind==6 else 2]
        require(pair.inspect(words(kind,bound-1),limits)==kind,'last primitive')
        rejects(pair.inspect,words(kind,bound),limits)
    for lim in (None,(10,6),(10,6,0),(10,6,True),(10,6,2**24+1),(10,6,5.0)):
        rejects(pair.inspect,words(2),lim)
    for kind in range(7,16):
        rejects(pair.inspect,words(kind),limits)
    for plane,word in ((1,0),(1,1),(3,1)):
        x=words(2,1)
        v=list(x[plane]); v[word]^=1; x[plane]=tuple(v)
        rejects(pair.inspect,x,limits)
    rows=list(zip(*(words(k) for k in range(7))))
    raw=[b''.join(struct.pack('<II',*x) for x in plane) for plane in rows]
    crc=[zlib.crc32(s) for s in raw]
    consume=lambda data:pair.compare_rows([io.BytesIO(payload(s)) for s in data],7,1,crc,limits)
    require(consume(raw)==dict.fromkeys(pair.KINDS,1),'word rows')
    rejects(consume,raw[:-1]+[raw[-1][:-1]])
    rejects(consume,[x[:4]+b'\x01'+x[5:] for x in raw])
    corrupt=crc.copy(); corrupt[0]^=1
    rejects(pair.compare_rows,[io.BytesIO(payload(s)) for s in raw],7,1,corrupt,limits)
    hits=dict.fromkeys(pair.KINDS,0); hits['no_ray']=2
    for shot in (46,49):
        m=dict(period=3,nora=0,shot=shot,w=2,h=1)
        require(pair.observation(m,hits,True)==(0,'NIGHT_NEGATIVE_ONLY'),'night negative')
        rejects(pair.observation,m,hits)
        rejects(pair.observation,m,hits,1)
        for name in pair.KINDS[1:]:
            rejects(pair.observation,m,{**hits,'no_ray':1,name:1},True)
        for bad in (dict(shot=48),dict(nora=1),dict(period=4)):
            rejects(pair.observation,{**m,**bad},hits,True)
        rejects(pair.observation,m,dict(hits,miss=-1,no_ray=3),True)
    for shot,nora,period in ((7,0,0),(21,0,1),(4,1,1)):
        rejects(pair.observation,dict(m,shot=shot,nora=nora,period=period),hits,True)
    print('CPU integer edge bounds, 7..15 invalid, 1-bit ID/distance/material, CRC, truncation, night 46/49, east empty rejection OK')


def fixture(plane,period,q,lib,mix,key):
    p,m,line,tables,texts=sample_meta(plane,period,q,lib,True,mix)
    receipt=texts[p.with_suffix('.gp219.json')]
    receipt['inputs']['selector_sha256']=key
    launch=p.parents[2]/'run.json'
    args=['--quality',str(q),'--duo','photos','--experiment219','GP']
    if plane!='D':
        args+=['--gp219-plane',plane]
    texts[launch]=dict(mode='photos',run=m['run'],build=222,quality=q,period=period,args=args)
    original,op,exists=Path.read_text,Path.open,Path.is_file
    prefix=b'\x89PNG\r\n\x1a\n'+bytes(8)+struct.pack('>II',*decode.SIZES[2])
    stack=ExitStack()
    stack.enter_context(mock.object(decode,'read_csv',lambda path:tables[path]))
    stack.enter_context(mock.object(Path,'read_text',lambda path,*a,**k: json.dumps(texts[path]) if path in texts else original(path,*a,**k)))
    stack.enter_context(mock.object(Path,'open',lambda path,*a,**k: io.BytesIO(prefix) if path==p.with_suffix('.png') else op(path,*a,**k)))
    stack.enter_context(mock.object(Path,'is_file',lambda path: path in texts or exists(path)))
    return stack,p,m,receipt,texts[launch],tables[p.parent/'flight.csv'][0]


def check_selector(scene):
    policy=decode.policy
    require(policy.digest(scene)==policy.FROZEN,'frozen selector')
    rejects(policy.digest,scene.replace('quality == 1','quality == 3',1))
    rejects(policy.digest,scene+'\nfn use_daylight(')
    for bad in (0,3,True,'1',1.0):
        rejects(policy.expected,policy.FROZEN,bad,0,True)
    rejects(policy.expected,'unknown',1,0,True)
    rejects(policy.expected,policy.FROZEN,1,0,1)
    cases=0
    for enabled_day,enabled_night in ((False,False),(True,False),(False,True),(True,True)):
        # In-memory strings only. Do not install edited selectors in an app.
        src=scene.replace('v.quality == 1','matches!(v.quality, 1 | 2)',int(enabled_day))
        src=src.replace('&& quality == 1','&& matches!(quality, 1 | 2)',int(enabled_night))
        key=policy.digest(src)
        for q in (1,2):
            for period in range(4):
                for full in ((True,False) if period==3 else (True,)):
                    night=period==3 and (q==1 or enabled_night)
                    lib=(period+2 if period<2 and (q==1 or enabled_day) else 4 if night and full else 1)
                    mix=night and not full
                    for plane in ('D',*pair.PLANES):
                        stack,p,m,r,launch,row=fixture(plane,period,q,lib,mix,key)
                        with stack:
                            if period==3 and not full and not mix:
                                # Native hardware may be active with only town PSO loaded.
                                libs=r['lab']['libs']
                                libs['nocturnal'].update(loaded=False,origin='-',sha256='')
                                libs['night'].update(loaded=True,origin='GP',sha256=decode.hash_for(plane,5))
                                r['lab']['seal']=r['seal']=decode.seal(r['lab'])
                            out=decode.validate(p,m,key)
                            require(out['town']==(5 if mix else lib) and out['quality']==q,'selection')
                            if key!=policy.FROZEN:
                                rejects(decode.validate,p,m)
                            r['inputs']['selection'][0]=not r['inputs']['selection'][0]
                            rejects(decode.validate,p,m,key)
                            cases+=1
    print('CPU',cases,'cold selector fixtures: 50 frozen, 150 hypothetical only with independent pin; inverse flags rejected')
    for period,q,lib,mix in ((1,2,3,False),(1,1,1,False),(3,1,1,False),(2,2,4,False)):
        stack,p,m,*_=fixture('D',period,q,lib,mix,policy.FROZEN)
        with stack:
            rejects(decode.validate,p,m)
    stack,p,m,r,launch,row=fixture('A-E',1,1,3,False,policy.FROZEN)
    with stack:
        state=r['inputs']; src=state['sources']; events=src['bindings']
        installed=src['installed']
        def negative(obj,k,bad):
            old=obj[k]
            obj[k]=bad
            rejects(decode.validate,p,m)
            obj[k]=old
        for obj,k,bad in ((launch,'build',220),(launch,'quality',True),(row,'quality','3'),
             (row,'quality','01'),(state,'quality',True),(state,'selector_sha256','f'*64),
             (launch,'args',[]),(launch,'args',launch['args']+['--gp219-new']),
             (launch,'args',['--quality','2']+launch['args'][2:]),
             (state,'town',5),(r,'town_sha256','f'*64),(r['lab']['libs']['night'],'loaded',True),
             (r['lab']['libs']['nocturnal'],'loaded',1),(r,'same_command',False),
             (events['main']['static']['images'][0][1],5,123),
             (events,'mirror_readers',1),(events,'producers',[]),(events['draws'][1],'water',[]),
             (events['main']['ray'],'vehicle6',4),(events['main']['ray'],'paint7',368.0),
             (state['trace'],'vehicle_triangles',0),(installed,'serial',1),(installed,'content','c'*16),
             (state['mirror'],'generation',2),(state['shadow']['globals'],32,4),
             (state['foliage'],'casters',[[0,[4,5,6]],[0,[4,5,6]]])):
            negative(obj,k,bad)
        for obj,k in ((state,'selector_sha256'),(state['trace'],'vehicle_triangles')):
            old=obj.pop(k)
            rejects(decode.validate,p,m)
            obj[k]=old
        # The leaf texture was generated in the warm-up and reused by the
        # measured pass. No new slot 9 writer or producer, original key retained.
        for name in ('probe','main','mirror'):
            events[name]['attachments'][3][4]=False
        events['producers']=events['producers'][:1]
        decode.validate(p,m)
        negative(state['foliage'],'casters',[[0,[4,5,7]]])
    # Reproduce the archived compatibility boundary with a synthetic cold header.
    stack,p,m,r,launch,row=fixture('A-E',1,1,3,False,policy.FROZEN)
    with stack:
        del r['inputs']['selector_sha256']
        launch['build']=221
        decode.validate(p,m)
        launch['build']=222
        rejects(decode.validate,p,m)
    print('CPU selector, build, q, flags, fallback, vehicle table, same generation, cached leaf accepted / stale leaf rejected OK')


def archive():
    """Header + receipt + route only. Never read the entire attachment or compare RGB."""
    for group,shot in (('01-GP-d1q1','21'),('02-GP-d0q1','07')):
        root=D/'frames/b219/images/gpSurvey'/group
        p=root/'data/warmup'/(shot+'.gp219')
        with p.open('rb') as f:
            header=f.readline(512)
        fields=header.decode().split()
        require(fields[3:5]==['1',str(int(shot))] and fields[10:12]==['0','1']
                and not p.with_suffix('.gp219.json').exists() and
                fields[8]!=decode.hash_for('D',fields[7]),'219 header')
        print('ARCHIVE 219',fields[-1],shot,'legacy GP serial=1 cold=1, different library SHA, no receipt, header only')
    for group,period in (('01-GP-d1q1',1),('02-GP-d0q1',0)):
        same={}
        for plane in pair.PLANES:
            root=D/'frames/b221/images'/('ep'+plane.replace('-',''))/group
            complete=json.loads((root/'complete.json').read_text())
            require(not (root/'data/warmup').exists() and not any(k.startswith('data/warmup/') for k in complete['hashes']),'unexpected cold evidence')
            for name in ('run.json','data/nora219.json','data/flight.csv','data/nora.csv','data/route218.csv',
                         'data/Nora-01.gp219.json','data/Nora-04.gp219.json'):
                require(sha256((root/name).read_bytes()).hexdigest()==complete['hashes'][name],name)
            for shot,serial in ((1,211),(4,565)):
                p=root/'data'/f'Nora-{shot:02}.gp219'
                with p.open('rb') as f:
                    meta=decode.validate(p,decode.parse_header(f.readline(512),plane))
                require((meta['serial'],meta['shot'],meta['period'],meta['quality'],meta['nora'],meta['cold'])==
                        (serial,shot,period,1,1,0) and complete['run']==meta['run'],'221 receipt')
                ident=pair.identity(p,meta)
                require(ident==same.setdefault(shot,ident),'archived input mismatch')
            print('ARCHIVE 221',group,plane,meta['run'],'Nora-01/04 serial 211/565 cold=0 lib='+meta['library'],
                  'Nora-04 inputs',meta['inputs_sha256'][:16])
    print('ARCHIVE 8 Nora q1 runs, 16 header/receipt checks, 56 metadata hashes, 4-way input identity. No payload, color or performance conclusion.')


if __name__=='__main__':
    check_source_files()
    source=check_assembly()
    check_planes()
    check_words()
    check_decode()
    check_selector(source)
    archive()
