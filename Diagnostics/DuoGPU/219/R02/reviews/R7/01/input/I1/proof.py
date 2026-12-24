"""Read frozen inputs and prove delivered diffs on small, author-owned copies."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile

import patch
from selfcheck import HERE,check

D=patch.D
R6=D/'jobs/01/R6'
PRIOR=R6/'I1'
B=D/'baseline/src218'


def verify_manifest(root,path,prefix=''):
    checked=0
    for line in path.read_text().splitlines():
        digest,rel=line.split('  ',1)
        if rel.startswith(prefix):
            check(sha256((root/rel).read_bytes()).hexdigest()==digest,'input drift '+rel)
            checked+=1
    check(checked,'empty inputs '+str(path))
    print(path,prefix,checked,'verified')


def compare(folder,names):
    for rel in names:
        check((folder/rel).read_bytes()==(HERE/rel).read_bytes(),'mismatch '+str(rel))


def replay():
    verify_manifest(D/'reviews/R6/01/input',D/'reviews/R6/01/input.sha256')
    verify_manifest(R6,D/'reviews/R6/01/input.sha256','I1/')
    verify_manifest(PRIOR,PRIOR/'source.sha256')
    for family,revision,author,names in [
            ('02','R5','G1','patch.py gp219.rs host_hooks.py selector_policy.py gc3.json gc3_deltas.json'),
            ('05','R6','V1','api.md patch.py v219.rs c04b219.rs'),
            ('05','R6','V3','api.md patch.py host_hooks.py v3.rs v3_core.rs v3_close.rs tail_io.rs')]:
        review=D/'reviews'/revision/family
        pinned={file:digest for digest,file in (line.split('  ',1) for line in
                 (review/'input.sha256').read_text().splitlines())}
        for name in names.split():
            rel=author+'/'+name
            current=(D/'jobs'/family/revision/rel).read_bytes()
            check(current==(review/'input'/rel).read_bytes() and sha256(current).hexdigest()==pinned[rel],
                  'peer input drift '+rel)
        print(author,revision,len(names.split()),'used files match frozen review')
    print('V1 api.md matches final R6/05, superseding the earlier R6 I1 doc pin only')
    verify_manifest(B,D/'baseline/218.sha256','graphics/src/apple/')
    verify_manifest(D/'baseline/A1',D/'baseline/A1.sha256')
    check((HERE/'intake/decision.md').read_bytes()==(D/'reviews/R6/01/decision.md').read_bytes(),'decision')
    for reviewer in ('N01','J01'):
        rel=reviewer+'/report.md'
        check((HERE/'intake'/rel).read_bytes()==(R6/rel).read_bytes(),'original '+reviewer)
    for name in (*patch.FILES[1:],'b219-offline.json','b219-v4.json','slope.py','residency.py','residency_check.py','b221-residency.json'):
        check((HERE/name).read_bytes()==(PRIOR/name).read_bytes(),'R6 drift '+name)
    print('Both original reviews, decision, all eight default meter/ sources and default b219 JSON unchanged')
    for view in ('full','lean/full'):
        for name in (*patch.PIN,*patch.FILES[1:]):
            rel=Path(view)/patch.APPLE/name
            check((HERE/rel).read_bytes()==(PRIOR/rel).read_bytes(),'non-menu runtime change '+str(rel))
        menu=Path(view)/patch.APPLE/'meter.rs'
        worker='        let report = if let Some(worker) = t.worker.as_ref() {'
        body=(HERE/menu).read_text().split(worker)
        prior=(PRIOR/menu).read_text().split(worker)
        check(len(body)==len(prior)==2 and body[1]==prior[1], 'recovery changed '+view)
        check('report.handoff_safe()' in body[1] and 't.req.recovery.is_some()' in body[1]
              and '!self.gpu.meter_streaming()' in body[1], 'recovery contract '+view)
    print('R6 recovery body and complete report logic unchanged in both views, no causal input')
    print('Both 13-file views differ from R6 only in meter.rs. Public hook sources unchanged')
    root=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='author-diffs-'))
    def run(folder,relative,reverse=False):
        subprocess.run(['/usr/bin/patch','-s','-f','-p1','-d',folder,'-i',HERE/relative]+
                       (['-R'] if reverse else []),check=True)
    def same(view):
        tree=HERE/view/patch.APPLE
        original={p.relative_to(tree):p.read_bytes() for p in tree.rglob('*') if p.is_file()}
        local={p.relative_to(root/patch.APPLE):p.read_bytes()
               for p in (root/patch.APPLE).rglob('*') if p.is_file()}
        check(len(original)==13 and local==original,'full-view mismatch '+view)
    (root/patch.APPLE/'meter').mkdir(parents=True)
    for name in patch.PIN:
        shutil.copyfile(B/patch.APPLE/name,root/patch.APPLE/name)
    run(root,'changes.patch')
    same('full')
    run(root,'lean/changes.patch')
    same('lean/full')
    run(root,'lean/changes.patch',True)
    same('full')
    run(root,'changes.patch',True)
    restored={p.relative_to(root/patch.APPLE):p.read_bytes()
              for p in (root/patch.APPLE).rglob('*') if p.is_file()}
    check(restored=={Path(n):(B/patch.APPLE/n).read_bytes() for n in patch.PIN},'218 reverse')
    author=root/'author'
    runtime=['patch.py',*patch.FILES,'slope.py','residency.py']
    overlay=['lean_patch.py','lean/runtime.sha256']+[
        str(Path('lean/full')/patch.APPLE/n) for n in (*patch.FILES,*patch.PIN)]
    for rel in runtime+overlay:
        (author/rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PRIOR/rel,author/rel)
    run(author,'r6-to-r7.diff')
    compare(author,runtime)
    run(author,'lean/r6-to-r7.diff')
    compare(author,overlay)
    run(author,'lean/r6-to-r7.diff',True)
    run(author,'r6-to-r7.diff',True)
    for name in runtime+overlay:
        check((author/name).read_bytes()==(PRIOR/name).read_bytes(),'author reverse '+name)
    check(not list(root.rglob('*.rej')),'rejected hunk')
    print('All four diffs forward and reverse byte-exact. Scratch',root)


if __name__=='__main__':
    replay()
