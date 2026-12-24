"""Read-only, source-level comparison against the exact dev221c assembly."""
import hashlib
import importlib.util
import json
from pathlib import Path
import runpy
import patch

D=patch.BASE
MIX=D/'work/mix-dev221c'
PROOF=D/'packages/dev221c/proof'
APPLE=PROOF/'src'/patch.APPLE
B=D/'baseline/src218'
A=B/patch.APPLE
HOST=D/'jobs/01/R3'
G1=D/'jobs/02/R3/G1'
FROZEN='0bd916d503e48ef5eb2ad9d4164f5606e6b528a26c8319cd251f1edb428a5ca2'

def load(path):
    spec=importlib.util.spec_from_file_location(path.name+'_patch',path/'patch.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def before(folder,edge=False):
    # R3 apply does not call apply_hooks: only C03 does that.
    i2,i1,c03=[load(HOST/x) for x in ('I2','I1','C03')]
    assert i2.RENDER not in i2.FILES and 'render.rs' not in i1.FILES
    src={n:(A/n).read_text() for n in ('mod.rs','render.rs','geometry.rs','scene.rs','pipeline.rs','trial.rs','host.rs','inputs.rs','notes.rs')}
    src['trial.rs']=i2.transform(i2.TRIAL,src['trial.rs'])
    v1=load(folder/'V1')
    plan=v1.plan(B)
    src.update({k.name:v for k,v in plan.items()})
    if edge:
        src['v219.rs']=v1._edges(src['v219.rs'])
    src['render.rs']=i2.render(src['render.rs'])
    for n in ('mod.rs','host.rs','render.rs'):
        src[n]=i1.hooks_source(n,src[n],False)
    for name,old,new in c03._edits():
        file=Path(name)
        if file.parent==patch.APPLE and file.name in src:
            src[file.name]=patch._one(src[file.name],old,new)
    g1=load(G1)
    for n,_,_ in g1.host_edits()+g1.installed_edits():
        if n not in src:
            src[n]=(A/n).read_text()
    return g1.host_sources(src,g3=True,gc3=True)

def finish(src):
    src=src.copy()
    motion=runpy.run_path(str(HOST/'I2/motion_patch.py'))['transform']
    src['trial.rs']=motion(src['trial.rs'])
    mapping=runpy.run_path(str(HOST/'I2/map_patch.py'))
    for rel in mapping['FILES']:
        if Path(rel).parent==patch.APPLE:
            n=Path(rel).name
            src[n]=mapping['transform'](rel,src[n])
    return src

def verify():
    meta=json.loads((PROOF/'valid.json').read_text())
    mix=json.loads((MIX/'mix.json').read_text())
    digest=lambda file:hashlib.sha256(file.read_bytes()).hexdigest()
    assert meta['build']==221 and mix['tag']==meta['tag']=='dev221c'
    assert FROZEN==meta['source']==mix['manifest']==digest(MIX/'src.sha256')
    table={n:h for h,n in (s.split('  ',1) for s in (MIX/'src.sha256').read_text().splitlines())}
    for name in ('I2','I1','V1','C03','G1','V3'):
        record=mix['patches'][name]
        sha=digest(Path(record['path'])/'patch.py')
        if sha!=record['patch']:
            assert name in ('I2','G1')
            print('source-tool drift from dev221c',name,sha)
    for k in ('motion','map'):
        if digest(HOST/f'I2/{k}_patch.py')!=mix['patches']['I2'][k]:
            print('source-tool drift from dev221c',k)
    prior=D/'jobs/05/R3'
    src=before(prior,True)
    v3=load(prior/'V3')
    added,changed=v3.prepare(src.__getitem__,False)
    actual=finish({**src,**changed,**added})
    identical=[]
    for name,data in actual.items():
        assert digest(APPLE/name)==table[str(patch.APPLE/name)],name
        frozen=(APPLE/name).read_text()
        if frozen==data:
            identical.append(name)
        else:
            # Limit any acceptance of tool drift to the off-path map module,
            # streaming diagnostics, package title and known probe variants.
            if name=='render.rs':
                anchor='pub(super) mod map_cut219 {'
                assert frozen.split(anchor)[0]==data.split(anchor)[0]
            elif name=='geometry.rs':
                anchor='pub(super) struct Stream'
                assert anchor in frozen and frozen.split(anchor)[0]==data.split(anchor)[0]
            elif name=='trial.rs':
                assert frozen.replace('        buffer219.flush()?;', '        if self.motion219.is_some() { buffer219.flush()?; }\n        drop(buffer219);')==data
            elif name=='inputs.rs':
                assert frozen.replace("let mut upload = |d:&DeviceRef,name:&'static str","let mut upload = |d:&DeviceRef,name:&str")==data
            elif name=='host.rs':
                assert frozen.replace('SkyArc 221 · Metal check','SkyArc 218 · Metal check')==data
            else:
                raise AssertionError(name)
            print('derivative difference, actual 221 proof remains authoritative',name)
    host=PROOF/'src/platform/Apple/duo-nora.py'
    assert digest(host)==table['platform/Apple/duo-nora.py']
    print('221c R3 chain byte-identical files',len(identical),sorted(identical))
    for name in ('lab218.rs','route/nora.rs','scene.rs','geometry.rs','trial.rs','v219.rs','render.rs','v3.rs','../world.rs','../world/survey.rs'):
        f=(APPLE/name).resolve()
        assert digest(f)==table[str(f.relative_to(PROOF/'src'))]
    assert not (APPLE/'hiz219.rs').exists()
    r,t,v,h=[f.read_text() for f in (APPLE/'render.rs',APPLE/'trial.rs',APPLE/'v219.rs',host)]
    pos=0
    for hook in ['t.observe(', 't.submitting(', 'cmd.commit();', 't.committed219();',
                 't.diagnostic_finished(cmd);','probe.finish(', 't.save_photo(', '!receipt.commit()']:
        pos=r.index(hook,pos)+len(hook)
    assert t.index('Duo capture allocation failed')<t.index('addPresentedHandler')<t.index('addCompletedHandler')<t.index('self.frames.push(Row')
    assert 'probe.submissions.len()!=self.frames.len()' in t
    assert 'pub(crate) const EDGE_ENABLED: bool = true;' in v and 'Ok(None) => true' in v
    assert 'return (Self::A, if old' in (APPLE/'lab218.rs').read_text()
    for check in ("app['interrupted'] is False","r['status']=='4'","int(x['candidates'])<=int(x['batches'])",
                  'submitted < submit <= start < end', "show in (0,-1) and (mode!='nora' or clock<0)"):
        assert check in h
    print('221c default A, edge code present, V2 absent. I2 rejects interrupted/GPU failure and invalid counts; fixed captures permit missing present.')
if __name__=='__main__':
    verify()
