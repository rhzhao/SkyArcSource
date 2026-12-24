"""Offline source generation and optional iOS-targeted standalone Metal compilation."""
from pathlib import Path
from hashlib import sha256
import argparse,json,os,re,shlex,subprocess
import numpy as np
import fixture
from x1 import validate,frozen_input
ROOT=Path(__file__).resolve().parent
M=ROOT/'metal'
A=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
F=A/'work/f230/graphics/src/apple/bench219/F/daylight.metal'
PIN='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
def digest(path):
    return sha256(path.read_bytes()).hexdigest()
def replace_once(s,a,b):
    if s.count(a)!=1: raise ValueError('anchor mismatch '+a)
    return s.replace(a,b)
def function(source,decl):
    if source.count('\n'+decl)!=1: raise ValueError(decl)
    start=source.index('\n'+decl)+1
    end=source.index('\n}',start)+2
    return source[start:end]

def wrappers(source):
    result=[]
    for name in ('air_fs','skin_fs','deck_fs','land_fs'):
        decl='fragment '+name+'Output '+name+'('
        original=function(source,decl)
        new=replace_once(original,decl,'fragment X1MRT x1_'+name+'(')
        new,n=re.subn(r'return '+name+r'Output \{ (\w+) \};',r'return X1MRT { \1, metal::uint4(0u) };',new)
        assert n and n==len(re.findall(r'\breturn\b',original))
        result.append(new)
    return '\n\n'.join(result)
def helpers(source):
    normal=function(source,'metal::float3 district_normal(')
    normal=replace_once(normal,'district_normal(','x1_normal(\n    metal::float3 x1dx, metal::float3 x1dy,')
    normal=replace_once(normal,'metal::dfdx(p_36)','x1dx')
    normal=replace_once(normal,'metal::dfdy(p_36)','x1dy')
    hills=function(source,'metal::float4 hills(')
    hills=replace_once(hills,'hills(','x1_hills(\n    metal::float3 x1dx, metal::float3 x1dy,')
    hills=replace_once(hills,'metal::fwidth(s_21.local)','(metal::abs(x1dx)+metal::abs(x1dy))')
    landscape=function(source,'inline metal::float4 f1_landscape(')
    landscape=replace_once(landscape,'f1_landscape(\n    Surface s_22,','x1_landscape(\n    Surface s_22, metal::float3 x1dx, metal::float3 x1dy,')
    landscape=replace_once(landscape,'district_normal(s_22.n,','x1_normal(x1dx,x1dy,s_22.n,')
    landscape=replace_once(landscape,'metal::fwidth(s_22.local)','(metal::abs(x1dx)+metal::abs(x1dy))')
    assert landscape.count('hills(s_22,')==2
    landscape=landscape.replace('hills(s_22,','x1_hills(x1dx,x1dy,s_22,')
    joined='\n\n'.join((normal,hills,landscape))
    assert not re.search(r'metal::(dfdx|dfdy|fwidth)\(',joined)
    assert joined.count('f1_forward(')==1 and 's_22.clip' not in joined
    return joined
def closure(source):
    # Textual call graph for this frozen shader source, not an optimizer report.
    fns={}
    for m in re.finditer(r'^(?:inline |__attribute__\(\(noinline\)\) )?[\w:]+ (\w+)\(\n',source,re.M):
        fns[m[1]]=source[m.start():source.index('\n}',m.start())+2]
    pending=['x1_landscape','place','unpack_survey']
    visited=set()
    while pending:
        h=pending.pop()
        if h in visited: continue
        visited.add(h)
        pending.extend(fn for fn in re.findall(r'\b(\w+)\(',fns[h]) if fn in fns)
    joined='\n'.join(fns[name] for name in sorted(visited))
    assert not re.search(r'metal::(dfdx|dfdy|fwidth)\(',joined)
    assert not re.search(r'\.clip\b',joined)
    sample_lines=[line.strip() for line in joined.splitlines() if '.sample(' in line]
    assert all('metal::level(' in line for line in sample_lines)
    return dict(functions=sorted(visited),explicit_level_samples=sample_lines)
def build(source):
    if sha256(source.encode()).hexdigest()!=PIN: raise ValueError('F digest drift')
    fs=function(source,'fragment facade_fsOutput facade_fs(')
    resources=fs[fs.index(', constant Globals&'):fs.index('\n) {')]
    args=re.search(r'f1_landscape\(_e4, (.+?)\);',fs).group(1)
    addon=(ROOT/'x1_template.metal').read_text()
    addon=replace_once(addon,'// @@OTHER_MRT@@',wrappers(source))
    addon=replace_once(addon,'// @@HELPERS@@',helpers(source))
    assert addon.count('@@ARGS@@')==2 and addon.count('@@RESOURCES@@')==2
    addon=addon.replace('@@ARGS@@',args).replace('@@RESOURCES@@',resources)
    assert '@@' not in addon
    out=source+'\n'+addon
    graph=closure(out)
    assert out.startswith(source)
    entries=re.findall(r'^(?:vertex|fragment|kernel) [^\s]+ (\w+)\(',addon,re.M)
    assert len(entries)==8
    return out,dict(sha256_F=PIN,sha256_x1=sha256(out.encode()).hexdigest(),bytes_added=len(addon.encode())+1,entries=entries,**graph)

def masks():
    import csv
    s=fixture.load()
    assert frozen_input(s)
    validate(s)
    pages={int(r['page']):r for r in csv.DictReader((A/'jobs/D1/pages.csv').open()) if r['mode']=='Mono'}
    data={}
    for page in (14,15,16,18):
        r=pages[page]
        assert int(r['width'])==4
        count=int(r['triangles'])
        bits=np.zeros((count+31)//32,np.uint32)
        selected=s['page']==page
        t=s['first'][selected]//3
        assert t.min()>=0 and t.max()<count
        assert np.all(s['vertex'][selected]<int(r['vertices']))
        np.bitwise_or.at(bits,t//32,np.uint32(1)<<(t%32).astype(np.uint32))
        rebuilt=np.flatnonzero(np.unpackbits(bits.view(np.uint8),bitorder='little'))
        np.testing.assert_array_equal(rebuilt,t)
        path=M/f'page-{page}.bits'
        path.write_bytes(bits.tobytes())
        data[page]=dict(triangles=count,vertices=int(r['vertices']),index_bytes=4,admitted=len(t),words=len(bits),bytes=bits.nbytes,sha256=digest(path))
    return data

def run(command,log):
    env=os.environ.copy()
    env['TMPDIR']=str(ROOT/'tmp')
    env['CLANG_MODULE_CACHE_PATH']=str(ROOT/'tmp/clang')
    cmd=['xcrun','--no-cache','--sdk','iphoneos']+command
    completed=subprocess.run(cmd,cwd=ROOT,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    log.write_text('$ '+shlex.join(cmd)+'\n'+completed.stdout+'\nexit '+str(completed.returncode)+'\n')
    if completed.returncode:
        print(completed.stdout[-3000:])
        raise SystemExit('failed '+str(log))
    return completed.stdout

def compile_pair(path):
    output=[]
    for target in ('17.0','27.3'):
        for label,source in (('F',F),('X1',path)):
            name=f'{label}-ios{target}'
            air=M/(name+'.air')
            lib=M/(name+'.metallib')
            args=['metal','-target','air64-apple-ios'+target,'-fmodules-cache-path='+str(ROOT/'tmp/clang'),'-v','-c',str(source),'-o',str(air)]
            log=run(args,M/(name+'.log'))
            assert ('Target: air64-apple-ios'+target) in log
            run(['metallib',str(air),'-o',str(lib)],M/(name+'-link.log'))
            row=dict(name=name,target=target,sdk='27.3',warnings=re.findall(r'warning: ([^\n]+)',log),
                     air_bytes=air.stat().st_size,air_sha256=digest(air),lib_bytes=lib.stat().st_size,
                     lib_sha256=digest(lib),x1_names=[entry for entry in ('x1_capture','x1_resolve','x1_screen','x1_record_only') if entry.encode() in lib.read_bytes()])
            assert len(row['x1_names'])==(4 if label=='X1' else 0)
            output.append(row)
            print(name,'ok',len(row['warnings']),'warnings',row['lib_bytes'],'metallib bytes',flush=True)
    (M/'compile.json').write_text(json.dumps(output,indent=2)+'\n')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--compile',action='store_true')
    args=ap.parse_args()
    M.mkdir(exist_ok=True)
    out,meta=build(F.read_text())
    path=M/'X1-daylight.metal'
    path.write_text(out)
    assert digest(path)==meta['sha256_x1']
    meta['masks']=masks()
    (M/'sources.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(meta['entries'],meta['bytes_added'],'added bytes',flush=True)
    if args.compile: compile_pair(path)
