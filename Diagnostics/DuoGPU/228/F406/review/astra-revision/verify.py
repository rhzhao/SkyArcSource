"""F 406 revision checker. Read originals, write only alongside this file."""
import os, json, re, sys, subprocess, hashlib, runpy, difflib
from pathlib import Path
root=Path(__file__).resolve().parent
os.chdir(root)
sys.dont_write_bytecode=True
os.environ.update(TMPDIR=str(root),PYTHONDONTWRITEBYTECODE='1')
p=root.parents[1]
o=p.parents[1]/'227/OldTown'
host=p.parents[1]/'223/Solar01/work/solar225/graphics/src/apple'
compiler=Path('/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck')
def sha(x):
    return hashlib.sha256(x.read_bytes() if isinstance(x,Path) else x.encode()).hexdigest()
F=o/'R2'
inputs={k:(F/(k+'.metal')).read_bytes().decode() for k in json.loads((F/'pins.json').read_text())['libs']}
assert all(sha(s)==json.loads((F/'pins.json').read_text())['libs'][k]['F'] for k,s in inputs.items())
rt={'nativeHit','nativeAny','reflectedHit','airHit','reliefHit','reliefAny'}
def scan(src):
    src=re.sub(r'//[^\n]*|/\*.*?\*/','',src,flags=re.S)
    res={}; ep={}
    for m in re.finditer(r'^(?:(?:inline|fragment|vertex|kernel|__attribute__\(\(noinline\)\))\s+)?[a-zA-Z_][\w:<>]*\s+(\w+)\s*\([^{};]*?\)\s*\{',src,flags=re.M):
        k=m[1]; assert k not in res,k
        end=m.end(); depth=1
        while depth:
            depth+=(src[end]=='{')-(src[end]=='}'); end+=1
        res[k]=src[m.start():end]
        if m.group().startswith(('vertex ','fragment ','kernel ')):
            ep[k]=m.group()
    assert len(ep)==53 and rt<=res.keys()
    return res,ep
def reach(f,n):
    todo=[n]; done=set()
    while todo:
        x=todo.pop()
        if x in done: continue
        done.add(x)
        todo.extend(k for k in re.findall(r'(?<![.:])\b(\w+)\s*\(',f[x].split('{',1)[1]) if k in f and k not in done)
    return done
def paths(f,n,t):
    if n==t:return [n]
    todo=[[n]]; done=set()
    while todo:
        chain=todo.pop(0);x=chain[-1]
        if x in done: continue
        done.add(x)
        for k in re.findall(r'(?<![.:])\b(\w+)\s*\(',f[x].split('{',1)[1]):
            if k==t: return chain+[t]
            if k in f and k not in done: todo.append(chain+[k])
def assess(a,b):
    f,e1=scan(a); g,e2=scan(b)
    assert e1==e2 and f.keys()<=g.keys() and all(f[k]==g[k] for k in rt)
    changes={n for n in g if g[n]!=f.get(n)}
    coverage={n:{k:paths(g,n,k) for k in sorted(changes&reach(g,n))} for n in e2 if reach(g,n)&changes}
    assert not [s for s in b.splitlines() if '.sample(' in s and 'metal::level(0.0)' not in s]
    fwd=reach(g,'f1_forward')
    assert not [n for n in fwd if re.search(r'\b(fwidth|dfdx|dfdy|sample_compare|gather\w*|calculate_\w*lod\w*|quad_\w+)\(',g[n])]
    assert a.count('.sample_compare(')==b.count('.sample_compare(')==5
    return dict(entrypoints=len(e2),rt_equal=sorted(rt),changes=sorted(changes),orig_functions=len(f),forward_reach=len(fwd),coverage=coverage,simd=re.findall(r'metal::(simd_\w+)\(',b))
mut={'A3':('0.81 * metal::pow(_e20, 162.0)','0.83 * metal::pow(_e20, 162.0)'),
     'A4':('float _e41 = noise(h_4.xz * 0.0059','float _e41 = noise(h_4.xz * 0.0062'),
     'B3':('finish = _e2519 * 0.78;','finish = _e2519 * 0.69;'),
     'C1':('float exposure_3 = _e481 ? 0.0 : (_e478 * light_1);','float exposure_3 = _e481 ? 0.0 : (_e478 * light_1) * 0.8;')}
libs=['daylight','clear_dusk']
def check():
    evidence={'input':{k:sha(s) for k,s in inputs.items()},'deps':{str(k):sha(k) for k in [compiler,p/'BRIEF.md',o/'plan.md',F/'pins.json',p/'review/astra5/report.md',host/'inputs.rs',host/'pipeline.rs',host/'lab218.rs']},'jobs':{}}
    codes={}
    for j in mut:
        src=p/'jobs'/j/'reply'; d=root/'frozen'/j
        d.mkdir(exist_ok=True,parents=True)
        files=['candidate.py','daylight.diff','clear_dusk.diff','report.md','SHA256SUMS']
        for name in files:
            if not (d/name).exists(): (d/name).write_bytes((src/name).read_bytes())
            assert sha(d/name)==sha(src/name), name
        for line in (d/'SHA256SUMS').read_text().splitlines():
            h,n=line.split(maxsplit=1)
            path=(src/n).resolve()
            assert str(path).startswith((str(src),str(F),str(src.parent/'candidate.py')))
            assert sha(path)==h,(path,h,sha(path))
        fn=runpy.run_path(str(d/'candidate.py'))['transform']
        passthrough=[k for k,s in inputs.items() if k not in libs and fn(s,k)==s]
        assert len(passthrough)==3
        rec=evidence['jobs'][j]={'frozen':{n:sha(d/n) for n in files},'passthrough':passthrough,'outputs':{}}
        for i,lib in enumerate(libs):
            a=inputs[lib]; b=fn(a,lib); assert b==fn(a,lib)!=a
            codes[j,lib]=b
            file=root/(j+'-'+lib+'.metal');file.write_bytes(b.encode())
            diff=''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True))).splitlines()[2:]
            assert diff==(d/(lib+'.diff')).read_text().splitlines()[2:]
            assert sha(file) in ((d/'report.md').read_text()+(d/'SHA256SUMS').read_text())
            compile_run=subprocess.run([str(compiler),str(file)],capture_output=True,text=True,timeout=60)
            assert compile_run.returncode==0 and 'compile ok 53 entry points' in compile_run.stdout,compile_run.stderr
            info=assess(a,b)
            rec['outputs'][lib]={'sha':sha(file),'diff_match':True,'compile':compile_run.stdout.strip(),'compile_stderr':compile_run.stderr.strip(),**info}
            print(j,lib,sha(file),compile_run.stdout.strip(),list(info['coverage']),info['changes'],flush=True)
    for j in mut:
        fn=runpy.run_path(str(root/'frozen'/j/'candidate.py'))['transform']
        for i,lib in enumerate(libs):
            a=inputs[lib]
            neg={'day_dusk_swapped':inputs[libs[1-i]],'R3':(o/'R3'/(lib+'.metal')).read_text(),'truncated':a[:-100],'trailing_space':a+' ','blank':'','crlf':a.replace('\n','\r\n'),'v1':(p/'review/astra5'/(j+'-'+lib+'.metal')).read_text()}
            neg.update({('mut_'+k):a.replace(x,y,1) for k,(x,y) in mut.items()})
            neg.update({('candidate_'+k):codes[k,lib] for k in mut})
            neg.update({('other_'+k):s for k,s in inputs.items() if k not in libs})
            assert len(neg)==18
            results={}
            for label,s in neg.items():
                assert s!=a
                try:fn(s,lib)
                except ValueError as e:results[label]=str(e)[:100]
                else:raise AssertionError((j,lib,label))
            evidence['jobs'][j]['outputs'][lib]['rejections']=results
    (root/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n')
    print('8 builds, 144 rejections verified')
if __name__=='__main__':check()
