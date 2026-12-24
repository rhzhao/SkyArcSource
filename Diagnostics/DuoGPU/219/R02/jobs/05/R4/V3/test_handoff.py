"""Rebuild relevant 221c sources in memory, then exercise the R4 overlays."""
import hashlib, json, re, runpy
from pathlib import Path
import static_check as sc
import patch
R3=sc.J.parent/'R3'
P=sc.REAL/'graphics/src/apple'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def final(files):
    out=dict(files)
    i2=sc.D/'jobs/01/R3/I2'
    out['trial.rs']=runpy.run_path(str(i2/'motion_patch.py'))['transform'](out['trial.rs'])
    overlay=runpy.run_path(str(i2/'map_patch.py'))
    for name in overlay['FILES']:
        key=Path(name).name
        if key in out:
            out[key]=overlay['transform'](name,out[key])
    out['inputs.rs']=out['inputs.rs'].replace('let mut upload = |d:&DeviceRef,name:&str,dim:',"let mut upload = |d:&DeviceRef,name:&'static str,dim:")
    # Archived motion/map scripts were revised in place after packaging.
    # Match only the named off-path edits in the archived package.
    for name,edits in json.loads((patch.HERE/'overlay221.json').read_text()).items():
        for old,new in edits:
            out[name]=patch.one(out[name],old,new)
    return out

def archive():
    mix=json.loads((sc.D/'work/mix-dev221c/mix.json').read_text())
    for key in ('I2','I1','V1','C03','G1','V3'):
        entry=mix['patches'][key]
        p=Path(entry['path'])
        for label,name in [('patch','patch.py'),('motion','motion_patch.py'),('map','map_patch.py')]:
            if label in entry:
                same=sha(p/name)==entry[label]
                print(key,label,'same' if same else 'changed',sha(p/name),entry[label])
                if not same:assert key in ('I2','G1')
    files=sc.before(False,True,R3)
    v3=sc.module(R3/'V3')
    added,changed=v3.prepare(files.__getitem__)
    result=final({**files,**added,**changed})
    for name,src in result.items():
        actual=(P/name).read_text()
        if actual!=src:
            import difflib
            print(name,''.join(list(difflib.unified_diff(actual.splitlines(True),src.splitlines(True),n=1))[:9])[:900])
    assert all((P/n).read_text()==src for n,src in result.items())
    print('221c byte-identical',len(result),sorted(result))
    print('221c validator SHA',sha(sc.REAL/'platform/Apple/duo-nora.py'))

def handoff():
    import host_hooks
    flight=host_hooks.after_flush((sc.REAL/'platform/Apple/duo-flight.py').read_text())
    compile(flight,'optional-collector','exec')
    assert flight.index('V219 closed valid=true')<flight.index('# Keep the console attached')
    for line in (sc.J/'V2/interface.sha256').read_text().splitlines():
        digest,name=line.split()
        assert sha(sc.J/'V2'/name)==digest,name
    assert sha(sc.J/'V1/c04b219.rs')==sha(sc.J/'C04/src/c04b219.rs')
    for vb,vm,edge in [(False,False,False),(False,False,True),(False,True,False),(True,False,False)]:
        files=final(sc.plan(vb,vm,edge))
        a=files['render.rs']
        sequence=['scene.encode(', 'scene.receipt219.take()', 'self.layer.next_drawable()', 'scene.cancel_uploads(cmd);',
                  'scene.v3_close("drawable canceled before submission")','cmd.present_drawable(drawable);',
                  'cmd.commit();','t.committed219();','t.diagnostic_finished(cmd);','probe.finish(cmd,','!receipt.commit()']
        pos=0
        for literal in sequence:
            pos=a.index(literal,pos)+len(literal)
        assert a.count('cmd.wait_until_completed();')==(P/'render.rs').read_text().count('cmd.wait_until_completed();')
        assert 'probe.publish(v1_ok)' in a
        m=files['mod.rs']
        assert m.count('geometry::v219::finish()')==1
        assert m.index('if t.finished(now)')<m.index('geometry::v219::finish()')<m.index('self.gpu.finalize_v3(v1_ok)')<m.index('self.trial = None;',m.index('if t.finished(now)'))
        assert files['trial.rs']==(P/'trial.rs').read_text()
        assert files['pipeline.rs']==(P/'pipeline.rs').read_text() or vb
        assert files['scene.rs'].count('v3_tap =')==1
        dest=sc.OUT/('vb-full' if vb else 'vm-full' if vm else 'edge-full' if edge else 'va-full')
        dest.mkdir(exist_ok=True)
        for n,s in files.items(): (dest/n).write_text(s)
    print('R4 four flows: commit, I2 completion, V1 then V3 finalization, motion/map, no new wait')

if __name__=='__main__':
    archive()
    handoff()
