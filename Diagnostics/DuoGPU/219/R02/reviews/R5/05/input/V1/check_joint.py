"""Read-only composition using frozen upstream hooks and R5 peer sources. No apply."""
from pathlib import Path
import importlib.util
import runpy
import sys

import frames
import patch
from assemble import HERE,D,A,reject,sha
from check_cpu import I2

SRC=A/patch.APPLE
R3=D/'reviews/R3'
I2_SRC=R3/'01/input/I2'
V3=HERE.parent/'V3'


def load(folder):
    spec=importlib.util.spec_from_file_location('peer_'+folder.name,folder/'patch.py')
    peer=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(peer)
    return peer


def before():
    i2,i1,c03,g1=[load(R3/group/'input'/name) for group,name in
                   (('01','I2'),('01','I1'),('01','C03'),('02','G1'))]
    names={'trial.rs','mod.rs','render.rs','geometry.rs','scene.rs','pipeline.rs','host.rs','inputs.rs','notes.rs'}
    names.update(n for n,_,_ in g1.host_edits()+g1.installed_edits())
    src={n:(SRC/n).read_text() for n in names}
    assert i2.RENDER not in i2.FILES
    src['trial.rs']=i2.trial(src['trial.rs'])
    assert src['trial.rs']==(I2/'trial.rs').read_text()
    src['ui.rs']=i1.transform('ui.rs',(SRC/'ui.rs').read_text(),False)
    src.update({p.name:s for p,s in patch.plan(A).items()})
    src['render.rs']=i2.render(src['render.rs'])
    for name in ('mod.rs','render.rs','host.rs'):
        src[name]=i1.hooks_source(name,src[name],False)
    for rel,old,new in c03._edits():
        n=Path(rel).name
        if n in src: src[n]=patch._once(src[n],old,new)
    return g1.host_sources(src,g3=True,gc3=True)


def ordered(s,*tokens):
    prev=-1
    for token in tokens:
        prev=s.index(token,prev+1)


def check():
    pins=[(h,Path(n)) for line in (V3/'partners.sha256').read_text().splitlines()
                      if '/R5/V1/' in line for h,n in [line.split(None,1)]]
    assert len(pins)>=5 and all(sha(n)==h for h,n in pins)
    print('V3 partner pins for V1',len(pins),'matched')
    v3=load(V3)
    prior=before()
    additions,edits=v3.prepare(prior.__getitem__)
    out=prior|additions|edits
    assert 'v3_vb.rs' not in out and 'v3_merge.rs' not in out
    reject(patch.finish_hook,out['mod.rs'])
    reject(v3.hooks,out['mod.rs'],out['scene.rs'],out['render.rs'])
    prior2=prior|{'mod.rs':patch.finish_hook(prior['mod.rs'])}
    reject(v3.prepare,prior2.__getitem__)
    for name,text in (edits|additions).items():
        path=V3/'full/VA'/patch.APPLE/name
        assert text==path.read_text(),name
    print('I2/I1 -> V1 -> C03 hooks -> G1 -> V3 source assembly equal to R5 V3/VA',
          len(edits|additions),'files, duplicate close hooks rejected both orders')
    motion=runpy.run_path(str(I2_SRC/'motion_patch.py'))['transform']
    out['trial.rs']=motion(prior['trial.rs'])
    assert motion(out['trial.rs'],True)==prior['trial.rs']
    mp=runpy.run_path(str(I2_SRC/'map_patch.py'))
    for rel in mp['FILES']:
        if rel==mp['HOST']: continue
        name=Path(rel).name
        raw=out[name]
        out[name]=mp['transform'](rel,raw)
        assert mp['transform'](rel,out[name],True)==raw
    print('Motion and map anchors and reverse transforms OK (in memory only)')
    mod,render,proof=out['mod.rs'],out['render.rs'],out['v3.rs']
    ordered(mod,'if t.finished(now)','geometry::v219::finish();','self.gpu.finalize_v3(v1_ok);','self.trial = None;')
    ordered(render,'let Some(targets) = Targets::new','self.abort_v3("render target allocation failed")',
            '// V1 target failure','t.interrupt();','self.failed = true;','return false;')
    ordered(render,'traffic219 = Some(t.nora_stats)','scene.receipt219.take()','self.layer.next_drawable()',
            't.nora_stats = previous;','scene.cancel_uploads(cmd);','scene.invalidate_shadows();',
            'self.abort_v3("drawable canceled before submission")','t.interrupt();','return false;',
            't.submitting(&self.submitted);','cmd.commit();','t.committed219();','t.diagnostic_finished(cmd);',
            'probe.finish(cmd,','receipt.commit()')
    ordered(render,'pub(super) fn finalize_v3','probe.publish(v1_ok)','V219 closed valid={valid}')
    ordered(proof,'fn publish(&mut self, v1_ok: bool)','!v1_ok','!self.evidence.complete()',
            'meta["lab"]["requested"] != "VO"','verify_final219(','close::join(','close::tail::publish(',
            'CLOSED.store(true')
    assert mod.count('geometry::v219::finish();')==render.count('V219 closed valid={valid}')==1
    assert all(x in out['v3_close.rs'] for x in [frames.HEADER,*frames.SCHEMAS.values()])
    assert 'std::fs::hard_link(&tmp, &dst)' in out['tail_io.rs']
    print('Abort before return, rollback before cancel, commit before tentative receipt, V1 -> V3 -> terminal order OK')
    assert 'EDGE_ENABLED: bool = false' in out['v219.rs']
    assert 'let words=unsafe{args.contents()' in v3.INDIRECT
    assert 'checked_mul(20)!=Some(at)' in v3.INDIRECT and '[ix.end-ix.start,1,ix.start,0,0]' in v3.INDIRECT
    assert 'proposal_executed' in (V3/'verify.py').read_text()
    assert 'append_port' in (V3/'v3_merge.rs').read_text()
    vb=(V3/'full/VB'/patch.APPLE/'v3.rs').read_text()
    assert 'self.vb.as_ref().is_some_and(|state| !state.complete())' in vb
    assert 'city[s.page].v3_indirect(e, s.first..s.first + s.count, &full, i, offset)?' in (V3/'v3_vb.rs').read_text()
    assert 'Duo start mode={mode} run={label} legs={}' in out['trial.rs']
    assert 'Duo done rows={} interrupted={}' in out['trial.rs']
    m=(V3/'mirror/mod.rs').read_text()
    assert 'cuts219(' not in m and 'witness_draw219(' not in m and 'mirror_original(' in m
    print('V3 optional interface source inspected only. No VB/VM/metal compilation or execution.')


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B check_joint.py')
    check()
