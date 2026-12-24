"""Read-only F406 review, regenerate only local review artifacts."""
from pathlib import Path
import json, hashlib, runpy, re, sys, os, subprocess, difflib
T=Path(__file__).resolve().parent
P=T.parents[1]
O=P.parents[1]/'227/OldTown'
H=P.parents[1]/'223/Solar01/work/solar225/graphics/src/apple'
M=Path('/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck')
os.environ.update(TMPDIR=str(T),PYTHONDONTWRITEBYTECODE='1')
sys.dont_write_bytecode=True
R=O/'R2'
raw=lambda f: f.read_text()
sha=lambda x: hashlib.sha256(x.encode() if isinstance(x,str) else x.read_bytes()).hexdigest()
pins=json.loads(raw(R/'pins.json'))
exp={'daylight':'d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378','clear_dusk':'01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc'}
src={lib:raw(R/(lib+'.metal')) for lib in pins['libs']}
assert all(sha(src[lib])==pins['libs'][lib]['F'] for lib in src)
assert all(sha(src[lib])==exp[lib] for lib in exp)
ev={'inputs':{lib:sha(s) for lib,s in src.items()},'deps':{str(f):sha(f) for f in [P/'BRIEF.md',R/'pins.json',O/'plan.md',O/'inspect_branch.py',H/'pipeline.rs',H/'lab218.rs',H/'inputs.rs',M]},'jobs':{}}
rt=['airHit','nativeAny','nativeHit','reflectedHit','reliefHit','reliefAny']
head=re.compile(r'^((?:(?:inline|vertex|fragment|kernel|__attribute__\(\(noinline\)\))\s+)?[\w:]+\s+(\w+)\s*\([^{};]*?\)\s*\{)',re.M)
def parse(s):
    s=re.sub(r'//[^\n]*|/\*.*?\*/','',s,flags=re.S)
    out={}; entries={}
    for m in head.finditer(s):
        start=m.start(); i=m.end(); d=1
        while d:
            d+=(s[i]=='{')-(s[i]=='}'); i+=1
        f=m[2]
        assert f not in out, f
        out[f]=s[start:i]
        if m[1].startswith(('fragment ','vertex ','kernel ')): entries[f]=m[1]
    assert len(entries)==53,len(entries)
    return out,entries
def reachable(fn,root):
    todo=[root]; seen=set()
    while todo:
        sym=todo.pop()
        if sym in seen:continue
        seen.add(sym)
        todo.extend(x for x in re.findall(r'(?<![:.])\b(\w+)\s*\(',fn[sym].split('{',1)[1]) if x in fn and x not in seen)
    return seen
def inspect(a,b):
    fa,ea=parse(a); fb,eb=parse(b)
    assert ea==eb and set(fa)<=set(fb)
    assert all(fa[f]==fb[f] for f in rt)
    changed={n for n in fb if fb[n]!=fa.get(n)}
    stage={n:sorted(reachable(fb,n)&changed) for n in eb if reachable(fb,n)&changed}
    probes=r'\b(dfdx|dfdy|fwidth|sample_compare|gather\w*|calculate_\w*lod\w*|quad_\w+)\s*\('
    deps={n:re.findall(probes,fb[n]) for n in fb if re.search(probes,fb[n])}
    implicit=[s.strip() for s in b.splitlines() if '.sample(' in s and 'metal::level(0.0)' not in s]
    changed_derivs={n:deps[n] for n in changed if n in deps}
    assert not implicit
    return {'signature_matches':len(ea),'rt_matching':rt,'changed':sorted(changed),'structural_entry_reach':stage,'derivatives_and_shadow_compares_in_changed':changed_derivs,'implicit_samples':implicit,'simd_calls':{f:b.count('metal::'+f+'(') for f in ['simd_all','simd_is_first','simd_broadcast_first']},'f1_reach':len(reachable(fb,'f1_forward'))}
def test(fn,s,l):
    try:
        v=fn(s,l)
        return {'accepted':True,'sha':sha(v)}
    except Exception as e: return {'accepted':False,'reason':str(e)[:130]}
mut={'A3':('0.81 * metal::pow(_e20, 162.0)','0.83 * metal::pow(_e20, 162.0)'),
     'A4':('float _e41 = noise(h_4.xz * 0.0059','float _e41 = noise(h_4.xz * 0.0062'),
     'B3':('finish = _e2519 * 0.78;','finish = _e2519 * 0.69;'),
     'C1':('float exposure_3 = _e481 ? 0.0 : (_e478 * light_1);','float exposure_3 = _e481 ? 0.0 : (_e478 * light_1) * 0.8;')}
for j in mut:
    d=T/'frozen'/j; file=d/'candidate.py'; fn=runpy.run_path(str(file))['transform']
    ev['jobs'][j]=job={'candidate':sha(file),'artifacts':{f.name:sha(f) for f in d.iterdir() if f.is_file()},'targets':{}}
    for lib,s in src.items():
        if lib not in exp:
            assert fn(s,lib)==s
            continue
        out=fn(s,lib); assert fn(s,lib)==out and out!=s
        target=T/(j+'-'+lib+'.metal')
        target.write_text(out)
        diff=''.join(difflib.unified_diff(s.splitlines(True),out.splitlines(True),fromfile='F/'+lib+'.metal',tofile=j+'/'+lib+'.metal'))
        check=inspect(s,out)
        other='daylight' if lib=='clear_dusk' else 'clear_dusk'
        old,new=mut[j];assert s.count(old)>=1
        tests={'wrong_lib':test(fn,s,other),'rerun':test(fn,out,lib),'R3_instead_of_F':test(fn,raw(O/'R3'/(lib+'.metal')),lib),'mutation':test(fn,s.replace(old,new,1),lib),'truncated':test(fn,s[:-100],lib)}
        assert not tests['rerun']['accepted']
        log=subprocess.run([str(M),str(target)],cwd=T,env=os.environ,text=True,capture_output=True,timeout=60)
        job['targets'][lib]={'output':sha(target),'diff_matches':diff==raw(d/(lib+'.diff')),'negative_controls':tests,'mutation':[old,new],'status':log.returncode,'compile':log.stdout.strip(),'compile_stderr':log.stderr.strip(),'inspection':check}
        print(j,lib,sha(out),log.returncode,log.stdout.strip(),sorted(check['structural_entry_reach']),[k for k,v in tests.items() if v['accepted']],flush=True)
        (T/'evidence.json').write_text(json.dumps(ev,indent=2,ensure_ascii=False)+'\n')
        assert 'compile ok 53 entry points' in log.stdout and log.returncode==0
    assert sha(file)==job['candidate']
