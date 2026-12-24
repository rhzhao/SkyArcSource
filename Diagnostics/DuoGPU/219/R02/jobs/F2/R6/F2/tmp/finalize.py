from pathlib import Path
from hashlib import sha256
import shutil,sys
def digest(p): return sha256(p.read_bytes()).hexdigest()
files=sorted(p for root in Path('.').iterdir() if root.name not in ('tmp','manifest.sha256') for p in ([root] if root.is_file() else root.rglob('*')) if p.is_file())
assert not any(p.is_symlink() for p in files)
assert sum(p.parts[0]=="generated" for p in files)==50
manifest=Path('manifest.sha256')
manifest.write_text(''.join(f'{digest(p)}  {p}\n' for p in files))
mock=Path("tmp")/sys.argv[1]
mock.mkdir()
frozen=mock/'input'/'F2'
for path in files+[manifest]:
    if path.parts[0]=='generated': continue
    q=frozen/path
    q.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(path,q)
(mock/'input.sha256').write_text(''.join(f'{digest(p)}  {p.relative_to(mock/"input")}\n' for p in sorted(frozen.rglob('*')) if p.is_file()))
print(len(files),digest(manifest))
