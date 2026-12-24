"""Build a single material per isolated copy. Validate Dev SPIR-V before A1."""
from run import D,T,digest
from pathlib import Path
import importlib.util,sys,shutil,os,subprocess,traceback,difflib,re
HERE=Path(__file__).resolve().parent
def module(key):
    spec=importlib.util.spec_from_file_location(key,HERE/key/'patch.py')
    m=importlib.util.module_from_spec(spec)
    sys.modules[key]=m
    spec.loader.exec_module(m)
    return m
def generate(name):
    assert re.fullmatch('[A-Za-z0-9_]+',name)
    root=D/'proof'/name
    root.mkdir()
    ref=D/'frozen/graphics'
    orig=D/'baseline'
    if name.startswith('M0') or name.startswith('Combo'):
        g=root/'src/graphics'
        for sub in ['shaders','src/apple']:
            shutil.copytree(ref/sub,g/sub)
        (g/'assets').mkdir()
        shutil.copyfile(ref/'assets/grove.rgba8',g/'assets/grove.rgba8')
        def current():return {p.relative_to(g):p.read_text() for p in g.rglob('*.wgsl')}
        base=current()
        for key in name.removeprefix('Combo_').split('_'):
            if key.startswith('M07'):
                if key=='M07safe':os.environ['M07_ANGLE']='atan2'
                else:os.environ.pop('M07_ANGLE',None)
            if key.startswith('M01') and len(key)>3:module('M01').apply(g.parent,parts=key[3:])
            elif key in ('M03guard','M03stable'):module('M03').apply(g.parent,share=False)
            else:module(key[:3]).apply(g.parent)
            from split import separate
            separate(key,g,ref)
        final=current()
        assert final!=base and base.keys()==final.keys()
        (root/'patch.diff').write_text(''.join(''.join(difflib.unified_diff(base[k].splitlines(True),final[k].splitlines(True),'a/'+str(k),'b/'+str(k))) for k in sorted(base) if base[k]!=final[k]))
        with (root/'generate.log').open('w') as f:
            subprocess.run([D/'replay','apple::review::generate_211','--ignored','--nocapture','--exact'],env=dict(os.environ,TMPDIR=str(T),OUT_DIR=str(root)),cwd=g,stdout=f,stderr=subprocess.STDOUT,check=True)
        assert '1 passed' in (root/'generate.log').read_text()
    else:
        probe=name.startswith('MC')
        m=module(name[:2])
        for p in orig.glob('*.metal'):
            text=p.read_text()
            if p.stem!='post' and (not probe or p.stem not in ('night','apple')):
                text=getattr(m,name[2:] if probe else 'apply')(text)
                assert text!=p.read_text()
            (root/p.name).write_text(text)
    fps=[]
    for p in sorted(orig.glob('*.metal')):
        q=root/p.name
        assert q.is_file()
        for pat in [r'\[\[(?:texture|sampler|buffer)\(\d+\)\]\]',r'^(?:vertex|fragment|kernel)\s+\S+\s+\w+\(',r'tracer.intersect\(']:
            assert re.findall(pat,p.read_text(),re.M)==re.findall(pat,q.read_text(),re.M),(name,p,pat)
        fps.append(f'{digest(q)}  {p.name}\n')
    assert digest(root/'hardware.metal')!=digest(orig/'hardware.metal')
    (root/'SHA256SUMS').write_text(''.join(fps))
    print(name,'ok',flush=True)
if __name__=='__main__':
    errors=[]
    for key in sys.argv[1:]:
        try:generate(key)
        except Exception:traceback.print_exc();errors.append(key)
    if errors:sys.exit(str(errors))
