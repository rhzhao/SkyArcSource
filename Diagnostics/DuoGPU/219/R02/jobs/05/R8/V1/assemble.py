"""Generate and check only this delivery's review copies. No installation."""
import ast
import difflib
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import collector
import patch
from check_cpu import RUST, A, D, HERE
from check_collect import FLIGHT

R7=D/'reviews/R7/05'
PREV=R7/'input/V1'
MOD=patch.APPLE/'mod.rs'
HOST=Path('platform/Apple/duo-flight.py')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def frozen():
    manifest=R7/'input.sha256'
    assert sha(manifest)=='7c39dab2dd40318a5a6efb3eed3275e1a8b821877c8cfff99ca5246fc5dd8d7c'
    lines=manifest.read_text().splitlines()
    assert len(lines)==333
    for row in lines:
        h,n=row.split()
        assert sha(R7/'input'/n)==h,n
    decision=(R7/'decision.md').read_text()
    for role in ('N05','J05'):
        p=D/'jobs/05/R7'/role/'report.md'
        assert str(p)+' '+sha(p) in decision
        print(role,sha(p))
    assert sha(D/'baseline/218.sha256')=='82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'
    assert sha(D/'baseline/A1.sha256')=='03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'
    shaders=(D/'baseline/A1.sha256').read_text().splitlines()
    assert len(shaders)==7
    for line in shaders:
        h,name=line.split()
        assert sha(D/'baseline/A1'/name)==h
    print('R7 input 333/333 and 218 manifest, A1 7/7 OK')
    for rel in ('c04b219.rs','mirror/c04mirror219.rs'):
        src=HERE/rel
        assert src.read_bytes()==(D/'reviews/R7/05/input'/'C04/src'/src.name).read_bytes()
        print(rel,sha(src))
    assert sha(HERE/'mirror/c04mirror219.rs')=='72e61491238ab3acd59368c9e55ecaa2ddc03099471205827bfdf9f18998b8c4'


def diff(old,new):
    delta=[]
    for rel,text in new.items():
        a=('a/'+str(rel)) if rel in old else '/dev/null'
        delta.extend(difflib.unified_diff(old.get(rel,'').splitlines(True),text.splitlines(True),
                     fromfile=a,tofile='b/'+str(rel),n=3))
    return ''.join(delta)


def replay(before,delta,allowed=None):
    result=dict(before)
    src=delta.splitlines(keepends=True)
    n=0
    while n<len(src):
        assert src[n].startswith('--- ') and src[n+1].startswith('+++ b/')
        rel=Path(src[n+1][6:].strip())
        assert rel in (allowed if allowed is not None else (patch.GEOM,patch.SCENE,patch.CORE,patch.CUTTER,patch.RENDER,patch.APPLE/"mod.rs"))
        assert (src[n].strip()=='--- /dev/null')==(rel not in result)
        lines=before.get(rel,'').splitlines(keepends=True)
        dst=[]
        old=0
        n+=2
        while n<len(src) and src[n].startswith('@@ '):
            h=re.fullmatch(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@\n',src[n])
            a,count,b,added=map(lambda v:int(v or 1),h.groups())
            first=max(0,a-1)
            assert old<=first
            dst.extend(lines[old:first])
            old=first
            size=len(dst)
            assert len(dst)==b-1
            n+=1
            while n<len(src) and not src[n].startswith(('@@ ','--- ')):
                c,s=src[n][0],src[n][1:]
                assert c in ' +-'
                if c!='+':
                    assert lines[old]==s
                    old+=1
                if c!='-':
                    dst.append(s)
                n+=1
            assert old-first==count and len(dst)-size==added
        dst.extend(lines[old:])
        result[rel]=''.join(dst)
    return result


def reject(call,*args,**kw):
    try:
        call(*args,**kw)
    except ValueError:
        return
    raise AssertionError('unexpected installation or duplicate hook')


def main(generate):
    frozen()
    files=patch.plan(A)
    print('V1 patch + core + C04',patch.fingerprint())
    def record(rel,body):
        dst=HERE/rel
        if generate:
            dst.parent.mkdir(exist_ok=True,parents=True)
            assert dst.parent.resolve()==dst.parent and not dst.is_symlink()
            if dst.exists(): assert dst.stat().st_nlink==1
            dst.write_text(body)
        assert dst.read_bytes()==body.encode(),rel
    def delta(name,old,new):
        body=diff(old,new)
        assert body and replay(old,body,allowed=set(new))==new
        record(name,body)
        print(name,'in-memory replay OK',len(body.encode()),'bytes')
    for rel,body in files.items():
        record('full'/rel,body)
        subprocess.run([RUST/'rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout'],
                       input=body,text=True,cwd=HERE,stdout=subprocess.DEVNULL,check=True)
    print('rustfmt parse x5 OK')
    original={rel:(A/rel).read_text() for rel in files if rel not in patch.MODULES}
    prior={rel:(PREV/'full'/rel).read_text() for rel in files}
    assert files==prior
    print('All five engine files identical to frozen R7. Zero rendering delta.')
    delta('minimal.patch',original,files)

    from check_joint import before
    src=before(gp=False)
    mod=src['mod.rs']
    close=patch.finish_hook(mod,src['trial.rs'])
    reject(patch.finish_hook,(A/MOD).read_text(),src['trial.rs'])
    record('standalone'/MOD,close)
    delta('standalone-close.patch',{MOD:mod},{MOD:close})
    flight=FLIGHT.read_text()
    hook=collector.after_flush(flight,c03=5)
    ast.parse(hook)
    record(Path('standalone')/HOST,hook)
    delta('collector.patch',{HOST:flight},{HOST:hook})
    next_src=before(D/'reviews/R6/01/input/C03',gp=False)
    assert close==patch.finish_hook(next_src['mod.rs'],next_src['trial.rs'])
    next_hook=collector.after_flush(flight,c03=6)
    record(Path('c03-r6')/HOST,next_hook)
    delta('collector-c03-r6.patch',{HOST:flight},{HOST:next_hook})
    print('C03 R5/R6 standalone endpoints byte-identical. Collector revisions explicitly pinned.')
    c7=before(D/'reviews/R7/01/input/C03',gp=False)
    assert close==patch.finish_hook(c7['mod.rs'],c7['trial.rs'])
    print('R7 C03 source directly accepted, protocol 6. No compatibility shim.')
    import runpy
    peer=runpy.run_path(str(HERE.parent/'V3/host_hooks.py'))
    nora=HOST.with_name('duo-nora.py')
    raw=(FLIGHT.with_name(nora.name)).read_text()
    forwarded,flight3=peer['forward'](raw,flight)
    joint={HOST:collector.after_flush(flight3,c03=6),nora:forwarded}
    delta('joint-collector.patch',{HOST:flight,nora:raw},joint)
    for rel,body in joint.items():
        record(Path('joint')/rel,body)
    reject(collector.after_flush,peer['after_flush'](flight3,c03=6),c03=6)
    print('V3 proof forwarding with V1 collector only. Overlapping hosts rejected.')
    mirror={Path('mirror')/name:(HERE/'mirror'/name).read_text() for name in ('mirror_parent.rs','c04mirror219.rs')}
    delta('mirror-independent.patch',{},mirror)
    helpers={Path(n):(HERE/n).read_text() for n in ('collector.py','frames.py')}
    delta('from-r7.patch',{r:(PREV/r).read_text() for r in helpers},helpers)
    delta('model-only.patch',{}, {Path(n):(HERE/n).read_text() for n in ('index_model.py','index_model.rs')})
    delta('deferred-binding.patch',{}, {Path(n):(HERE/n).read_text() for n in ('binding_model.py','binding_oracle.rs')})
    for rel,begin,end in [
        (patch.GEOM,'    pub fn draw(','    pub(super) fn has_trees('),
        (patch.SCENE,"fn subset<'a>(",'// Same uniforms, material functions'),
        (patch.GEOM,'        let (i, index_type) = if count <= 65536 {','        Ok(Self {'),
        (patch.SCENE,'        let clip = planes(v.vp);\n        let cutoff =','        let proxy = if quad'),
        (patch.SCENE,'        let detail = if v.preview {','        if super::lab218::arm().city()')]:
        source=original[rel]
        pos=source.index(begin)
        block=source[pos:source.index(end,pos)]
        assert block in files[rel]
        print('218 immutable',rel.name,begin.strip(),hashlib.sha256(block.encode()).hexdigest())
    assert 'EDGE_ENABLED: bool = false' in files[patch.CORE] and 'EDGE_ENABLED: bool = true' not in files[patch.CORE]
    assert 'fn edge_photo(_args: impl IntoIterator<Item = String>) -> bool {\n    false' in files[patch.CORE]
    assert 'fn observe(_record: Record) {}' in files[patch.CORE]
    reject(patch.finish_hook,close)
    reject(patch.render_hook,files[patch.RENDER])
    reject(patch.transform,files[patch.GEOM],files[patch.SCENE])
    # All edge paths are sealed. No edge variant is built or executed.
    assert 'raise ValueError' in (HERE/'patch.py').read_text().split('def apply_edge_candidate(')[1].split('def apply(')[0]
    private=Path(tempfile.mkdtemp(prefix='assembly-',dir=HERE/'tmp'))
    for rel in (*patch.INPUTS,patch.APPLE/'trial.rs'):
        (private/rel).parent.mkdir(parents=True,exist_ok=True)
        (private/rel).write_bytes((A/rel).read_bytes())
    assert set(patch.apply(private))=={str(p) for p in files}
    assert all((private/p).read_text()==body for p,body in files.items())
    reject(patch.apply,private)
    print('Private fixture apply identical, duplicate rejected. No live installation.')


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode or sys.argv[1:] not in ([],['--generate']):
        raise SystemExit('python3 -B assemble.py [--generate]')
    os.environ['TMPDIR']=str(HERE/'tmp')
    main('--generate' in sys.argv)
