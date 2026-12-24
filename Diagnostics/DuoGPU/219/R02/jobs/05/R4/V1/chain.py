"""Read-only assembly model. First reconstruct and compare the frozen dev221c output."""
from pathlib import Path
import importlib.util, runpy, hashlib, json, os
import patch
D = patch.D
ROOT = D/'baseline/src218'
APP = ROOT/patch.APPLE
REAL = D/'packages/dev221c/proof/src'/patch.APPLE
MIX = D/'work/mix-dev221c/mix.json'


def peer(role, rev='R3'):
    folder = '05' if role.startswith('V') else '02' if role=='G1' else '01'
    path = D/'jobs'/folder/rev/role/'patch.py'
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if rev=='R3':
        expected=json.loads(MIX.read_bytes())['patches'][role]['patch']
        if sha!=expected:
            assert data==(D/'reviews/R3'/folder/'input'/role/'patch.py').read_bytes()
            print('script drift against mix.json, checking actual emitted bytes', role,expected)
    print(rev,role,sha)
    spec=importlib.util.spec_from_file_location('v1_'+rev+role, path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def before(v1,edge):
    i2,i1,c03,gp=[peer(r) for r in ('I2','I1','C03','G1')]
    names={'trial.rs','mod.rs','geometry.rs','scene.rs','render.rs','pipeline.rs','inputs.rs','host.rs','notes.rs'}
    names.update(n for n,_,_ in gp.host_edits()+gp.installed_edits())
    src={n:(APP/n).read_text() for n in names}
    assert i2.RENDER not in i2.FILES
    src['trial.rs']=i2.trial(src['trial.rs'])
    src['ui.rs']=i1.transform('ui.rs',(APP/'ui.rs').read_text(),False)
    assert hashlib.sha256(src['render.rs'].encode()).hexdigest()==v1.INPUTS[v1.RENDER]
    # Same as apply's preflight on the unchanged inputs. No simulated version of render_hook.
    plan=v1.plan(ROOT)
    if edge:
        plan[v1.CORE]=v1._edges(plan[v1.CORE])
    src.update({p.name:s for p,s in plan.items()})
    for path,old,new in c03._edits():
        name=Path(path).name
        if name in src: src[name]=patch._once(src[name],old,new)
    src['render.rs']=i2.render(src['render.rs'])
    for n in ('mod.rs','render.rs','host.rs'): src[n]=i1.hooks_source(n,src[n],False)
    return gp.host_sources(src,g3=True,gc3=True)


def assemble(src,v3,vb=False):
    additions,changes=v3.prepare(src.__getitem__,vb)
    out={**src,**additions,**changes}
    for kind in ('motion','map'):
        path=D/('jobs/01/R3/I2/'+kind+'_patch.py')
        assert path.read_bytes()==(D/'reviews/R3/01/input/I2'/path.name).read_bytes()
        api=runpy.run_path(str(path))
        edit=api['transform']
        if kind=='motion':
            prior=out['trial.rs']
            out['trial.rs']=edit(prior)
            assert edit(out['trial.rs'],True)==prior
        else:
            for rel in api['FILES']:
                if rel==api['HOST']:continue
                n=Path(rel).name
                prior=out[n]
                out[n]=edit(rel,prior)
                assert edit(rel,out[n],True)==prior
    return out


def frozen():
    old=assemble(before(peer('V1'),True),peer('V3'))
    assert json.loads(MIX.read_bytes())['args']['edge'] is True
    import difflib
    diff=[]
    for n,body in sorted(old.items()):
        observed=(REAL/n).read_text()
        if observed!=body:
            assert n in {'geometry.rs','host.rs','inputs.rs','render.rs','trial.rs'},n
            diff.extend(difflib.unified_diff(body.splitlines(True),observed.splitlines(True),
                                           'R3-current/'+n,'dev221c/'+n))
            if n=='geometry.rs':
                assert body.split('    pub(super) fn has_trees(')[0]==observed.split('    pub(super) fn has_trees(')[0]
            elif n=='render.rs':
                assert body.split('pub(super) mod map_cut219 {')[0]==observed.split('pub(super) mod map_cut219 {')[0]
            elif n=='trial.rs':
                assert body.replace('if self.motion219.is_some() { buffer219.flush()?; }\n        drop(buffer219);','buffer219.flush()?;')==observed
        print('221c', 'exact' if body==observed else 'peer drift',n,hashlib.sha256(observed.encode()).hexdigest())
    expected=Path(__file__).parent/'evidence/peer-drift.diff'
    assert expected.read_text()==''.join(diff)
    print('221c V1-related blocks exact, other deltas in peer-drift.diff')
    return old


def check(out):
    old=frozen()
    v3=peer('V3','R4')
    drafted=[]
    for edge in [False,True]:
        src=before(patch,edge)
        files=assemble(src,v3)
        for n in ['trial.rs','ui.rs','gp219.rs','host.rs','inputs.rs','notes.rs','trace.rs']:
            assert files[n]==old[n],n
        # Transplant only the V1/V3 changes over the exact 221c sources in
        # memory. Keep the actual I2/GP and map tail, even where R3 drifted.
        for name in ('geometry.rs','render.rs','trial.rs','inputs.rs','host.rs'):
            proof=(REAL/name).read_text()
            if name in ('geometry.rs','render.rs'):
                anchor='    pub(super) fn has_trees(' if name=='geometry.rs' else 'pub(super) mod map_cut219 {'
                assert files[name].split(anchor)[1]==old[name].split(anchor)[1]
                files[name]=files[name].split(anchor)[0]+anchor+proof.split(anchor)[1]
            else:
                assert files[name]==old[name]
                files[name]=proof
        assert files['trial.rs']==(REAL/'trial.rs').read_text()
        render=files['render.rs']
        tokens=['            scene.encode(', 'let mut receipt219 =','scene.experiment218.rejected == u32::MAX',
                't.interrupt();', 'self.layer.next_drawable()', 'scene.cancel_uploads(cmd);','t.observe(',
                'cmd.present_drawable(drawable);','t.submitting(&self.submitted);',
                '        cmd.commit();\n        // I2-220 postcommit','t.committed219();',
                't.diagnostic_finished(cmd);','probe.finish(cmd,','t.save_photo(cmd','!receipt.commit()']
        at=0
        for tok in tokens: at=render.index(tok,at)+len(tok)
        entry=files['mod.rs']
        a=entry.index('if t.finished(now) {')
        assert a<entry.index('geometry::v219::finish()',a)<entry.index('self.gpu.finalize_v3(v1_ok);',a)<entry.index('self.trial = None;',a)
        assert entry.count('geometry::v219::finish()')==1
        assert 'super::v3::observe_draw(self,width,&ix);' in files['geometry.rs']
        assert 'super::v3::begin_calls();' in files['scene.rs']
        assert ('EDGE_ENABLED: bool = true' in files['v219.rs'])==edge
        for n in ('geometry.rs','scene.rs','v219.rs','mod.rs','render.rs','trial.rs','v3.rs','v3_close.rs'):
            (out/(('edge_' if edge else 'plain_')+n)).write_text(files[n])
        print('R4','edge' if edge else 'default', 'hooks through motion and map, I2 unchanged, V1 before V3 seal PASS')
        drafted.append(files)
    assert [n for n in drafted[0] if drafted[0][n]!=drafted[1][n]]==['v219.rs']
    stand=patch.finish_hook((APP/'mod.rs').read_text())
    hooks=runpy.run_path(str(patch.D/'jobs/05/R4/V3/host_hooks.py'))
    original=(REAL.parents[2]/'platform/Apple/duo-flight.py').read_text()
    changed=hooks['after_flush'](original)
    compile(changed,'duo-flight.py','exec')
    assert changed.count("V219 closed valid=true")==1 and changed.count("V219 closed valid=false")==1
    assert 'V219 closed valid={valid}' in drafted[0]['render.rs'] and 'V219 closed valid={valid}' in stand
    print('221c collection race: V3 optional after_flush and both finalization paths share close marker PASS')
    assert stand.count('geometry::v219::finish()')==1
    for mod in (stand,drafted[0]['mod.rs']):
        try:patch.finish_hook(mod)
        except ValueError:continue
        raise AssertionError('duplicate finish hook')
    if os.getenv('V1_CHECK_VB'):
        v2=peer('V2','R4')
        src=before(patch,False)
        src.update(v2._adapter(*(src[n] for n in ('mod.rs','geometry.rs','scene.rs','pipeline.rs','render.rs','v219.rs'))))
        src.update({n:(v2.HERE/n).read_text() for n in v2.SOURCES})
        v3.prepare(src.__getitem__,True)
        print('R4 isolated V-B preflight PASS')
