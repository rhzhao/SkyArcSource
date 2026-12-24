import hashlib,os,pathlib,shutil
from pathlib import Path
import sys
d=Path(os.environ['D'])
n=sys.argv[1]
folder=d/f'src{n}'
folder.mkdir()
paths={l[66:] for l in (Path(os.environ['P'])/'sources-final.sha256').read_text().splitlines()}
paths.update(str(x) for x in Path('crates/sky-sim/src').rglob('*.rs'))
paths.update(str(x) for x in Path('bench/render024').rglob('*.*'))
with (d/f'sources{n}.sha256').open('w') as f:
 for name in sorted(paths):
    p=Path(name)
    f.write(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+name+'\n')
    if p.suffix not in ('.rs','.toml','.sh','.lock','.wgsl','.metal','.py'):continue
    dst=folder/p
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(p,dst)
