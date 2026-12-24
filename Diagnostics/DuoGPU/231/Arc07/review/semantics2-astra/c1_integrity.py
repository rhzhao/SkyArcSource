"""Strict output replay. All write tests use self-contained copies in a new reviewer dir."""
from pathlib import Path
import hashlib, json, sys, difflib, subprocess, shutil, tempfile, os
assert __debug__
R=Path(__file__).resolve().parent
D=R.parents[1]; C=R/'frozen/C1'
F=D.parents[1]/'228/F406/work/f230/graphics/src/apple/bench219/F'
sys.path.insert(0,str(C))
import test_n02 as test
base=Path(tempfile.mkdtemp(prefix='c1-probe-',dir=R/'tmp'))
def sha(raw): return hashlib.sha256(raw).hexdigest()
out={'scratch':str(base.relative_to(R)), 'originals':{}, 'mutations':{},'cli':{}}
spec=json.loads((C/'n02_hashes.json').read_bytes())
for lib in ['daylight','clear_dusk']:
    src=(F/f'{lib}.metal').read_bytes()
    assert spec['inputs'][lib]==sha(src)
    for arm in ['n02','n02_null']:
        k=f'{arm}-{lib}'
        patch=(C/f'{k}.diff').read_bytes()
        product=(C/'tmp'/f'{k}.metal').read_bytes()
        entry=spec['outputs'][k]
        assert sha(patch)==entry['diff_sha256'] and sha(product)==entry['metal_sha256']
        assert patch==(D/f'jobs/C1/{k}.diff').read_bytes()
        assert product==(D/f'jobs/C1/tmp/{k}.metal').read_bytes()
        # Independent byte reversal of the two permitted edits, then compare to pinned F.
        lines=product.splitlines(keepends=True)
        header=lines[3181]
        assert header==({'n02_null':b'// duo231 C1 N02_NULL (same-logic copy for f1_forward only)\n','n02':b'// duo231 C1 N02 (single-variable hoist of _e290 for f1_forward only)\n'}[arm])
        clone=lines[3182:3254]; orig=src.splitlines(keepends=True)
        assert lines[3180]==b'\n'
        clone[0]=clone[0].replace(b'wall_finish_n02(',b'wall_finish(',1)
        if arm=='n02':
            assert clone[43]==orig[3176]
            clone.insert(68,clone.pop(43))
        assert clone==orig[3108:3180]
        del lines[3180:3254]
        assert lines[5017]==orig[5017].replace(b'wall_finish(',b'wall_finish_n02(',1)
        lines[5017]=orig[5017]
        assert b''.join(lines)==src
        regen=b''.join(difflib.diff_bytes(difflib.unified_diff,orig,product.splitlines(keepends=True),f'bench219/F/{lib}.metal'.encode(),f'C1/{arm}/{lib}.metal'.encode()))
        assert regen==patch
        assert not test.verify_whitelist_output(src.decode(),product.decode(),lib,arm.upper(),patch.decode())
        out['originals'][k]={'metal':sha(product),'diff':sha(patch),'same_as_v1':True}
        marker='metal::float3 wall_finish_n02('
        h,t=product.decode().split(marker)
        target={
          'e290':('q_18 * 11.0','q_18 * 12.0'),
          'lime':('0.44 : -0.39','0.43 : -0.39'),
          'wood':('k_2 == 43.0','k_2 == 42.0'),
          'e287':('q_18.y * 0.078','q_18.y * 0.079'),
          'stagger40':('(k_2 == 38.0) || (k_2 == 40.0)','(k_2 == 38.0)'),
          'floor_projection':('(metal::abs(n_13.y) > 0.71)','(metal::abs(n_13.y) > 9.0)'),
          'x_facing':('(metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x','p_43.x'),
          'metal_flat_roof':('(metal::abs(n_13.y) > 0.999)','(metal::abs(n_13.y) > 9.0)'),
          'fade_metal_far':('smoothstep(0.04, 0.275','smoothstep(0.04, 0.2'),
          'fade_louver_far':('smoothstep(0.04, 0.21','smoothstep(0.04, 0.15')}
        faults={n:(h+marker+t.replace(a,b,1),None) for n,(a,b) in target.items()}
        faults['comment']=(product.decode().replace('// duo231','// other',1),None)
        faults['tail']=(product.decode()+'\n',None)
        faults['diff']=(product.decode(),patch.decode()+'\n')
        for n,(text,drift) in faults.items():
            assert text!=product.decode() or drift
            err=test.verify_whitelist_output(src.decode(),text,lib,arm.upper(),drift)
            assert err
            out['mutations'][k+':'+n]=err[0]
# Inject stale or partially refreshed files without changing catalog or authoritative manifest.
for mode in ('stale','refresh_row','omit_row','no_metal_no_row'):
    c=base/mode
    shutil.copytree(C,c)
    path=c/'tmp/n02-daylight.metal'
    old=sha(path.read_bytes())
    h,t=path.read_text().split('metal::float3 wall_finish_n02(')
    bad=h+'metal::float3 wall_finish_n02('+t.replace('q_18 * 11.0','q_18 * 12.0',1)
    assert bad!=path.read_text()
    if mode=='no_metal_no_row':
        # This copy never presents an emitted input to the verifier.
        # Leave the existing copy intact, use a separate directory excluding one input.
        reduced=base/'incomplete'
        shutil.copytree(c,reduced,ignore=shutil.ignore_patterns('n02-daylight.metal'))
        c=reduced
    else:
        path.write_text(bad)
    manifest=c/'outputs.sha256'
    md=manifest.read_text()
    if mode=='refresh_row': manifest.write_text(md.replace(old,sha(path.read_bytes()),1))
    if mode in ('omit_row','no_metal_no_row'): manifest.write_text(''.join(s for s in md.splitlines(keepends=True) if not s.startswith(old)))
    probe=subprocess.run([sys.executable,'-B',str(c/'test_n02.py')],cwd=c,text=True,capture_output=True)
    out['cli'][mode]=dict(rc=probe.returncode,stdout=probe.stdout,stderr=probe.stderr[-500:],original_catalog_metal=old,actual_metal=sha((c/'tmp/n02-daylight.metal').read_bytes()) if (c/'tmp/n02-daylight.metal').is_file() else None)
print(json.dumps(out,indent=2))
