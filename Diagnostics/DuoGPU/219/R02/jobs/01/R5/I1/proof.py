"""Read frozen inputs and prove delivered diffs on small, author-owned copies."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile

import patch
from selfcheck import HERE,check

D=patch.D
R4=D/'jobs/01/R4'
PRIOR=R4/'I1'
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
    verify_manifest(D/'reviews/R4/01/input',D/'reviews/R4/01/input.sha256')
    verify_manifest(R4,D/'reviews/R4/01/input.sha256','I1/')
    verify_manifest(PRIOR,PRIOR/'source.sha256')
    verify_manifest(B,D/'baseline/218.sha256','graphics/src/apple/')
    verify_manifest(D/'baseline/A1',D/'baseline/A1.sha256')
    check((HERE/'intake/decision.md').read_bytes()==(D/'reviews/R4/01/decision.md').read_bytes(),'decision')
    for reviewer in ('N01','J01'):
        rel=reviewer+'/report.md'
        check((HERE/'intake'/rel).read_bytes()==(R4/rel).read_bytes(),'original '+reviewer)
    for name in (*patch.FILES[1:],'b219-offline.json'):
        check((HERE/name).read_bytes()==(PRIOR/name).read_bytes(),'R4 drift '+name)
    print('Both original reviews, decision, all eight default meter/ sources and default b219 JSON unchanged')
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
    runtime=['patch.py',*patch.FILES,'slope.py']
    overlay=['lean_patch.py','lean/runtime.sha256']+[
        str(Path('lean/full')/patch.APPLE/n) for n in (*patch.FILES,*patch.PIN)]
    for rel in runtime+overlay:
        (author/rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PRIOR/rel,author/rel)
    run(author,'r4-to-r5.diff')
    compare(author,runtime)
    run(author,'lean/r4-to-r5.diff')
    compare(author,overlay)
    run(author,'lean/r4-to-r5.diff',True)
    run(author,'r4-to-r5.diff',True)
    for name in runtime+overlay:
        check((author/name).read_bytes()==(PRIOR/name).read_bytes(),'author reverse '+name)
    check(not list(root.rglob('*.rej')),'rejected hunk')
    print('All four diffs forward and reverse byte-exact. Scratch',root)


if __name__=='__main__':
    replay()
