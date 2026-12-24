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
from tempfile import TemporaryDirectory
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
    sys.path.insert(0, str(D/'jobs/MSL/R1/M1'))
    import apply219
    manifest = json.loads((HERE/'fingerprints.json').read_text())
    for mode in ('split','on'):
        bases, targets, notes = apply219.build(patch.transform,D/'baseline/A1',mode,('reflectedHit',))
        require(not [n for n in notes if n['level']=='FAIL'], str(notes[:5]))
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
        rejects(patch.transform,a)
        require(patch.transform(a,'off')==a,'off changed frozen raster/post')
    print('five GP libraries match frozen fingerprints; exact 218 kernel after stripping observations')


def check_hosts():
    def tool(name):
        return runpy.run_path(str(D/'jobs'/name/'patch.py'))
    i1,i2,v1,v3,c3=(tool(k) for k in ('01/R1/I1','01/R1/I2','05/R1/V1','05/R1/V3','01/R1/C03'))
    base=D/'baseline/src218/graphics/src/apple'
    f={n:(base/n).read_text() for n,_,_ in patch.host_edits()}
    f['trial.rs']=i2['trial'](f['trial.rs'])
    _, f['scene.rs']=v1['transform']((base/'geometry.rs').read_text(),f['scene.rs'])
    f['render.rs']=i2['render'](f['render.rs'])
    for n in ('mod.rs','render.rs'):
        f[n]=i1['transform'](n,f[n])
    for rel,old,new in c3['_edits']():
        n=Path(rel).name
        if n in f:
            f[n]=patch.one(f[n],old,new)
    def third(files):
        hooks=v3['hooks'](files['mod.rs'],files['scene.rs'],files['render.rs'])
        _,hooks['scene.rs']=v3['tap']((D/'jobs/05/R1/V1/v219.rs').read_text(),hooks['scene.rs'])
        return {**files,**hooks}
    a=patch.host_sources(f)
    b=patch.host_sources(third(f))
    require(set(b)==set(third(a)), 'V3/G1 hook composition')
    rejects(patch.host_sources,a)
    rejects(patch.apply,D/'baseline/src218')
    for name,text in b.items():
        fmt=os.environ.get('FMT','rustfmt')
        cmd = [fmt,'--edition','2021','--config','skip_children=true','--emit','stdout']
        subprocess.run(cmd,input=text.encode(),stdout=subprocess.DEVNULL,check=True)
        print('Rust parse',name,patch.sha256(text.encode()).hexdigest()[:16])
    s=b['scene.rs']
    require(s.index('GP219 opaque')<s.index('let e = pass("Survey and flight"'), 'replay ordering')
    require('gp.ready.set(measured && gp.requested.get()' in s and 'gp.requested.get() && measured' in s,'missing capture gate')
    require('GP219 requires an RT photo trial' in b['trial.rs'] and
            'matches!(mode, "photos" | "nora-photos")' in b['trial.rs'], 'unsafe modes')
    require('targets.ready.replace(false)' in b['gp219.rs'] and 'MTLCommandBufferStatus::Completed' in b['gp219.rs'], 'unsafe read')
    for k,vs in patch.PSO.items():
        require(b['pipeline.rs'].count(f'"{vs}", "{patch.FRAG[k]}"') >= 2, 'PSO pair '+k)
    nora=(D/'jobs/01/R1/I2/duo-nora.py').read_text()
    flight=i2['flight']((D/'baseline/src218/platform/Apple/duo-flight.py').read_text())
    v3host=runpy.run_path(str(D/'jobs/05/R1/V3/host_hooks.py'))['forward']
    for order in ((host_hooks.forward,v3host),(v3host,host_hooks.forward)):
        left,right=nora,flight
        for fn in order: left,right=fn(left,right)
        compile(left,'nora','exec')
        compile(right,'flight','exec')
        rejects(host_hooks.forward,left,right)
    print('I2/I1/V1/C03, V3 before or after GP: anchors, host composition, timing exclusion, duplicate rejection OK')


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
    print('decoder: 20 synthetic lanes, exact weight, non-emission, first/valid/accepted differences, 9 invalid payloads OK')


def check_metadata():
    sha=json.loads((HERE/'fingerprints.json').read_text())['3']['on']
    header=f'GP219v1 1536 1081 565 4 1 16.80000 3 {sha} abcdef0123456789 1 0 gp-fixture\n'
    m=decode.parse_header(header.encode())
    for bad in (header.replace(sha,'a'*64),header.replace('1536','1280'),header.replace('1 0 gp','1 1 gp')):
        rejects(decode.parse_header,bad.encode())
    # Exercise the same frame/route/specialization checks without creating images.
    with TemporaryDirectory(dir=HERE/'tmp') as raw:
        root=Path(raw)
        east=root/'GP-East'
        east.mkdir()
        entry=east/'frame-0550.gp219'
        m.update(serial=550,t='16.30000')
        header=header.replace(' 565 ', ' 550 ').replace('16.80000','16.30000')
        lines={
            'flight.csv':('id,period,t,status,rt,interrupted,low_power,mist_test,full_mirror,weather,quality,w,h,out_w,out_h,fx,streaming',
                          '04,1,16.30000,4,1,0,0,0,0,0,1,1536,1081,2853,2007,1,0'),
            'route218.csv':('serial,arm,requested,actual,library_origin,library,library_sha256,resources,planar',
                            f'550,GP,GP,GP,GP,3,{sha},abcdef0123456789,1'),
            'nora.csv':('serial,id,t,aircraft,shot','550,04,16.30000,Arc07,0'),
        }
        for name,(heading,row) in lines.items():
            (root/name).write_text(heading+'\n'+(row+'\n')*690)
        (root/'nora219.json').write_text(json.dumps(dict(run='gp-fixture',mode='nora-photos',
                                            lab=dict(resources=m['resources'],actual='GP'))))
        require(decode.validate(entry,m)['quality']==1,'valid GP frame refused')
        for k,v in (('run','wrong'),('resources','a'*16),('serial',551),('period',0),('t','16.30001'),('library','1')):
            rejects(decode.validate,entry,{**m,k:v})
        pixels = word(32,9,10,11,12,13,15,16,win=2,n=1,weight=.5) + word(0)*(1536*1081-1)
        entry.write_bytes(header.encode() + payload(pixels))
        meta,totals=decode.decode(entry)
        require(totals[32]['winner_city']==1 and totals[32]['weight_sum']==.5 and
                totals[0]['visible']==1536*1081-1,'full-size payload')
        corrupt=payload(word(0))
        rejects(decode.summarize,io.BytesIO(corrupt[:-1]+bytes([corrupt[-1]^1])),1,1)
        # In-memory A comparison. Only camera metadata, no synthetic visual.
        ref=root/'paired'
        ref.mkdir()
        af,gt=decode.read_csv(root/'flight.csv'),decode.read_csv(root/'nora.csv')
        for field in ('scene','x','y','z','speed','mach','bank','yaw','pitch'):
            af[549][field]='0'
        for field in ('cx','cy','cz','gear','throttle','planar'):
            gt[549][field]='0'
        ar=decode.read_csv(root/'route218.csv')
        aa=[{**item,'arm':'A','actual':'A','requested':'A','library_origin':'A',
             'library_sha256':patch.DIGESTS[2]} for item in ar]
        tables={'flight.csv':af,'nora.csv':gt,'route218.csv':aa}
        orig=decode.read_csv
        def table(path):
            return tables[path.name] if path.parent==ref else orig(path)
        app_info=dict(build='219',gpu='fixture',os='fixture',model='fixture',mode='nora-photos',quality=1,period=1)
        for folder in (root,ref):
            (folder/'nora219.json').write_text(json.dumps(app_info))
        with mock.object(decode,'read_csv',table):
            require(decode.compare(entry,meta,ref)=='pose_only','pose check')
            aa[549]['resources']='stale'
            rejects(decode.compare,entry,meta,ref)
        files=decode.select(root,True)
        require(len(files)==30 and files[15].name=='Nora-04.gp219','east numbering')
    print('q1 synthetic 1536x1081 payload + CRC verified; corrupted CRC rejected')
    print('metadata: wrong hash, size, warmup, stale resource, frame, period, arm/library, route and mismatched A rejection OK')


if __name__=='__main__':
    check_metal()
    check_hosts()
    check_decode()
    check_metadata()
