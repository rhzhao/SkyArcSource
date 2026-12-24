"""AN4: text-only verification of exact inputs, deltas and rollback."""
from pathlib import Path
import hashlib,json,runpy
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
P=D/'stock/proof'
K=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
F=D/'stock/frozen/graphics/src/apple'
RT=('hardware','daylight','clear_dusk','nocturnal','night')
LIB=RT+('apple','post')
B='M03stable'
sources={}
def sha(data):
    return hashlib.sha256(data).hexdigest()
def segment(s,begin,end,after=''):
    start=s.index(begin,s.index(after))
    stop=s.index(end,start)
    return s[start:stop]
def reverse(text,base,key):
    if key.startswith('FGL'):
        def blocks(s,start):return segment(s,start,'    float _e95 = ','Bounce scene_ray(')
        old=blocks(base,'    if (!(water_1) || ')
        new=blocks(text,'/*FGL217*/')
        water=new.split('    if (water_1) {\n',1)[1].split('    } else {\n',1)[0]
        assert water==''.join('    '+x for x in old.splitlines(keepends=True))
        assert 'if (fgl_pending)' in new and new.count('building_light(')==2
        assert 'if (_e43.d < limit_6)' in new
        assert text.count(new)==1
        text=text.replace(new,old,1)
    if key in ('FGLearly','RQR'):
        start='__attribute__((noinline)) metal::float2 reflectedHit('
        old=segment(base,start,'metal::float4 material(')
        new=segment(text,('/*FGL217*/' if key=='FGLearly' else start),'metal::float4 material(')
        assert text.count(new)==1
        if key=='FGLearly':
            for a,b in [('    using namespace metal::raytracing;', '    auto hit = opaque.intersect'),('    r.min_distance = metal::max','    return metal::float2(closest, float(index));')]:
                assert segment(old,a,b) in new
            assert 'rayBias_3, nativeScene, false, nativeScene)' in new
        else:
            assert segment(old,'    using namespace metal::raytracing;','    intersector<triangle_data> opaque;') in new
            assert segment(old,'    intersection_params params;', '    float closest = hit.distance;') in new
            assert 'if (!found) return metal::float2(rayBound_3, -1.0f);' in new
        text=text.replace(new,old,1)
    return text
def validate(s):
    assert s['clear_dusk']==s['daylight'].replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')
    assert len(set(s[k] for k in RT))==5
    for k in RT:
        t=s[k]
        assert 'distance == closest && candidate < index' in t
        assert 'forced_opacity::non_opaque' in t and not 'commit_triangle_intersection(' in t
        assert t.count('tracer.intersect(')==5 and t.count('intersection_query<triangle_data>')==1
        assert t.count('accept_any_intersection(true)')==2
        assert t.count('city_ray(')==(6 if 'FGL217' in t and 'FGLProbe' not in t else 5) and t.count('scene_ray(')==4
        assert 'return false;' in segment(t,'bool no_direct_sun(', '\n}') if k in ('daylight','clear_dusk') else 'return false;' not in segment(t,'bool no_direct_sun(', '\n}')
        for n in ('nativeScene','nativeRelief','nativeVehicle'):
            assert 'primitive_acceleration_structure '+n in t and n not in s['apple']
    for name in ('at_night','period_has'):
        assert segment(s['daylight'],'\nbool '+name+'(', '\n}').split(') {\n')[1].strip()=='return false;'
        assert segment(s['nocturnal'],'\nbool '+name+'(', '\n}').split(') {\n')[1].strip()==('return true;' if name=='at_night' else 'return false;')
    for n in (*RT,'apple'):
        assert all(w not in s[n] for w in ['flight_hit(', 'relief_hit('])
    assert 'metal_raytracing' not in s['apple'] and 'intersection_query<' not in s['apple']
patch={x:runpy.run_path(str(K/x/'patch.py'))['apply'] for x in ('FGL','RQR')}
keys=['FGLlazy','FGLearly','RQR']
result={'pin':sha((P/B/'SHA256SUMS').read_bytes()),'manifests':{},'host':{},'mix':{}}
for name in [B]+['Mix'+k for k in keys]:
    path=P/name
    expected={b:a for a,b in (l.split() for l in (path/'SHA256SUMS').read_text().splitlines())}
    s={n:(path/(n+'.metal')).read_bytes().decode('utf-8') for n in LIB}
    assert expected=={n+'.metal':sha(t.encode()) for n,t in s.items()}
    result['manifests'][name]=expected
    validate(s)
    sources[name]=s
for key in keys:
    d=P/('Mix'+key)
    info=json.loads((d/'source.json').read_text())
    author=key[:3]
    assert Path(info['author'])==K/author/'patch.py' and sha((K/author/'patch.py').read_bytes())==info['author_sha']
    assert info['pin']==result['pin'] and info['key']==key and info['diagnostic'] and not info['release']
    result['mix'][key]={'meta':info,'checks':{}}
    for n in LIB:
        before=sources[B][n]; after=sources['Mix'+key][n]
        apply=patch[author]
        assert after==(apply(before,key[3:]) if author=='FGL' else apply(before))
        assert (after!=before)==(n in RT)
        if n in RT:
            assert reverse(after,before,key)==before
            for f in patch.values():
                try: f(after)
                except ValueError: pass
                else: raise AssertionError('non-baseline source accepted')
            for word in ('g.sun.w','g.climate.x','g.atmosphere.x','.sample(','.read(','[[buffer(','[[texture(','[[sampler('):
                assert before.count(word)==after.count(word)
            assert after.count('opaque.intersect(')==int(author=='FGL')
        result['mix'][key]['checks'][n]={'replay':True,'restores_baseline':True,'opaque_count':after.count('opaque.intersect('),'is_RT':n in RT}
    print(key,'7/7 bytes match applied result, 5/5 restored, 2/2 unchanged, specialized dusk OK, opaque.intersect=',sources['Mix'+key]['hardware'].count('opaque.intersect('))
for name in ['scene.rs','trace.rs','ray.rs','pipeline.rs','review.rs','route.rs','lighting.wgsl','reflected_hit.metal']:
    result['host'][name]=sha((F/name).read_bytes())
assert 'assert_eq!(source.matches("opaque.intersect(").count(), 1);' in (F/'pipeline.rs').read_text()
print('28/28 SHA256SUMS. Host opaque count requirement 1. No MSL compilation.')
print('M03stable manifest',result['pin'])
Path(__file__).with_name('integrity.json').write_text(json.dumps(result,indent=2)+'\n')
