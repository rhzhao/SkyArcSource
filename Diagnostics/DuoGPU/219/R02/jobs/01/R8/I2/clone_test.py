"""Smoke-test public apply/revert against a minimal private CPU fixture, never the real workspace."""
from pathlib import Path
import importlib.util
import tempfile
from selftest import HERE,S
from patch import D,APPLE,FILES,METER,RENDER
J=D/'jobs'


def load(path):
    spec=importlib.util.spec_from_file_location('local_'+path.parent.name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def snapshot(root):
    return {p.relative_to(root):p.read_bytes() for p in root.rglob('*') if p.is_file()}


def check(folder):
    root=folder/'work/fixture'
    r8=HERE.parent
    i2,i1,c=[load(r8/name/'patch.py') for name in ('I2','I1','C03')]
    motion,mapping,use,ledger,cause=[load(HERE/(name+'_patch.py')) for name in ('motion','map','use','ledger','cause')]
    v1,v3=[load(J/'05/R6'/name/'patch.py') for name in ('V1','V3')]
    g1=load(J/'02/R5/G1/patch.py')
    for module in (i2,i1,c,motion,mapping,use,ledger,cause):
        module.D=folder
    loader=c._load
    def confined(path,name):
        mod=loader(path,name)
        mod.D=folder
        return mod
    c._load=confined
    required={Path(k) for k in (*FILES,RENDER) if k!=METER}|set(v1.INPUTS)
    required.update(p.relative_to(S) for p in (S/APPLE).glob('*.rs'))
    required.update(Path(k) for k,_,_ in c._edits())
    for name in sorted(required):
        dest=root/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes((S/name).read_bytes())
    for name in (*FILES,RENDER):
        if name==METER: continue
        p=folder/'baseline/src218'/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes((root/name).read_bytes())
    baseline=snapshot(root)
    i2.apply(root)
    i1.apply(root)
    plan=v1.plan(root)
    for key,text in plan.items():
        (root/key).write_text(text)
    hooks={name:r8/name/'patch.py' for name in ('I2','I1')}
    logs=c.apply(root,hooks=hooks)
    print(*[x for x in logs if x.startswith('hooks')],sep='\n')
    public=snapshot(root)
    try: c.apply(root,hooks=hooks)
    except RuntimeError: pass
    else: raise AssertionError('duplicate C03 accepted')
    assert snapshot(root)==public
    apple=root/APPLE
    src={p.name:p.read_text() for p in apple.glob('*.rs')}
    for gp in (False,True):
        for joint in (False,True):
            current=g1.host_sources(src,g3=gp,gc3=gp)
            if joint:
                additions,changes=v3.prepare(current.__getitem__)
                current.update(changes)
                current.update(additions)
            else:
                current['mod.rs']=v1.finish_hook(current['mod.rs'],current['trial.rs'])
            # G1 and the V endpoints have no public inverse. Journal their
            # exact bytes; never revert a mismatched target.
            journal={k:t for k,t in current.items() if t!=src.get(k)}
            for name,body in journal.items(): (apple/name).write_text(body)
            use.apply(root)
            assert (root/i2.RENDER).read_text().count('super::lab218::installed(_build219);')==1
            use.revert(root)
            for tool in (motion,mapping,cause,ledger): tool.apply(root)
            assert 'opts.v3_c03_revision=6' in (root/i2.FLIGHT).read_text()
            assert (root/mapping.HOST).read_bytes()==(HERE/'duo-map-cut.py').read_bytes()
            assert (root/i2.RENDER).read_text().count('map_cut219::installed(_build219);')==1
            for tool in (ledger,cause,mapping,motion): tool.revert(root)
            for name,body in journal.items():
                file=apple/name
                assert file.read_text()==body
                if name in src: file.write_text(src[name])
                else: file.unlink()
            assert snapshot(root)==public
            print('I2/I1 R8 public apply, V1 R6, C03 R8, G1 R5',('GC3' if gp else 'D'),'joint V3',joint,'all optional I2 overlays and exact reverse OK')
    c.revert(root)
    i1.revert_hooks(root)
    i2.revert_hooks(root)
    for key,body in plan.items():
        assert (root/key).read_text()==body
        if key in baseline: (root/key).write_bytes(baseline[key])
        else: (root/key).unlink()
    i1.revert(root)
    i2.revert(root)
    assert snapshot(root)==baseline
    print('All fixture files returned to original 218 bytes',len(baseline))


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as folder:
        check(Path(folder))
