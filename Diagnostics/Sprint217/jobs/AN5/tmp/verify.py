"""AN5 read-only audit. Only reads the listed patches, reports and archived proof data. No imports of patch modules or builds."""
from pathlib import Path
import hashlib, ast, re, struct
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
K=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
Q=D/'stock/proof'
B=Q/'M03stable'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def value(node, env):
    if isinstance(node, ast.Name): return env[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add,ast.Mod)):
        a,b=value(node.left,env),value(node.right,env)
        return a+b if isinstance(node.op,ast.Add) else a%b
    if isinstance(node, ast.Dict): return {value(a,env):value(b,env) for a,b in zip(node.keys,node.values)}
    if isinstance(node,(ast.Tuple,ast.List)):return [value(a,env) for a in node.elts]
    return ast.literal_eval(node)
def edits(s,path):
    env={}
    for n in ast.parse(path.read_text()).body:
        if isinstance(n,ast.Assign): env[n.targets[0].id]=value(n.value,env)
    if s=='S01': return {env['REL']:[(env['OLD'],env['NEW'])]}
    if s=='S02':
        path,tag,old,new=env['EDITS']['glazing']
        return {path:[(old,new)]}
    if s=='S03':
        out={}
        for f,old,new in env['PARTS'].values():out.setdefault('graphics/shaders/'+f,[]).append((old,new))
        return out
    if s=='S04':return env['EDITS']
    if s=='S05':return {env['REL']:env['EDITS']['crag_fine_gate']}
    return {'graphics/shaders/scene.wgsl':[(env['OLD'],env['NEW'])]}
def inventory(d):
    return {p.relative_to(d).as_posix():sha(p) for p in (d/'graphics').rglob('*') if p.is_file()}
def msl_check(folder):
    expected={name:h for h,name in [line.split() for line in (folder/'SHA256SUMS').read_text().splitlines()]}
    assert len(expected)==7 and {p.name:sha(p) for p in folder.glob('*.metal')}==expected
    log=(folder/'generate.log').read_text()
    assert 'generate_211 ... ok' in log and 'test result: ok. 1 passed; 0 failed' in log
    d={name.split('.')[0]:(folder/name).read_text() for name in expected}
    t=d['daylight']
    counts=[]
    for token,repl in [('g.sun.w','0.24f'),('g.climate.x','0.0f'),('g.atmosphere.x','0.0f')]:
        counts.append(t.count(token)); t=t.replace(token,repl)
    assert d['clear_dusk']==t
    for k in ('daylight','clear_dusk','night','nocturnal','hardware'):
        src=d[k]
        for name in ('at_night','period_has','no_direct_sun'):
            body=src.split('\nbool '+name+'(\n',1)[1].split(') {\n',1)[1].split('\n}',1)[0].strip()
            if k in ('daylight','clear_dusk'):assert body=='return false;'
        assert tuple(src.count(a) for a in ('tracer.intersect(','opaque.intersect(','intersection_query<triangle_data>','accept_any_intersection(true)'))==(5,1,1,2)
        assert 'distance == closest && candidate < index' in src and 'forced_opacity::non_opaque' in src and 'commit_triangle_intersection(' not in src
        for name in ('nativeScene','nativeRelief','nativeVehicle'):
            assert 'primitive_acceleration_structure '+name in src and name not in d['apple']
    assert 'metal_raytracing' not in d['apple'] and 'intersection_query<' not in d['apple']
    print('  7/7 manifest files OK, archived generate_211 OK, daylight -> clear_dusk exact substitutions',counts,'5 RT library static checks OK')
    return d
# Compare complete MSL functions after a bijective renumbering of local compiler-generated suffixes within each function.
def canonical(body):
    names={}
    def repl(m):
        s=m[0]
        label=re.sub(r'_[0-9]+$','',s)
        if s.startswith('_e') and s[2:].isdigit():label='_e'
        group=names.setdefault(label,{})
        return label+'#'+str(group.setdefault(s,len(group)))
    return re.sub(r'\b(?:_e[0-9]+|[A-Za-z_]\w*_[0-9]+|foot|grain|relief)\b',repl,body)
def functions(src):
    return {m[1]:m[0] for m in re.finditer(r'^(?:(?:vertex|fragment|kernel) )?[a-zA-Z0-9_:<>]+ (\w+)\(\n.*?^\}',src,re.M|re.S)}
def protected(src):
    return [v.strip() for v in src.splitlines() if re.search(r'metal::(?:dfdx|dfdy|fwidth|discard_fragment)\(|noise_tex\.sample\(|twilight_map\.sample\(',v)]
base=inventory(B/'src')
print('Base M03stable, files',len(base))
bd=msl_check(B)
bf={k:functions(v) for k,v in bd.items()}
for key in ('clear_dusk','daylight'):
    print(' ',key,'parsed functions',len(bf[key]),'derivatives x,y,width,discard', [bd[key].count('metal::'+f+'(') for f in ('dfdx','dfdy','fwidth','discard_fragment')])
    assert all('metal::level(0.0)' in line for line in protected(bd[key]) if '.sample(' in line)
for i in range(1,7):
    s='S%02d'%i
    mix=Q/('Mix'+s)
    p=K/s/'patch.py'
    assert (mix/'authors.txt').read_text().split()==[sha(p),s]
    print(s,'patch',sha(p),'matches authors.txt. Original report',sha(D/'jobs'/s/'report.md'))
    src=inventory(mix/'src')
    e=edits(s,p)
    assert set(src)==set(base) and set(e)=={path for path,h in src.items() if h!=base[path]}
    for path,ch in e.items():
        data=(B/'src'/path).read_text()
        for a,b in ch:
            assert data.count(a)==1
            data=data.replace(a,b)
        assert data.encode()==(mix/'src'/path).read_bytes()==(mix/s/path).read_bytes()
        print(' ',path,base[path][:12],'->',src[path][:12],len(ch),'unique substitutions, byte match')
    md=msl_check(mix)
    assert md['post']==bd['post']
    changed={}
    for k,v in md.items():
        if k=='post':continue
        fs=functions(v)
        assert sorted(fs)==sorted(bf[k])
        assert protected(v)==protected(bd[k])
        delta=tuple(sorted(n for n,t in fs.items() if t!=bf[k][n] and canonical(t)!=canonical(bf[k][n])))
        changed.setdefault(delta,[]).append(k)
    print('  Derivative, discard, noise_tex and twilight_map sample lines identical (all 6), post identical')
    assert len(changed)==1
    assert set(next(iter(changed)))==set([None,['wall_finish'],['building_light'],['kovik_surface','landscape','wall_finish'],['district_road','runway','street_contact'],['crag_core','terra_ridge','landscape'],['landscape']][i])
    for delta,ks in changed.items():print('  MSL changes beyond local renumbering in',','.join(ks),'=',','.join(delta))
print('Finite FP32 example for S05, alternative polynomial evaluation only, NOT a GPU observation')
f=lambda x:struct.unpack('f',struct.pack('f',x))[0]
x=f(6-3*2**-21)
t=f(f(x-f(.7))/f(6-f(.7))); v=f(t*t)
a=f(v*f(3-f(2*t))); b=f(f(3*v)-f(f(2*t)*v))
def fine(s,bands,grain):
    return f(1+f(f(1-s)*f(f(f(.59)*f(bands-.5))+f(f(.34)*f(grain-.5)))))
print('foot,t,xx,Sguard,Sfinish',x,t,v,a,b)
print('fine(B, bands=grain=.125), fine(gated, neutral=.5)',fine(b,.125,.125),fine(b,.5,.5))
assert a==1 and b!=1 and fine(b,.125,.125)!=fine(b,.5,.5)
def alternative(lo,hi,x):
    # Inputs interior. Both polynomials are evaluated with explicit FP32 rounding.
    t=f(f(f(x)-f(lo))/f(f(hi)-f(lo)))
    assert 0<t<1
    v=f(t*t)
    return f(v*f(3-f(2*t))),f(f(3*v)-f(f(2*t)*v))
print('S06 conditional counterexample, independent guard and consumer rounding only, NOT hardware data')
a,b=alternative(.6,2.2,2.1999995708465576)
def turf(rake):
    return f(1+f(f(f(.34)*f(.25-.5))+f(f(f(.23)*f(rake-.5))*f(1-b))))
print('Sguard,Sconsumer,turf multiplier with flats=1,straw=.25,mulch=.5,rake=.125 vs neutral=.5:',a,b,turf(.125),turf(.5))
assert a==1 and b!=1 and turf(.125)!=turf(.5)
print('S04 stress only: a hypothetical polynomial exceeding [0,1], NOT an observed Metal result')
for lo,hi,x in ((.4,1.8,1.799999713897705),(.18,1.35,1.3499999046325684)):
    a,b=alternative(lo,hi,x)
    print('fp, factored S, expanded S, expanded near:',x,a,b,f(1-b))
    assert a==1 and b>1
print('Complete')
