"""Read-only 211/216 preflight for the survey harness. No builds or GPU calls.
With --checked DIR also test Arc49/Checked seven-library ABI and specialization.
With --raw CSV check quality/library dispatch on 01..56 survey rows (not landing).
"""
import argparse
import ast
from collections import Counter
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import struct

HERE = Path(__file__).resolve().parent
D = HERE.parents[1]
H = D.parent / 'Materials211'
NAMES = ('apple', 'hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night', 'post')
RT = set(NAMES) - {'apple', 'post'}

def require(ok, *reason):
    if not ok:
        raise ValueError(' '.join(str(x) for x in reason))

def manifest(path):
    return {name.removeprefix('./'): digest for digest, name in
            (line.split('  ', 1) for line in path.read_text().splitlines())}

def compare_inputs():
    a, b = (manifest(d / 'frozen.sha256') for d in (H,D))
    selected = ('graphics/shaders/', 'graphics/src/', 'graphics/assets/', 'crates/sky-world/',
                'crates/sky-sim/', 'crates/sky-aero/', 'crates/sky-view/',
                'graphics/external_aircraft.rs', 'graphics/native_shaders.rs', 'graphics/build.rs', 'graphics/Cargo.toml')
    files = sorted(f for f in a.keys() | b.keys() if f.startswith(selected))
    result = {key:[] for key in ('added','changed','removed')}
    for f in files:
        if a.get(f) == b.get(f): continue
        result['changed' if f in a and f in b else 'added' if f in b else 'removed'].append(f)
    result['matching_manifest_entries'] = len(files)-sum(map(len,result.values()))
    paths = ['src/apple/'+fn for fn in ('route.rs','trace.rs','frame.rs','pipeline.rs','geometry.rs','ray.rs',
                                       'lighting.wgsl','reflected_hit.metal','intersection.metal')]
    paths += ['src/session.rs','shaders/scene.wgsl','shaders/waves.wgsl','shaders/reflections.wgsl']
    result['verified_equal'] = {}
    for rel in paths:
        f = 'graphics/' + rel
        hashes = [sha256((d/'frozen'/f).read_bytes()).hexdigest() for d in (H,D)]
        require(hashes == [a[f],b[f]] and a[f]==b[f], f)
        result['verified_equal'][rel] = b[f]
    return result

def migration():
    # The SEA source is data only. Inspect anchors without applying any patch.
    history = D.parents[1]/'Workspace/SkyArcEngine/bench/render025'
    patch = history/'SEA/patch.py'
    tree = ast.parse(patch.read_text())
    anchors = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign)
                   and getattr(node.targets[0],'id',None)=='ANCHORS')
    old, new = [(d/'frozen/graphics/src/apple/scene.rs').read_text() for d in (H,D)]
    counts=[new.count(before) for before,after in anchors]
    require(counts==[1,1,1] and new.count('cover: super::mirror_crop::Cover::new(heights),')==1,'SEA drift')
    for start,end in [('fn use_daylight(', 'fn night_town_requires_a_matching_main_flight_frame('),
                      ('    pub fn encode(', 'fn layer_crop(')]:
        block=lambda s:s[s.index(start):s.index(end)]
        require(block(old)==block(new),start,'dispatch or encoder drift')
    scene=(H/'proof/M03stable/src/graphics/shaders/scene.wgsl').read_bytes()
    markers=[b'terra_hills(s,terra_none(),footprint)',b'if base&&dist>=5180.',b'let footprint=max(.01,length(fwidth(s.local)));']
    require(all(m in scene for m in markers),'M03stable references')
    return {'SEA_anchor_counts':counts,'SEA_patch_sha256':sha256(patch.read_bytes()).hexdigest(),
            'M03stable_scene_sha256':sha256(scene).hexdigest(),'identical_selector_and_encoder':True}

def api(src):
    # Capture every resource per entry point, including slot 20 (sizes).
    functions = re.findall(r'^(vertex|fragment|kernel)\s+\S+\s+(\w+)\((.*?)^\) \{',src,re.M|re.S)
    names = re.findall(r'^(?:vertex|fragment|kernel)\s+\S+\s+(\w+)\(',src,re.M)
    require([f[1] for f in functions] == names and names, 'entry parsing',names)
    return {(kind,name):re.findall(r'(\w+) \[\[(texture|sampler|buffer)\((\d+)\)\]\]',args)
            for kind,name,args in functions}

def rt_invariants(s, name):
    expected = (5,1,1,2,1,1,0) if name in RT else (0,)*7
    markers = ('tracer.intersect(', 'opaque.intersect(', 'intersection_query<triangle_data>',
               'accept_any_intersection(true)', 'forced_opacity::non_opaque',
               'distance == closest && candidate < index', 'commit_triangle_intersection(')
    observed = tuple(s.count(k) for k in markers)
    require(observed==expected,name,observed)
    for key in ('nativeScene','nativeRelief','nativeVehicle'):
        require(('primitive_acceleration_structure '+key in s)==(name in RT),name,key)
    require('flight_hit(' not in s and 'relief_hit(' not in s,name,'software')
    return observed

def libraries(source,arc49,reference=None,pin=None):
    result, abi, text = {}, {}, {}
    for name in NAMES:
        file = source/(name+'.metal')
        data = file.read_bytes()
        digest = sha256(data).hexdigest()
        if pin is not None:
            require(digest==pin[file.name],'SHA',file)
        s = text[name] = data.decode()
        keys = abi[name] = api(s)
        paint = ('optional_skin','texture','12')
        users = [fn for (_,fn),slots in keys.items() if paint in slots]
        require(users==(['air_fs','skin_fs'] if arc49 and name!='post' else []),file,'paint',users)
        if reference is not None:
            without_paint = {k:[p for p in v if p!=paint] for k,v in keys.items()}
            require(without_paint == reference[name] or keys==reference[name],file,'resource ABI drift')
        result[name] = dict(sha256=digest,entries=len(keys),bindings=sum(map(len,keys.values())),paint=users,
                            sample_sites=s.count('.sample('),fwidth_sites=s.count('fwidth('),
                            rt=rt_invariants(s,name))
    clear = text['daylight']
    for field,replacement,n in [('g.sun.w','0.24f',35),('g.climate.x','0.0f',40),('g.atmosphere.x','0.0f',7)]:
        require(clear.count(field)==n,'unexpected daylight count',field)
        clear = clear.replace(field,replacement)
    require(clear==text['clear_dusk'],'clear_dusk substitution mismatch')
    return result,abi

def mesh(path):
    # Header and layout from world.rs::decode_parts. Skip unused vertex data.
    with path.open('rb') as f:
        magic,n=struct.unpack('<8sI',f.read(12))
        require(magic==b'ARC09M01',path)
        for group in range(n):
            idx,nv,ni=struct.unpack('<III',f.read(12))
            require(idx==group and ni%3==0,path,idx)
            offset=f.tell()
            yield group,nv,ni//3,f,offset
            f.seek(offset+nv*44+ni*4)
        require(f.tell()==path.stat().st_size,path,'length')

def aircraft(root,arc49):
    # Only enumerate the triangles submitted as a proxy, never rasterize.
    assets = root/'frozen/graphics/assets'
    prefix = 'arc49' if arc49 else 'arc09'
    files = [prefix+'.mesh',prefix+'-lod1.mesh',prefix+'-lod2.mesh',
             'external-aircraft-outfit.mesh' if arc49 else 'outfit.mesh']
    counts = {}
    hashes = manifest(root/'frozen.sha256')
    for fn in files + (['external-aircraft-cabin.mesh','external-aircraft.rgba8'] if arc49 else ['cabin.mesh']):
        require(sha256((assets/fn).read_bytes()).hexdigest()==hashes['graphics/assets/'+fn],fn,'asset SHA')
    parts,accept,invalid = Counter(),Counter(),Counter()
    near = 0
    for kind,fn in enumerate(files):
        groups = []
        for group,nv,nt,f,offset in mesh(assets/fn):
            groups.append(nt)
            if kind==0 or (kind==1 and group<3) or (kind==2 and group>=3):
                continue
            vertices=list(struct.iter_unpack('<3f28xf',f.read(nv*44)))
            for i,j,k in struct.iter_unpack('<III',f.read(nt*12)):
                a,b,c=vertices[i],vertices[j],vertices[k]
                part=int(a[3])
                if kind==3 and part not in ((1,9,14) if arc49 else (9,14)):
                    continue
                parts[part]+=1
                abx,aby,abz=b[0]-a[0],b[1]-a[1],b[2]-a[2]
                acx,acy,acz=c[0]-a[0],c[1]-a[1],c[2]-a[2]
                area2=(aby*acz-abz*acy)**2+(abz*acx-abx*acz)**2+(abx*acy-aby*acx)**2
                # Float64 estimate of trace::solid, flag values close to the f32 cutoff.
                near += int(0.99e-10 < area2 < 1.01e-10)
                if not math.isfinite(area2) or area2<=1e-10:
                    invalid[part]+=1
                    continue
                require(part in (*range(10),14,15,20),fn,part)
                gid=1+int(a[0]>0) if part==15 else part if 3<=part<=8 else 0
                accept[gid]+=1
        counts[fn]=groups
    total=sum(accept.values())
    return dict(groups=counts,full_no_gear=sum(counts[files[0]][:3]),full_all=sum(counts[files[0]]),
                medium_no_gear=sum(counts[files[1]][:3]),medium_all=sum(counts[files[1]]),
                outfit=sum(counts[files[3]])+(0 if arc49 else 36),
                proxy_by_part=dict(parts),proxy_total=sum(parts.values()),proxy_no_gear=sum(parts.values())-sum(parts[i] for i in range(3,9)),
                area_near_threshold=near,invalid_area_by_part=dict(invalid),
                AS_estimate_by_group={g:accept[g] for g in range(9)},AS_estimate=total,
                vehicleColors_bytes_estimate=(total+18)*16)

def example27():
    """Float64 illustration of the leaf key; use frame::leaf_center for f32 truth."""
    route=(D/'frozen/graphics/src/apple/route.rs').read_text()
    period=(D/'frozen/graphics/src/world/lighting/period.rs').read_text()
    require("[-0.46, 0.162, -1.]" in period and
            "Vec3::new(2910., 580., -1170. - 184. * t)" in route and
            "let eye = rot * Vec3::Z * 36." in route, 'check 27 constants')
    dot=lambda a,b:sum(x*y for x,y in zip(a,b))
    normalize=lambda x:tuple(c/math.sqrt(dot(x,x)) for c in x)
    x,y,z=sun=normalize((-.46,.162,-1.))
    a,b,c=right=normalize((-z,0,x))
    up=(b*z-c*y,c*x-a*z,a*y-b*x)
    def pose(t):
        h,p=math.radians(8),math.radians(22)
        eye=(2910+36*math.sin(h)*math.cos(p),580+36*math.sin(p),
             -1170-184*t+36*math.cos(h)*math.cos(p))
        projected=[dot(axis,eye) for axis in (right,up,sun)]
        return dict(eye=eye,projected=projected,centers={str(step):[round(r/step)*step for r in projected]
                                                          for step in (12,120)})
    return {'t=2.5':pose(2.5),'t=2.5+1/30':pose(2.5+1/30)}

def survey(csv_path):
    # Survey profile only; leg-specific modes such as landing use other period IDs.
    counts=Counter()
    with csv_path.open() as f:
        for row in csv.DictReader(f):
            i,q,w,v = (int(row[k]) for k in ('id','quality','weather','vis'))
            require(1<=i<=56 and q in (1,2) and 0<=w<=2 and 0<=v<=3,csv_path,row)
            period=(i-1)//14
            expected = 'hardware' if q==2 else ('daylight','daylight' if w or v else 'clear_dusk',
                                                  'hardware','nocturnal')[period]
            require(row['lib']==expected,csv_path,row,'expected',expected)
            counts[f'q{q}/p{period}/{w},{v}/{expected}']+=1
    require(counts,'empty survey',csv_path)
    return dict(counts)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checked',type=Path)
    parser.add_argument('--raw',type=Path,action='append',default=[])
    args=parser.parse_args()
    result={'inputs':compare_inputs(),'migration':migration()}
    old,old_api=libraries(H/'baseline',False,pin=manifest(H/'A1.sha256'))
    new,new_api=libraries(D/'baseline',True,old_api,manifest(D/'A1.sha256'))
    require(new['post']==old['post'],'post drift')
    result['libraries']={'210_for_211':old,'216_for_217':new}
    try:
        libraries(H/'proof/M03stable',True,new_api)
    except ValueError as error:
        require('paint' in str(error),'unexpected rejection',error)
        result['negative_control_old_M03stable']=str(error)
    else:
        raise ValueError('legacy M03stable passed Arc49 preflight')
    if args.checked:
        checked,b_api=libraries(args.checked,True,new_api)
        require(b_api==new_api and checked['post']==new['post'],'Checked ABI/post drift')
        require(checked['hardware']['sha256']!=new['hardware']['sha256'],'no Checked hardware change')
        result['libraries']['checked']=checked
    result['aircraft']={'210_for_211':aircraft(H,False),'216_for_217':aircraft(D,True)}
    result['leaf_example_27']=example27()
    result['historical_rows']={n:survey(H/'run'/n/'raw.csv') for n in
                               ('AA-photo-1','M03-weather-1','Checked-photo-2','Checked-weather-2')}
    result['other_rows']={str(fn):survey(fn) for fn in args.raw}
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    main()
