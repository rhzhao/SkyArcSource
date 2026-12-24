"""Read-only Metal library inspection. Static AIR, not final machine code or a GPU run."""
from collections import Counter
import argparse, json, os, re, subprocess
from build_msl import M,ROOT,digest
from hashlib import sha256
def raw(mod):
    return sha256(mod.encode()).hexdigest()
def count(mod):
    intrinsic=Counter(re.findall(r'^  [^\n]*?\bcall [^\n]*?@air\.([\w.]+)\(',mod,re.M))
    return {k:v for k,v in sorted(intrinsic.items()) if k.startswith(('dfdx','dfdy','fwidth','atomic.','intersect.','allocate_intersection','sample_texture_','sample_compare_','read_texture_','discard_fragment','fast_rint'))}
def contract(modules):
    c=modules['x1_capture']; r=modules['x1_resolve']
    if '!"air.barycentric_coord", !"air.center", !"air.no_perspective", !"air.arg_type_name", !"float3"' not in c:
        raise ValueError('incorrect barycentric input')
    if '!"air.primitive_id"' not in c or '!"air.render_target", i32 1, i32 0, !"air.arg_type_name", !"uint4"' not in c:
        raise ValueError('missing ID/visibility output')
    if not re.search(r'!"air.arg_type_size", i32 24, [^\n]+!"X1Vertex"',r):
        raise ValueError('vertex stride')
    if '!"air.indirect_buffer", !"air.buffer_size", i32 64, !"air.location_index", i32 21' not in r:
        raise ValueError('indirect binding')
    if '!"air.texture", !"air.location_index", i32 13, i32 1, !"air.read", !"air.arg_type_name", !"texture2d<uint, read>"' not in r:
        raise ValueError('visibility read')
    if any(('@air.'+k+'.') in r for k in ('dfdx','dfdy','fwidth')):
        raise ValueError('implicit derivatives in resolve')
    for e in (modules['facade_fs'],c,r):
        if e.count('!"air.primitive_acceleration_structure"')!=3: raise ValueError('AS resource count')
        for name in ('nativeScene','nativeVehicle','nativeRelief'):
            if ('!"air.arg_name", !"'+name+'"') not in e: raise ValueError('missing AS')
    if re.search(r'@air\.(?:atomic|discard_fragment)',c): raise ValueError('capture side effect')
    if '@air.atomic.global.or.' not in r: raise ValueError('missing fault store')
    if not ('x1_ratio' in r and 'x1_helper' in r): raise ValueError('missing helper evaluation')
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    def emit(path,text):
        if args.verify: assert path.read_text()==text,path
        else: path.write_text(text)
    env=dict(os.environ,TMPDIR=str(ROOT/'tmp'))
    tool=subprocess.check_output(['xcrun','--no-cache','--sdk','iphoneos','--find','metal-objdump'],env=env,text=True).strip()
    rows={}
    compiled={r['name']:r for r in json.loads((M/'compile.json').read_text())}
    for target in ('17.0','27.3'):
        by_arm={}
        for arm in ('F','X1'):
            name=f'{arm}-ios{target}'
            p=M/(name+'.metallib')
            assert digest(p)==compiled[name]['lib_sha256']
            version=subprocess.check_output([tool,'--metallib','--air-version',str(p)],env=env,text=True)
            emit(M/(name+'-symbols.txt'),version)
            dump=subprocess.check_output([tool,'--metallib','-d',str(p)],env=env,text=True)
            mods={n:b for n,b in re.findall(r'^0x[0-9a-f]+ -- (\w+):\n(.*?)(?=^0x[0-9a-f]+ -- |\Z)',dump,re.M|re.S)}
            assert set(re.findall(r'^\s+(\w+): \d+\.\d+',version,re.M))==set(mods)
            assert all(('apple-ios'+target+'.0"') in mod for mod in mods.values())
            by_arm[arm]=mods
        F,X=by_arm['F'],by_arm['X1']
        assert len(F)==53 and len(X)==61
        assert set(F)<set(X) and set(X)-set(F)==set(json.loads((M/'sources.json').read_text())['entries'])
        contract(X)
        for fn,src,dst in [('x1_capture','air.barycentric_coord','mock_missing'),('x1_resolve','air.read_texture_2d.u','air.dfdy.u'),('x1_resolve','!"nativeVehicle"','!"missing"')]:
            changed=dict(X)
            changed[fn]=changed[fn].replace(src,dst)
            try: contract(changed)
            except ValueError: pass
            else: raise ValueError('negative undetected: '+fn+'/'+src)
        names=['facade_fs','x1_capture','x1_resolve','x1_record_only']
        excerpts=[]
        for name in names:
            excerpts.append('['+name+']')
            for line in X[name].splitlines():
                if ('target triple =' in line or ('!"air.' in line and any(t in line for t in ('primitive_acceleration_structure','barycentric_coord','air.primitive_id','visibility','X1Vertex','X1Sources','X1Limits','X1Draw','air.render_target','!"status"','!"flags"'))) or re.search(r' call [^\n]*(@air\.(dfdx|dfdy|fwidth|discard_fragment|atomic\.global\.or)|x1_helper|x1_ratio)',line)):
                    excerpts.append(line)
        emit(M/f'air-ios{target}-selected.txt','\n'.join(excerpts)+'\n')
        assert not [n for n in F if F[n].rstrip('\n')!=X[n].rstrip('\n')]
        rows[target]=dict(entry_count_F=len(F),entry_count_X1=len(X),new_entries=sorted(set(X)-set(F)),
            original_modules_matching_except_terminal_newlines=len(F),
            raw_suffix_lengths={n:[len(F[n]),len(X[n])] for n in F if F[n]!=X[n]},
            original_modules_different_raw_dump=sorted(n for n in F if F[n]!=X[n]),
            raw_dump_F_facade_sha256=raw(F['facade_fs']),raw_dump_X1_facade_sha256=raw(X['facade_fs']),
            fallback=bool(count(X['x1_capture']).get('dfdx.v3f32')),
            static_call_sites={name:count(X[name]) for name in names},planted_mistakes_detected=3,
            status='offline only; no PSO, GPU, driver, occupancy or dynamic hit evidence')
        print(target,'53 -> 61 modules','different raw modules:',len(rows[target]['original_modules_different_raw_dump']))
    emit(M/'air-audit.json',json.dumps(rows,indent=2)+'\n')
if __name__=='__main__':
    main()
