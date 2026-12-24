"""Reproduce R3 and A1 independently, reject cross-use, and record evidence in reply/."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
from candidate import transform, transform_r3

ROOT = Path(__file__).resolve().parent
OLD = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown')
F = OLD / 'R2'
LIBS = ('daylight', 'clear_dusk')
ARMS = {'R3': transform_r3, 'A1': transform}
REFS = {'R3': OLD/'R3', 'A1': ROOT.parent}

def digest(b): return hashlib.sha256(b).hexdigest()
def read_json(path): return json.loads(path.read_bytes())
def check(ok, detail):
    if not ok: raise ValueError(detail)

def standalone(fn):
    # Load only imports and this one function. No sibling binding or pathname.
    src=(ROOT/'candidate.py').read_text()
    tree=ast.parse(src)
    tree.body=[n for n in tree.body if isinstance(n,ast.ImportFrom)
               or (isinstance(n,ast.FunctionDef) and n.name==fn.__name__)]
    tmp={}
    exec(compile(tree, '<single export>', 'exec'),tmp)
    return tmp[fn.__name__]

def fail(fn,src,lib,why):
    try: fn(src,lib)
    except ValueError: return
    raise AssertionError('accepted '+why)

def main():
    checks={'candidate':digest((ROOT/'candidate.py').read_bytes()),'arms':{}}
    for entry in (ROOT.parent/'SHA256SUMS').read_text().splitlines():
        sha,path=entry.split('  ')
        check(digest((ROOT.parent/path).read_bytes())==sha,'original A1 drift '+path)
    pins=read_json(F/'pins.json')['libs']
    r3=read_json(OLD/'R3'/'pins.json')
    a1=read_json(ROOT.parent/'checks.json')['libraries']
    for arm,fn in ARMS.items():
        single=standalone(fn)
        outdir=ROOT/arm
        outdir.mkdir(exist_ok=True)
        passthrough=['hardware','nocturnal','night','future']
        for lib in passthrough:
            src=(F/(lib+'.metal')).read_text() if lib!='future' else 'unregistered lib\n'
            check(fn(src,lib) is src and single(src,lib) is src,lib)
        tests={'function':fn.__name__,'passthrough':passthrough,'targets':{}}
        checks['arms'][arm]=tests
        for lib in LIBS:
            name=lib+'.metal'
            b=(F/name).read_bytes()
            src=b.decode()
            check(digest(b)==pins[lib]['F']==r3[lib]['base']==a1[lib]['F'],lib)
            ref=(REFS[arm]/name).read_bytes()
            expected=(r3 if arm=='R3' else a1)[lib]['output']
            check(digest(ref)==expected,'reference '+name)
            result=fn(src,lib)
            check(result==single(src,lib)==fn(src,lib),'independence '+lib)
            check(result.encode()==ref and digest(result.encode())==expected,arm+' '+name)
            check(('a1_nora_' in result)==(arm=='A1'),'hot code in wrong arm')
            check(result.count('f1_landscape(')==2 and result.count('f_2.part = 3.5;')==1,'caller')
            path=outdir/name
            if path.exists(): check(path.read_bytes()==ref,'stale output '+str(path))
            else:path.write_bytes(result.encode())
            delta=''.join(difflib.unified_diff(src.splitlines(True),result.splitlines(True),'a/'+name,'b/'+name))
            (outdir/(name+'.diff')).write_text(delta)
            other=next(x for x in LIBS if x!=lib)
            bad={
                'empty':'', 'absent':None, 'bytes':b, 'truncated':src[:-1], 'append':src+' ',
                'FS':(OLD/'R1'/name).read_text(),
                'R3':(REFS['R3']/name).read_text(), 'A1':(REFS['A1']/name).read_text(),
                'day_dusk_swap':(F/(other+'.metal')).read_text(),
                'changed_caller_tag':src.replace('f_2.part = 3.5;', 'f_2.part = 3.0;'),
                'caller_added':src+'\nvoid x() { f1_landscape(dummy); }',
                'wrong_material':src.replace('if (k_6 == 48.0)', 'if (k_6 == 47.0)'),
                'wrong_contact':src.replace('c_23 = _e2551 * _e2549.x;', 'c_23 = _e2551;'),
                'wrong_normal':src.replace('n_27 = -(_e50);','n_27 = _e50;'),
                'wrong_derivative':src.replace('metal::fwidth(s_22.local)','metal::dfdx(s_22.local)'),
                'alias':src.replace('    if (s_22.part == 7.0) {', '    alter(s_22);\n    if (s_22.part == 7.0) {'),
                'altered_wrapper':src.replace('transfer_1, 1.0, 1.0, g','transfer_1, 1.0, 0.9, g'),
            }
            for why,wrong in bad.items():
                check(wrong!=src,why)
                fail(fn,wrong,lib,why)
                fail(single,wrong,lib,why)
            tests['targets'][lib]={
                'F':digest(b),'reference':str(REFS[arm]/name),'reference_sha':expected,
                'output_sha':digest(path.read_bytes()),'output_bytes':len(ref),
                'byte_equal':True,'isolated_function_byte_equal':True,
                'negatives_rejected':list(bad),'negative_count':len(bad),
            }
    for lib in LIBS:
        a,b=[ROOT/k/(lib+'.metal') for k in ('R3','A1')]
        check(a.read_bytes()!=b.read_bytes() and not a.samefile(b), 'arms must be physically separate')
        check(not a.samefile(REFS['R3']/a.name) and not b.samefile(REFS['A1']/b.name),'no reference alias')
        diff=''.join(difflib.unified_diff(a.read_text().splitlines(True),b.read_text().splitlines(True),
                                         'a/'+a.name,'b/'+b.name))
        check(diff==(ROOT.parent/(a.name+'.from-R3.diff')).read_text(),'hot-only diff drift')
        (ROOT/'A1'/(a.name+'.from-R3.diff')).write_text(diff)
    (ROOT/'checks.json').write_text(json.dumps(checks,indent=2)+'\n')
    print('PASS 2 stand-alone exports x 2 periods, exact bytes, 17 bad inputs each, 4 pass-through libs each')
if __name__=='__main__': main()
