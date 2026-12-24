"""Verify no extra outputs and byte equality of independently produced tables and manifests."""
from pathlib import Path
import sys,hashlib,os
job=Path(__file__).resolve().parent
assert Path.cwd()==job and Path(os.environ['TMPDIR'])==job/'tmp'
assert __debug__ and sys.dont_write_bytecode and len(sys.argv)==3
def inspect(folder):
    assert folder.parent==job and folder.is_dir() and not folder.is_symlink()
    assert all(p.is_file() and not p.is_symlink()for p in folder.iterdir())
    return {p.name:p for p in folder.iterdir()}
count=0
for reference,dest in zip(('fixed','stage'),sys.argv[1:]):
    assert dest.isalnum() and dest not in ('fixed','stage')
    before=inspect(job/reference);after=inspect(job/dest)
    assert before.keys()==after.keys()
    for name in sorted(before):
        sha=hashlib.sha256();n=0
        with before[name].open('rb')as a,after[name].open('rb')as b:
            while True:
                block=a.read(65536)
                assert block==b.read(65536),name
                if not block:break
                sha.update(block);n+=len(block)
        print('same',reference+'/'+name,dest+'/'+name,n,sha.hexdigest())
        count+=1
assert count==30
print('identical tables and manifests',count)
