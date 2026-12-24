"""Only the offline clone. No new arms in this proof of the replay collector itself."""
from pathlib import Path
import difflib,hashlib,runpy,json,sys,os
D=Path(__file__).resolve().parents[1]
root=D/'jobs/E1'
V=D/'work/f232'; B=D.parents[1]/'228/F406/work/f230'
def sha(b):return hashlib.sha256(b).hexdigest()
def prepare():
    assert (root/'handoff.sha256').is_file() and sha((root/'handoff.sha256').read_bytes())=='c8018d8163632193f1216cd3f446a85698c7b543e962334c657778a42e1571bb'
    e=runpy.run_path(str(root/'assemble232.py'))
    contract=json.loads((root/'samples/v6/assembly.json').read_text())
    files={}
    for p,tag in e['PIN'].items():
        src=(B/p).read_bytes(); assert sha(src)==tag==contract[p]['input']
        code=e['patch'](src.decode(),p).encode()
        assert sha(code)==contract[p]['output']
        assert not (V/p).is_symlink() and (V/p).resolve().is_relative_to(V) and (V/p).stat().st_nlink==1
        assert (V/p).read_bytes() in [src,code]
        files[V/p]=code
    for f,code in files.items():
        if f.read_bytes()!=code:f.write_bytes(code)
        print(f.relative_to(V),sha(f.read_bytes()))
if __name__=='__main__':prepare()
