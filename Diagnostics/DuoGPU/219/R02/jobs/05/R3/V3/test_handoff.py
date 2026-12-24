"""In-memory checks of the V3 handoff. No application, Metal or device session."""
import csv
from pathlib import Path
import inspect
import patch
import static_check as sc


def compare():
    old=sc.module(sc.J.parent/'R2'/'V3')
    for symbol in ('draw_tap','hooks','pipeline','tap'):
        assert inspect.getsource(getattr(old,symbol))==inspect.getsource(getattr(patch,symbol)),symbol
    for symbol in ('MAIN','BEFORE','CANCEL','FINISH','ENTRY','CLOSE','ABORT','OBSERVE'):
        assert getattr(old,symbol)==getattr(patch,symbol),symbol
    assert (old.HERE/'v3.rs').read_text().replace('no V-A port candidate or visible geometry',
        'no V-A port candidate or positive port geometry control')==(patch.HERE/'v3.rs').read_text()
    print('220 V3 scene, draw tap, frame hooks, PSOs unchanged. Primary v3.rs only updates failure text.')
    for edge in (False,True):
        files=sc.before(False,edge)
        added,changed=patch.prepare(files.__getitem__)
        assert set(added)=={'v3.rs','v3_core.rs'}
        assert '// V219 city begin' in changed['scene.rs']
        a=changed['render.rs']
        sequence=['scene.encode(', 'scene.receipt219.take()', 'self.layer.next_drawable()', 'scene.cancel_uploads(cmd);',
                  'scene.v3_close("drawable canceled before submission")','cmd.present_drawable(drawable);',
                  'cmd.commit();','t.committed219();','t.diagnostic_finished(cmd);','probe.finish(cmd,','!receipt.commit()']
        pos=0
        for literal in sequence:
            pos=a.index(literal,pos)+len(literal)
        assert a.count('cmd.wait_until_completed();')==files['render.rs'].count('cmd.wait_until_completed();')
        assert 'if let (Some(receipt), Some(t)) = (receipt219, trial)' in a
    assert (sc.J/'V1/c04b219.rs').read_bytes()==(sc.J/'C04/src/c04b219.rs').read_bytes()
    print('R3 V1 and C04 contents match, cancel and commit order confirmed, no V3 waits.')


def archive():
    for name,n,samples in [('vsFixed',28,1),('VS01',10,5)]:
        path=sc.D/'images/b220'/(name+'.csv')
        with path.open() as f: rows=list(csv.DictReader(f))
        vs=[r for r in rows if r['arm']=='VS']
        assert len(vs)==n==len({(r['period'],r['image']) for r in vs})
        for r in vs:
            a=[x for x in rows if x['arm']=='A' and (x['period'],x['image'])==(r['period'],r['image'])]
            assert len(a)==int(r['a_samples'])==samples and int(r['beyond'])==0
            if samples==1:assert r['sha256']==a[0]['sha256']==r['base_sha']
        print(name,n,'VS rows inside recorded baseline; read-only CSV evidence, no new images')


if __name__=='__main__':
    compare()
    archive()
