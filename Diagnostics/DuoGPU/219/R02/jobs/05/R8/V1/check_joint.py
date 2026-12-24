"""Read-only composition using frozen upstream hooks and R7 peer sources. No apply."""
from pathlib import Path
import importlib.util
import runpy
import sys

import frames
import patch
from assemble import HERE,D,A,reject,sha
from check_cpu import I2

SRC=A/patch.APPLE
G1=D/'reviews/R3/02/input/G1'
G5=D/'reviews/R5/02/input/G1'
OPS=D/'reviews/R6/01/input'
I2_SRC=OPS/'I2'
C03=D/'reviews/R5/01/input/C03'
C6=OPS/'C03'
C7=D/'reviews/R7/01/input/C03'
V3=D/'reviews/R7/05/input'/'V3'


def load(folder):
    spec=importlib.util.spec_from_file_location('peer_'+folder.name,folder/'patch.py')
    peer=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(peer)
    return peer


def before(c03_path=C03,gp=True,g1_path=G1):
    ops=C7.parent if c03_path==C7 else OPS
    i2,i1,c03,g1=map(load,[ops/'I2',ops/'I1',c03_path,g1_path])
    names={'lab218.rs','trial.rs','mod.rs','render.rs','geometry.rs','scene.rs','pipeline.rs','host.rs','inputs.rs','notes.rs'}
    names.update(n for n,_,_ in g1.host_edits()+g1.installed_edits())
    src={n:(SRC/n).read_text() for n in names}
    assert i2.RENDER not in i2.FILES
    src['trial.rs']=i2.transform(i2.TRIAL,src['trial.rs'])
    assert src['trial.rs']==(I2/'trial.rs').read_text()
    src['ui.rs']=i1.transform('ui.rs',(SRC/'ui.rs').read_text(),False)
    src.update({p.name:s for p,s in patch.plan(A).items()})
    src['render.rs']=i2.render(src['render.rs'])
    for name in ('mod.rs','render.rs','host.rs'):
        src[name]=i1.hooks_source(name,src[name],False)
    for rel,old,new in c03._edits():
        n=Path(rel).name
        if n in src: src[n]=patch._once(src[n],old,new)
    for rel,body in c03._appends():
        src[Path(rel).name]+=body
    assert src['lab218.rs'].count('pub(super) fn close_part(')==1
    assert src['lab218.rs'].count('pub(super) fn trial_closed(')==1
    assert src['mod.rs'].count('lab218::trial_closed();')==1
    assert patch.check_grace(src['trial.rs'])==800
    if not gp: return src
    return g1.host_sources(src,g3=True,gc3=True)


def ordered(s,*tokens):
    prev=-1
    for token in tokens:
        prev=s.index(token,prev+1)


def check(c03_path=C03,compare=True,gp=True):
    v3=load(V3)
    prior=before(c03_path,gp)
    mod0=prior['mod.rs']
    trial=prior['trial.rs']
    alone=patch.finish_hook(mod0,trial)
    one='lab218::close_part("V1", v1_ok);'
    three='lab218::close_part("V3", valid);'
    end='lab218::trial_closed();'
    gate='Duration::from_millis(800)'
    assert alone.count(one)==alone.count(end)==1 and three not in alone
    ordered(alone,'if t.finished(now)','geometry::v219::finish();',one,'V219 closed valid={v1_ok}',end,'self.action(Action::Home);')
    for mutant in (mod0.replace(end,''),mod0.replace(end,end+end),mod0.replace(end,one+end),alone):
        reject(patch.finish_hook,mutant,trial)
        reject(v3.prepare,(prior|{'mod.rs':mutant}).__getitem__)
    for mutant in (trial.replace(gate,'Duration::from_millis(799)'),trial.replace(gate,'Duration::from_secs(1)'),
                   trial.replace('match self.flush() {','self.flush().unwrap(); match self.flush() {'),
                   trial.replace('if now.duration_since(*self.end.get_or_insert(now))','if false && now.duration_since(*self.end.get_or_insert(now))')):
        reject(patch.finish_hook,mod0,mutant)
        reject(v3.prepare,(prior|{'trial.rs':mutant}).__getitem__)
    assert patch.check_grace(trial.replace(gate,'Duration::from_millis(950)'))==950
    print(c03_path,'standalone and joint reject 4 endpoint and 4 grace mutants, V1 accepts 950')
    additions,edits=v3.prepare(prior.__getitem__)
    out=prior|additions|edits
    if c03_path!=C03:
        ordered(out['pipeline.rs'],'let mut p = Self::picked(lib, a,','p.seq219 = super::lab218::next_programs_seq();',
                'p.gen219 = super::lab218::build_gen();','Ok(p)')
        ordered(out['scene.rs'],'self.experiment218.seq = pipes.seq219;',
                'self.experiment218.gen = pipes.gen219;','super::lab218::note_use(&self.experiment218);')
        assert 'unexpected.is_empty()' in out['lab218.rs']
        print('C03 program generation assignments and use-site records retained, no inference from request')
    assert 'v3_vb.rs' not in out and 'v3_merge.rs' not in out
    reject(patch.finish_hook,out['mod.rs'],trial)
    reject(v3.hooks,out['mod.rs'],out['scene.rs'],out['render.rs'])
    if compare:
        for name,text in (edits|additions).items():
            path=V3/'full/VA'/patch.APPLE/name
            assert text==path.read_text(),name
        print('I2/I1 -> V1 -> C03 hooks -> G1 -> V3 source equal to R7 V3/VA',len(edits|additions),'files')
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
    assert (mod+render).count(one)==(mod+render).count(three)==mod.count(end)==1
    ordered(mod,'if t.finished(now)','geometry::v219::finish();',one,'self.gpu.finalize_v3(v1_ok);','self.trial = None;',end,'self.action(Action::Home);')
    ordered(render,'let Some(targets) = Targets::new','self.abort_v3("render target allocation failed")',
            '// V1 target failure','t.interrupt();','self.failed = true;','return false;')
    ordered(render,'traffic219 = Some(t.nora_stats)','scene.receipt219.take()','self.layer.next_drawable()',
            't.nora_stats = previous;','scene.cancel_uploads(cmd);','scene.invalidate_shadows();',
            'self.abort_v3("drawable canceled before submission")','t.interrupt();','return false;',
            't.submitting(&self.submitted);','cmd.commit();','t.committed219();','t.diagnostic_finished(cmd);',
            'probe.finish(cmd,','receipt.commit()')
    ordered(render,'pub(super) fn finalize_v3','probe.publish(v1_ok)','V219 closed valid={valid}',three)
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
    vb=(V3/'patch.py').read_text()
    assert 'self.vb.as_ref().is_some_and(|state| !state.complete())' in vb
    assert 'city[s.page].v3_indirect(e, s.first..s.first + s.count, &full, i, offset)?' in (V3/'v3_vb.rs').read_text()
    assert 'Duo start mode={mode} run={label} legs={}' in out['trial.rs']
    assert 'Duo done rows={} interrupted={}' in out['trial.rs']
    m=(V3/'mirror/mod.rs').read_text()
    assert 'cuts219(' not in m and 'witness_draw219(' not in m and 'mirror_original(' in m
    print('V3 optional interface source inspected only. No VB/VM/metal compilation or execution.')


V2=D/'reviews/R7/05/input'/'V2'
V26=D/'reviews/R6/05/input/V2'


def reversible(src):
    # Directly reverse the complete Apple source delta against 218. No real checkout.
    import subprocess,tempfile
    from assemble import diff
    prior={Path(n):(SRC/n).read_text() for n in src if (SRC/n).is_file()}
    assert all(Path(n).name==n for n in src)
    after={Path(n):s for n,s in src.items()}
    body=diff(prior,after)
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as work:
        folder=Path(work)
        for n,s in prior.items(): (folder/n).write_text(s)
        for args,target in [([],after),(['-R','-E'],prior)]:
            subprocess.run(['/usr/bin/patch','-p1','-F','0','-f',*args],input=body.encode(),
                           cwd=folder,stdout=subprocess.PIPE,check=True)
            assert {Path(f.name):f.read_bytes() for f in folder.iterdir()}=={n:s.encode() for n,s in target.items()}


def optional_g5(v2,base):
    # Let the peer's original import resolve to its own module, and restore ours.
    try:
        sys.modules['patch']=v2
        overlay=runpy.run_path(str(V2/'g5.py'))
    finally:
        sys.modules['patch']=patch
    for old,new in (('gp.fine(', 'gp.faux('),('0..m.cut','1..m.cut')):
        assert old in base['scene.rs']
        reject(overlay['plan'],base|{'scene.rs':base['scene.rs'].replace(old,new)})
    edits=overlay['plan'](base)
    assert edits['scene.rs'].count(overlay['TELEMETRY'])==base['scene.rs'].count(overlay['TELEMETRY'])==2
    assert v2._terrain(edits['scene.rs'])==v2._terrain(base['scene.rs'])
    assert v2._terrain(edits['scene.rs']).count(overlay['TELEMETRY'])==1
    return edits


def matrix():
    from hashlib import sha256
    v3,v2=load(V3),load(V2)
    for h,n in [row.split() for row in (V26/'interface.sha256').read_text().splitlines()]:
        assert sha(V2/n)==sha(V26/n)==h
    merge=runpy.run_path(str(V3/'merge_probe.py'))['prepare']
    use=runpy.run_path(str(C7.parent/'I2/use_patch.py'))['transform']
    for c,cname in [(C03,'C5'),(C6,'C6'),(C7,'C7')]:
        hooks=(C7.parent if c==C7 else OPS)/'I2'
        motion=runpy.run_path(str(hooks/'motion_patch.py'))['transform']
        mapping=runpy.run_path(str(hooks/'map_patch.py'))
        for gp,gname in [(None,'off'),(G1,'G3'),(G5,'G5')]:
            tag=cname+'-'+gname
            try: base=before(c,gp is not None,gp or G1)
            except ValueError as err:
                assert c==C6 and gp and 'GP219 anchor count 0' in str(err) and 'post: make(' in str(err),err
                print(tag,'stop before VA/VM/VB',err)
                continue
            assert c!=C6 or not gp
            if c==C7:
                solo=patch.finish_hook(base['mod.rs'],base['trial.rs'])
                assert solo.count('lab218::close_part("V1", v1_ok);')==solo.count('lab218::trial_closed();')==1
                assert 'finalize_v3' not in solo and 'lab218::close_part("V3"' not in solo
                reject(patch.finish_hook,solo,base['trial.rs'])
                if gp:
                    g=load(gp)
                    reject(g.host_sources,base,g3=True,gc3=True)
                    bare=before(c,False,gp)
                    mark='            post: make(d, &post, "vs", "fs", false)?,'
                    assert bare['pipeline.rs'].count(mark)==1
                    reject(g.host_sources,bare|{'pipeline.rs':bare['pipeline.rs'].replace(mark,mark+' // drift')},g3=True,gc3=True)
                reversible(base|{'mod.rs':solo})
                print(tag,'V1 alone, unique registration and exact +/-', 'G1 rejects duplicate and drift' if gp else '')
            for mode in ('VA','VM','VB'):
                prior=base.copy()
                isolated=False
                if mode=='VB':
                    try:
                        adapter=v2._adapter(*(prior[n] for n in ('mod.rs','geometry.rs','scene.rs','pipeline.rs','render.rs','v219.rs')))
                    except ValueError as err:
                        assert gp==G5 and str(err)=='V2: main terrain differs from 218',err
                        print(tag,mode,'BLOCKED ordinary adapter:',err)
                        if c!=C7: continue
                        adapter=optional_g5(v2,prior)
                        isolated=True
                    prior.update(adapter)
                    prior.update({n:(V2/n).read_text() for n in v2.SOURCES})
                new,edits=merge(prior.__getitem__) if mode=='VM' else v3.prepare(prior.__getitem__,mode=='VB')
                if gp==G1 and c in (C03,C7):
                    folder=V3 if c==C03 else V3/'c03-r7'
                    for line in (folder/f'before-{mode}.sha256').read_text().splitlines():
                        h,n=line.split()
                        assert sha256(prior[n].encode()).hexdigest()==h,(tag,mode,n)
                    for n,s in (new|edits).items():
                        assert s==(folder/'full'/mode/patch.APPLE/n).read_text(),(tag,mode,n)
                out=prior|new|edits
                assert ('v3_merge.rs' in out)==(mode=='VM')
                assert ('v3_vb.rs' in out)==('hiz219.rs' in out)==(mode=='VB')
                assert 'EDGE_ENABLED: bool = false' in out['v219.rs']
                mod,render=out['mod.rs'],out['render.rs']
                hooks1=['geometry::v219::finish();','lab218::close_part("V1", v1_ok);',
                        'self.gpu.finalize_v3(v1_ok);','lab218::trial_closed();']
                assert all((mod+render).count(k)==1 for k in hooks1+['lab218::close_part("V3", valid);'])
                ordered(mod,'if t.finished(now)',*hooks1,'self.action(Action::Home);')
                assert out['pipeline.rs'].count('gp219: None,')==int(bool(gp))
                if c!=C03:
                    for n,keys in [('pipeline.rs',['seq219: 0,','gen219: 0,',
                            'p.seq219 = super::lab218::next_programs_seq();','p.gen219 = super::lab218::build_gen();']),
                            ('scene.rs',['self.experiment218.seq = pipes.seq219;', 'self.experiment218.gen = pipes.gen219;',
                                        'super::lab218::note_use(&self.experiment218);'])]:
                        for k in keys: assert out[n].count(k)==base[n].count(k)==1
                if c==C7:
                    ordered(out['pipeline.rs'],'seq219: 0,','gen219: 0,','post: make(')
                    assert 'use_line("encoded", s, "")' in out['lab218.rs']
                    assert 'lab218::use_submitted(' not in render
                    observed=use(render)
                    assert use(observed,True)==render
                    assert all(observed.count('lab218::'+m+'(')==1 for m in ['installed','use_submitted','use_dropped'])
                    reject(use,observed)
                out['trial.rs']=motion(prior['trial.rs'])
                assert motion(out['trial.rs'],True)==prior['trial.rs']
                for rel in mapping['FILES']:
                    if Path(rel).parent!=patch.APPLE: continue
                    n=Path(rel).name
                    prior_map=out[n]
                    out[n]=mapping['transform'](rel,prior_map)
                    assert mapping['transform'](rel,out[n],True)==prior_map
                reversible(out)
                print(tag,mode,'V2 g5.py isolated only' if isolated else 'ordinary',
                      'unique hooks, exact source +/-', 'I2 use +/-' if c==C7 else '',
                      'V3 full match' if gp==G1 and c in (C03,C7) else '')


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B check_joint.py')
    check()
    check(C6,False,False)
    check(C7,False,True)
    matrix()
