"""Apply only to isolated B sources, generate with dynamically loaded WGSL and check each library."""
import difflib,os,re,sys,shutil,subprocess,tempfile,traceback
from pathlib import Path
from variants import D,T,module,digest
B=D/'proof/M03stable'
def make(keys):
    assert re.fullmatch('[A-Za-z0-9_]+',keys)
    name='Mix'+keys
    dest=D/'proof'/name
    assert not dest.exists(),dest
    base=D/'assemble'
    base.mkdir(exist_ok=True)
    r=Path(tempfile.mkdtemp(prefix=name+'-',dir=base))
    orig=B/'src'
    root=r/'src'
    shutil.copytree(orig,root)
    def snapshot(path):
        return {f.relative_to(path):f.read_text() for f in path.rglob('*.wgsl')}
    ref=snapshot(orig)
    edits={}
    for key in keys.split('_'):
        m=module(key)
        work=r/key
        shutil.copytree(orig,work)
        m.apply(work)
        cur=snapshot(work)
        assert ref.keys()==cur.keys() and ref!=cur
        for f,src in ref.items():
            if src==cur[f]:continue
            a,b=src.splitlines(True),cur[f].splitlines(True)
            for tag,i,j,k,l in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
                if tag!='equal': edits.setdefault(f,[]).append((i,j,b[k:l],key))
    diffs=[]
    for f,changes in sorted(edits.items()):
        before=ref[f].splitlines(True)
        after=before.copy()
        limit=len(before)+1
        for i,j,lines,key in sorted(changes,reverse=True):
            assert j<=limit and i<limit,(key,f,i,j,limit)
            after[i:j]=lines
            limit=i
        (root/f).write_text(''.join(after))
        diffs.extend(difflib.unified_diff(before,after,'a/'+str(f),'b/'+str(f)))
    (r/'patch.diff').write_text(''.join(diffs))
    (r/'authors.txt').write_text(''.join(digest(Path(__file__).parent/k/'patch.py')+' '+k+'\n' for k in keys.split('_')))
    with (r/'generate.log').open('w') as log:
        subprocess.run([D/'replay','apple::review::generate_211','--ignored','--exact','--nocapture'],env=dict(os.environ,TMPDIR=str(T),OUT_DIR=str(r)),cwd=root/'graphics',stdout=log,stderr=subprocess.STDOUT,check=True)
    assert '1 passed' in (r/'generate.log').read_text(), r
    fingerprints=[]
    for src in sorted(B.glob('*.metal')):
        out=r/src.name
        for pat in [r'\[\[(?:texture|sampler|buffer)\(\d+\)\]\]',r'^(?:vertex|fragment|kernel)\s+\S+\s+\w+\(',r'tracer.intersect\(']:
            assert re.findall(pat,src.read_text(),re.M)==re.findall(pat,out.read_text(),re.M),(out,pat)
        fingerprints.append(digest(out)+'  '+src.name+'\n')
    assert len(fingerprints)==7 and digest(B/'hardware.metal')!=digest(r/'hardware.metal'),r
    (r/'SHA256SUMS').write_text(''.join(fingerprints))
    r.rename(dest)
    print('ok',name,flush=True)
if __name__=='__main__':
    failed=[]
    for keys in sys.argv[1:]:
        try:make(keys)
        except Exception:traceback.print_exc();failed.append(keys)
    if failed:sys.exit(str(failed))
