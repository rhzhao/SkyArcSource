"""Default read-only CLI, both frozen libraries, both generated arms, changed files in scratch copies only."""
from pathlib import Path
import difflib,hashlib,json,sys,shutil,tempfile,subprocess,os
assert __debug__
R=Path(__file__).resolve().parent
D=R.parents[1];C=R/'frozen/C1'
root=Path(tempfile.mkdtemp(prefix='c1-replay-',dir=R/'tmp'))
def digest(b):return hashlib.sha256(b).hexdigest()
def run(d):
    p=subprocess.run([sys.executable,'-B',str(d/'test_n02.py')],capture_output=True,text=True,cwd=d)
    return {'rc':p.returncode,'verdict':((p.stderr if p.returncode else p.stdout).strip().splitlines() or [''])[(-1 if p.returncode else 3)].replace(str(d),'COPY')}
def remap(s,rel,new):
    old=digest((C/rel).read_bytes())
    assert s.count(old+'  '+rel+'\n')==1
    return s.replace(old+'  '+rel+'\n',new+'  '+rel+'\n' if new else '')
def case(key,mode):
    d=root/(key+'-'+mode)
    metal=f'tmp/{key}.metal';diff=key+'.diff';catalog='n02_hashes.json'
    ignore={'no_metal_no_row':key+'.metal','no_diff_no_row':key+'.diff'}.get(mode)
    shutil.copytree(C,d,ignore=shutil.ignore_patterns(ignore) if ignore else None)
    mf=d/'outputs.sha256'; raw=mf.read_text()
    src=(C/metal).read_bytes()
    marker=b'metal::float3 wall_finish_n02('
    head,tail=src.split(marker)
    bad=head+marker+tail.replace(b'q_18 * 11.0',b'q_18 * 12.0',1)
    assert src!=bad and len(src)==len(bad)
    if mode in ('stale','refresh_row','omit_row','refresh_metal_and_catalog','sync_all','wrong_arm_refresh'):
        if mode=='wrong_arm_refresh':
            other=key.replace('n02_null-','n02-') if 'null-' in key else key.replace('n02-','n02_null-')
            bad=(C/f'tmp/{other}.metal').read_bytes()
        (d/metal).write_bytes(bad)
        if mode in ('refresh_row','refresh_metal_and_catalog','sync_all','wrong_arm_refresh'):raw=remap(raw,metal,digest(bad))
        if mode in ('refresh_metal_and_catalog','sync_all'):
            cat=(d/catalog).read_text().replace(digest(src),digest(bad))
            if mode=='sync_all':
                tag,lib=key.split('-');orig=(D.parents[1]/f'228/F406/work/f230/graphics/src/apple/bench219/F/{lib}.metal').read_bytes()
                patch=b''.join(difflib.diff_bytes(difflib.unified_diff,orig.splitlines(keepends=True),bad.splitlines(keepends=True),f'bench219/F/{lib}.metal'.encode(),f'C1/{tag}/{lib}.metal'.encode()))
                cat=cat.replace(digest((d/diff).read_bytes()),digest(patch))
                (d/diff).write_bytes(patch); raw=remap(raw,diff,digest(patch))
            (d/catalog).write_text(cat); raw=remap(raw,catalog,digest((d/catalog).read_bytes()))
    if mode in ('omit_row','no_metal_no_row'):raw=remap(raw,metal,None)
    if mode=='no_diff_no_row':raw=remap(raw,diff,None)
    if mode=='refresh_diff_row':
        (d/diff).write_bytes((d/diff).read_bytes()+b'\n');raw=remap(raw,diff,digest((d/diff).read_bytes()))
    if mode=='duplicate_row':raw+=next(r for r in raw.splitlines(keepends=True) if r.endswith('  '+metal+'\n'))
    if mode=='extra_untracked_file':(d/'tmp/stray.metal').write_text('// stray\n')
    if mode=='omit_input_row':
        m=d/'inputs.sha256'; m.write_text(''.join(m.read_text().splitlines(keepends=True)[1:]))
    mf.write_text(raw)
    out=run(d)
    out.update(metal_sha256=digest((d/metal).read_bytes()) if (d/metal).is_file() else None,
               outputs_sha256=digest(mf.read_bytes()),catalog_sha256=digest((d/catalog).read_bytes()))
    assert out['rc']==1 and 'AssertionError' in out['verdict'],(key,mode,out)
    return out
# Reuse the previous reviewer independent byte reversal and exact 52 mutations, targeting only the v3 copies.
prior=(D/'review/semantics2-astra/c1_integrity.py').read_text().split('# Inject stale or partially')[0]
g={'__file__':str(R/'prior_integrity.py')}
exec(compile(prior,'prior_integrity.py','exec'),g)
out=g['out'];out.pop('scratch');out.pop('cli')
assert len(out['originals'])==4 and len(out['mutations'])==52
positive=run(C);assert positive['rc']==0 and 'TEST_N02_READONLY_VERIFY_OK' in positive['verdict']
out['positive']=positive
out['cli']={}
for key in sorted(out['originals']):
    out['cli'][key]={}
    for mode in ['stale','refresh_row','omit_row','no_metal_no_row','refresh_metal_and_catalog','sync_all','wrong_arm_refresh','refresh_diff_row','no_diff_no_row','duplicate_row']:
        out['cli'][key][mode]=case(key,mode)
out['extras']={mode:case('n02-daylight',mode) for mode in ['extra_untracked_file','omit_input_row']}
out['rejected_cli']=sum(len(v) for v in out['cli'].values())+len(out['extras'])
print(json.dumps(out,indent=2))
