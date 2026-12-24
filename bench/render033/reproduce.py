"""Offline, immutable replay from the R31 assembled baseline to the device-tested source."""
from duo223 import *
from difflib import unified_diff
base=H/'assembled'
dest=Path(os.environ['L'])/'source'
def plain(p):return p.read_bytes().decode('utf-8').splitlines(keepends=True) if p.exists() else []
def delta(before,after,old,new):
    for file in sorted(old.keys()|new.keys()):
        if old.get(file)==new.get(file):continue
        a,d=before/file,after/file
        yield f'diff --git a/{file} b/{file}\n'
        if not a.exists():yield 'new file mode 100644\n'
        if not d.exists():yield 'deleted file mode 100644\n'
        for line in unified_diff(plain(a),plain(d),'a/'+file if a.exists() else '/dev/null','b/'+file if d.exists() else '/dev/null',n=4):
            yield line if line.endswith('\n') else (line+'\n\\ No newline at end of file\n')
def verify_replay(replay,patch):
    require(not replay.exists(),'replay exists')
    subprocess.run(['cp','-cR',str(base),str(replay)],check=True)
    for extra in [['--check'],[]]:
        subprocess.run(['git','apply','--whitespace=nowarn',*extra,str(patch)],cwd=replay,check=True)
    require(manifest(replay)==(root/'source.sha256').read_text(),'replay source mismatch')
def replay():
    m=verified(); assert b==225
    old=tree(base);new=tree(W)
    pins=manifest(inputs)
    require(pins==manifest(Path(os.environ['I'])),'R31 changed')
    require(manifest(W)==(root/'source.sha256').read_text() and m['source']==sha(root/'source.sha256'),'source drift')
    patch=''.join(delta(base,W,old,new)).encode()
    location=H/'work'/('patch-replay-'+stamp())
    p=H/'tests'/('patch-'+stamp()+'.diff')
    with p.open('xb')as f:f.write(patch)
    verify_replay(location,p)
    print('verified',location,sha(p),len(patch),flush=True)
    if not dest.exists():
        dest.mkdir(parents=True)
        (dest/'R31-to-225.patch').write_bytes(patch)
        (dest/'assembled.sha256').write_text(manifest(base))
        (dest/'source.sha256').write_text(manifest(W))
        (dest/'input.sha256').write_text(pins)
        c.output(dest/'changes.csv',[dict(file=k,assembled=old.get(k),b225=new.get(k))for k in sorted(old.keys()|new.keys())if old.get(k)!=new.get(k)])
        put(dest/'replayed.json',dict(date=now(),assembled=sha(dest/'assembled.sha256'),patch=sha(p),input=sha(dest/'input.sha256'),applied=m['source'],location=str(location),bundle=sha(cert),items=len(new)))
    require((dest/'R31-to-225.patch').read_bytes()==patch and sha(dest/'source.sha256')==m['source'],'payload drift')
if __name__=='__main__':replay()
