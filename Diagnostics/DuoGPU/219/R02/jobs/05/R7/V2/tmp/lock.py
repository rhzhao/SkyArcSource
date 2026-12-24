import pins,hashlib
from pathlib import Path
paths=[f for d in ('compat','compat7','receivers') for f in Path(d).rglob('*') if f.is_file()]+[Path('source-take.sha256')]
for p in paths:
    assert not p.is_symlink() and p.name!='.DS_Store'
Path('compat.sha256').write_text(''.join(pins.digest(p.absolute())+'  '+str(p)+'\n' for p in sorted(paths)))
exec(Path('tmp/take.py').read_text())
