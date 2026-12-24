"""Only the review cohort and optional C03 compatibility fixture, in memory."""
import importlib.util
from pathlib import Path
import runpy
import patch

D=patch.BASE
B=D/'baseline/src218'
A=B/patch.APPLE
HOST=D/'reviews/R5/01/input'
G1=D/'jobs/02/R3/G1'
def load(path):
    spec=importlib.util.spec_from_file_location(path.name+'_patch',path/'patch.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def before(folder, c03_path=HOST/'C03', *, with_g1=True):
    # R5 apply does not call apply_hooks: only C03 does that.
    i2,i1,c03=load(HOST/'I2'),load(HOST/'I1'),load(c03_path)
    assert i2.RENDER not in i2.FILES and 'render.rs' not in i1.FILES
    src={n:(A/n).read_text() for n in ('mod.rs','render.rs','geometry.rs','scene.rs','pipeline.rs','trial.rs','host.rs','inputs.rs','notes.rs','lab218.rs','ui.rs')}
    src['trial.rs']=i2.transform(i2.TRIAL,src['trial.rs'])
    assert src['trial.rs']==(HOST/'I2/full'/patch.APPLE/'trial.rs').read_text()
    src['ui.rs']=i1.transform('ui.rs',src['ui.rs'])
    v1=load(folder/'V1')
    plan=v1.plan(B)
    src.update({k.name:v for k,v in plan.items()})
    src['render.rs']=i2.render(src['render.rs'])
    for n in ('mod.rs','host.rs','render.rs'):
        src[n]=i1.hooks_source(n,src[n],False)
    for name,old,new in c03._edits():
        file=Path(name)
        if file.parent==patch.APPLE and file.name in src:
            src[file.name]=patch._one(src[file.name],old,new)
    for name, tail in c03._appends():
        if Path(name).parent==patch.APPLE:
            src[Path(name).name]+=tail
    if not with_g1:
        return src
    g1=load(G1)
    for n,_,_ in g1.host_edits()+g1.installed_edits():
        if n not in src:
            src[n]=(A/n).read_text()
    if with_g1=='compat':
        # Private instance of G1 only. Extend both halves of its one literal
        # closing-anchor edit. Keep all C03 fields, no alternate shader or arm.
        post='            post: make(d, &post, "vs", "fs", false)?,\n'
        fields='            seq219: 0,\n            gen219: 0,\n'
        edits=list(g1.host_edits())
        hits=[i for i,(n,a,b) in enumerate(edits) if n=='pipeline.rs' and a==post+'        })']
        if len(hits)!=1 or src['pipeline.rs'].count(post+fields+'        })')!=1:
            raise ValueError('unrecognized public initializer')
        i=hits[0]
        name,old,new=edits[i]
        edits[i]=(name,patch._one(old,post,post+fields),patch._one(new,post,post+fields))
        g1.host_edits=lambda:edits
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
