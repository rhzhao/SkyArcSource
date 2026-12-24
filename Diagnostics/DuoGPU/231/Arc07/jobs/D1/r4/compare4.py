"""Compare all newly emitted files of two complete replays. Use no edits or copies."""
from pathlib import Path
import sys,hashlib
Q=Path(__file__).resolve().parent
def inventory(root):
    assert root.resolve()==root and root.parent==Q and root.is_dir()
    entries=sorted(root.iterdir());assert all(f.is_file()and not f.is_symlink() for f in entries)
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in entries}
def compare(sample,check):
    assert sample!=check
    a=inventory(sample);b=inventory(check)
    delta=[name for name in sorted(a.keys()|b.keys())if a.get(name)!=b.get(name)]
    print('first files',len(a),'second files',len(b),'differences',len(delta),delta)
    assert a==b and len(a)>=80
if __name__=='__main__':compare(Q/'verified',Q/sys.argv[1])
