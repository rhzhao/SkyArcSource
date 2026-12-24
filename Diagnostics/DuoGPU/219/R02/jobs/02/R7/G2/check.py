"""G2 R7 — only static assembly and CPU-fixture extraction in this folder."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import struct
from unittest.mock import patch as substitute
import patch
import audit
import hit_pair


def reject(call,*args,**kwargs):
    try:
        call(*args,**kwargs)
    except ValueError:
        return
    raise AssertionError(f'invalid input accepted by {call.__name__}')


def function(s, name):
    key=' '+name+'(\n'
    assert s.count(key)==1
    i=s.index(key)
    return s[s.rindex('\n',0,i):s.index('\n}',i)+2]


def check_sources():
    import assemble
    for name,txt in assemble.programs().items():
        assert Path(name).read_bytes()==txt.encode()
    assert patch.apply(None)==[]
    assert not hasattr(patch,'trace_source') and not hasattr(patch,'diagnostic')
    p=Path('patch.py').read_text()
    assert not any(token in p for token in ('trace.rs','m3_scene_hit','g2KnownValid','inject('))
    registry=Path('source.rs').read_text()
    for base,rec in patch._parent()['targets'].items():
        assert base in registry and rec['sha'] in registry
    files=sorted((patch.BASE/'baseline/A1').glob('*.metal'))
    assert len(files)==7
    for file in files:
        src=file.read_bytes().decode()
        for mode in ('off','split','on'):
            assert patch.transform(src,mode)==src==patch.transform(src)
            reject(patch.transform,src+' ',mode)
        reject(patch.transform,src,'skip')
        if file.stem in ('apple','post'):
            reject(patch.replay_source,src)
            reject(patch.glass_source,src)
            continue
        target=patch.glass_source(src)
        for f in ('reflectedHit','nativeHit','nativeAny','airHit','reliefHit','reliefAny',
                  'scene_ray','flying','city_query','city_ray','material','terrainReturn','water_radiance','sea_fs'):
            assert function(src,f)==function(target,f), f
        assert src.replace(function(src,'city_reflection'),'')==target.replace(function(target,'city_reflection'),'')
        reject(patch.glass_source,target)
        reject(patch.replay_source,target+' ')
        reject(patch.replay_source,src,'skip')
        assert 'if (_e44.w < 0.5)' in function(src,'city_query')
        assert '(_e15.w < 0.0)' in function(src,'reefHit')
        assert 'surfaceColors[static_cast<uint>(index_2)]' in function(src,'material')
        assert 'limit_2, 0.11, nativeScene' in function(src,'city_query')
        assert 'r.min_distance = rayBias_3;' in function(src,'reflectedHit')
        assert 'metal::max(rayBias_3, hit.distance - 0.002f)' in function(src,'reflectedHit')
        assert 'r.min_distance = rayBias;' in function(src,'airHit')
        air = function(src,'air_intersection')
        assert 'start_1 = metal::max(0.0,' in air and 'span_2, 0.035, nativeVehicle' in air
        assert 'd_9 = start_1 + _e87.x;' in air
        assert 'metal::max(rayBound, rayBias + 0.001f)' in function(src,'airHit')
        assert 'float span_2 = metal::min(center_4 + 15.0, best_1.d) - start_1;' in air
        assert 'if (span_2 <= 0.035)' in air
        assert 'best_2 = _e110;' in function(src,'flying')
        assert 'metal::max(rayBound_4, rayBias_4 + 0.001f)' in function(src,'reliefHit')
        scene = function(src,'scene_ray')
        assert 'Bounce hit_3 = Bounce {12600.0,' in scene
        assert 'float limit_6 = metal::min(reach_5, _e41);' in scene
        assert 'hit_3 = Bounce {_e43.d,' in scene and 'float _e70 = hit_3.d;' in scene
        stages = ('metal::mix(500.0, 1100.0', '_e43.d < limit_6', 'float _e65 = hit_3.d;',
                  '_e65 > 6.0', 'reliefHit(p_20, r_3, _e70, 6.0', 'hit_3 = _e89;')
        offsets = [scene.index(token) for token in stages]
        assert offsets == sorted(offsets)
        orig=function(src,'reflectedHit')
        on,off=patch.replay_source(target),patch.replay_source(src,'off')
        assert function(off,'reflectedHit')==orig and 'gb219Proposal' not in off
        body=function(on,'gb219ReflectedHit')
        curr=iter(body.splitlines())
        assert all(any(line==c for c in curr) for line in orig[orig.index('    using namespace'):].splitlines())
        assert body.count('query.reset(')==body.count('query.next()')==1
        assert 'query.commit' not in on and body.count('return ')==2
        for s in ('hit.distance - 0.002f','hit.distance + 0.002f','forced_opacity::non_opaque',
                  'distance == closest && candidate < index','gbAudit.z = metal::min(',
                  'id != none && id >= sizes.x','r.stamp.x != sizes.z','r.stamp.y != proof.y',
                  'sizes.y != 16u * sizes.x','g.x != sizes.z'):
            assert s in on, s
        assert 'device metal::float4 const* surfaceColors' in on and 'table[id >> 6u]' in on
        print(file.stem,'GC3',sha256(target.encode()).hexdigest())
    print('PASS 5 frozen source paths: city/air biases, retained distance > 6 before terrain, terrain replaces')
    print('PASS 5 libraries: raw material index, city <0.5 rejection, reef <0.0 predicate')
    print('PASS 7 libraries x 3 modes + default / drift / no host / 5 A-GC3 pairs / original traversal and flying, scene, water, terrain, city and six kernels / full replay pair and minimal delta')


def check_audit():
    m=audit.MISS
    def paired(*rows):
        return (b''.join(audit.ROW.pack(*r,17,17,211,5) for r in rows),
                b''.join(audit.ROW.pack(0,0,0,0,*r[4:],17,17,211,5) for r in rows))
    six=0x40c00000
    args=dict(trace_gen=17,frame=211,count=1)
    rows=[(m,0,m,0,m,six,0,0),(2,six,m,5,2,six,356,1),
          (3,six,0,12,0,six,457,2),(4,six,m,6,4,six,456,3)]
    assert audit.audit(*paired(*rows),5,trace_gen=17,frame=211,count=4)['hits']==3
    fallback=paired((1,six,m,0,1,six,356,0))
    assert audit.audit(*fallback,5,**args)['no_table_hits']==1
    reject(audit.audit,*fallback,5,require_table=True,**args)
    for row in [(1,six,0,28,0,0x40800000,356,0),(3,six,0,13,0,six,457,0),(1,six,2,6,1,six,356,0),
                (1,six,m,21,1,six-1,356,0),(1,six,m,32,1,six,356,0),
                (1,six,m,7,1,six,356,0),(1,six,m,4,1,six,356,1),
                (5,six,m,4,5,six,356,0)]:
        reject(audit.audit,*paired(row),5,**args)
    raw,ref=fallback
    reject(audit.audit,raw,ref[:-1],5,**args)
    reject(audit.audit,raw,ref,5,trace_gen=18,frame=211,count=1)
    reject(audit.audit,raw,ref,5,trace_gen=17,frame=212,count=1)
    stale=raw[:36]+struct.pack('<I',16)+raw[40:]
    reject(audit.audit,stale,ref,5,**args)
    print('PASS no-table A / strict proof / foreign ID / t ULP / malformed / bounds / stale generation and frame')


def check_pair():
    def lab(full, town):
        return {'nocturnal':{'loaded':full}, 'night':{'loaded':town}}
    assert hit_pair.night_library(lab(True,False))==4
    assert hit_pair.night_library(lab(False,True))==5
    for bad in ({},None,lab(True,True),lab(False,False),lab(1,False),lab(False,None)):
        reject(hit_pair.night_library,bad)
    # Validate the real source dimensions before reducing pixels in the CPU fixture.
    for q, shape in ((1,(1536,1081)), (2,(2853,2007))):
        pose = fixture()
        pose.update(quality=q, width=shape[0], height=shape[1], library=3, town=3,
                    selection=[True, True, False, False])
        hit_pair.verify_pose(pose)
        reject(hit_pair.verify_pose, dict(pose, quality=3-q))
    with substitute.dict(hit_pair.SIZES, {1:(1,1), 2:(1,1)}):
        tiny_planes()


def fixture():
    return dict(width=1,height=1,camera=[1.,1.,2.],snapshot='g4',published={k:'g4' for k in hit_pair.EFFECTS},
           period=1,quality=1,serial=565,package='fixture',resources='data',weather=0,
           shot=4,nora=True,trace='t4',build=221,inputs_sha256='a'*64,city_triangles=45,
           terrain_triangles=23,vehicle_triangles=14,loaded_night=4)


def raw_observation(planes, records, p, empty=False):
    # R4 wire-format regression only. A well-formed aircraft hit remains a
    # valid aircraft word. It cannot establish city-on-glass coverage.
    hit_pair._ec_runs(planes, records, p)
    counts = Counter(hit_pair._kinds(planes, p))
    if counts[0] + counts[1] == p['width'] * p['height']:
        receipt = hit_pair.compare(planes, records, p, allow_empty_night=empty)
        assert receipt['status'] == 'NIGHT_NEGATIVE_ONLY' and not receipt['release']
    return dict(counts)


def tiny_planes():
    table=hit_pair.manifest()
    p=fixture()
    def data(k,prim=13,d=0x40c00000,tag=0x47800000,kind=5):
        return struct.pack('<II',(0xe0000000 if k.endswith('E') else 0xc0000000)|(kind<<24)|prim,
                           d if k.endswith('E') else tag)
    def compare(planes,corrupt=None,empty=False):
        records={k:dict(plane=k,pose=dict(p),variant='GC3',run='test-'+k,
                        library_sha256=table[k][str(p['library'])],town_sha256=table[k][str(p['town'])],
                        payload_sha=sha256(v).hexdigest()) for k,v in planes.items()}
        if corrupt: records['G-E'].update(corrupt)
        return raw_observation(planes, records, p, empty)
    planes={k:data(k) for k in hit_pair.KEYS}
    night={k:data(k,0,0,0,0) for k in hit_pair.KEYS}
    for q in [1,2]:
        for period,lib,town,sel in [(0,1,1,'0000'),(0,2,2,'1000'),(1,3,3,'1100'),
                                  (2,1,1,'0000'),(3,1,1,'0000'),(3,4,4,'0010'),(3,1,5,'0001')]:
            p.update(nora=period<2,shot=(4,4,32,46)[period],loaded_night=5 if town==5 else 4)
            p.update(period=period,library=lib,town=town,quality=q,selection=[c=='1' for c in sel])
            assert compare(planes)=={5:1}
            reject(compare,night)
            if period==3:
                for shot in (46,49):
                    p.update(shot=shot)
                    assert compare(night,empty=True)=={0:1}
                    reject(compare,{k:data(k,0,0,0,1) for k in hit_pair.KEYS},empty=True)
                    reject(compare,night,empty=1)
                with substitute.dict(hit_pair.SIZES, {q:(2,1)}):
                    p.update(width=2)
                    mixed={k:night[k]+data(k,0,0,0,1) for k in hit_pair.KEYS}
                    reject(compare,mixed,empty=True)
                    p.update(width=1)
                p.update(shot=48)
                reject(compare,night,empty=True)
                p.update(shot=46)
                if town in (4,5):
                    reject(hit_pair.verify_pose,dict(p,loaded_night=9-town))
            else:
                reject(compare,night,empty=True)
            reject(compare,planes,{'town_sha256':table['G-C'][str(town)]})
    reject(compare,{**planes,'G-E':data('G-E',prim=14)})
    reject(compare,{**planes,'G-E':data('G-E',d=0x40c00001)})
    reject(compare,{**planes,'G-C':data('G-C',tag=0x47800001)})
    for override in ({'library_sha256':table['A-E']['1']},{'run':'test-A-C'},
            {'pose':dict(p,camera=[1.,1.,3.])},{'variant':'G'},{'variant':'GI'},{'variant':'GH'},
            {'library_sha256':'74b9ef62a5ab8ed35ccc0992c059a4bdc612867a69bd81b374a8771264d37519'}):
        reject(compare,planes,override)
    for bad in (dict(prim=45),dict(d=0x7fc00000),dict(tag=0x47800001),
                dict(kind=6,prim=23,tag=0x3f800000),dict(kind=7),dict(kind=2,tag=0)):
        reject(compare,{k:data(k,**bad) for k in hit_pair.KEYS})
    assert compare({k:data(k,kind=6,tag=0x40400000) for k in hit_pair.KEYS})=={6:1}
    assert compare({k:data(k,kind=2,tag=0x48000000) for k in hit_pair.KEYS})=={2:1}
    for kind in (2,3,4):
        def air(prim):
            return {k:data(k,kind=kind,prim=prim,tag=0x48000000) for k in hit_pair.KEYS}
        assert compare(air(13))=={kind:1}
        reject(compare,air(14))
        reject(compare,air(0xffffff))
        p.update(vehicle_triangles=1<<24)
        assert compare(air(0xffffff))=={kind:1}
        p.update(vehicle_triangles=14)
    for key in p:
        reject(hit_pair.verify_pose,{k:v for k,v in p.items() if k!=key})
    for key in ('city_triangles','terrain_triangles','vehicle_triangles'):
        for value in (0,-1,True,1.0,(1<<24)+1):
            reject(hit_pair.verify_pose,dict(p,**{key:value}))
    for bad in (dict(trace=-1),dict(camera=[0,True,2]),dict(camera=[1,2,float('nan')]),
                dict(build=220),dict(nora=True),dict(nora=0),dict(shot=46.0),
                dict(loaded_night=0),dict(weather=None),dict(quality=True),dict(period=3.0),
                dict(selection=None),dict(selection=[False,False,False,1]),dict(library=4),
                dict(selection=[False]*4),dict(quality=3),dict(build=219),dict(inputs_sha256=''),
                dict(selection=[False,False,True,True]),dict(published={**p['published'],'indirect':'old'})):
        reject(hit_pair.verify_pose,{**p,**bad})
        reject(compare,planes,{'pose':dict(p,**bad)})
    print('PASS R4 build 220 / all missing keys / 3 aircraft slots at N-1,N,0xffffff / 24-bit bounds / 46,49 all no-ray only / full,mixed night loads and real quality sizes')
    print('PASS GC3 E/C raw format only: 5 library selections x 2 qualities / mixed town / night opt-in / old variants, same-color different ID, t and tag ULP, duplicate run, invalid limits, stale publication rejected')


if __name__=='__main__':
    check_sources()
    check_audit()
    check_pair()
