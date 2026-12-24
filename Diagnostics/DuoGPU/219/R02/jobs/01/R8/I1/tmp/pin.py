from pathlib import Path
from hashlib import sha256
import os
D=Path(os.environ['D'])
O=Path(os.environ['O'])
paths=[]
for line in (O/'inputs.sha256').read_text().splitlines():
    digest,name=line.split('  ',1)
    if '/jobs/01/R6/' in name or ('/reviews/R6/01/' in name and '/input/C03/' not in name):
        name=name.replace('/R6/','/R7/')
    elif '/jobs/01/R7/' in name:
        name=name.replace('/R7/','/R8/')
        if name.endswith(('I2/binding.py','I2/duo-map-cut.py')):
            continue
    else:
        assert sha256(Path(name).read_bytes()).hexdigest()==digest,name
    paths.append(Path(name))
paths.extend([D/'jobs/01/R8/I2'/n for n in ['use_ticket.rs','cause_patch.py','cause_slot.rs']])
paths.extend([D/'reviews/R6/01/input.sha256',D/'reviews/R6/01/input/I1/full/graphics/src/apple/meter.rs',
              D/'reviews/R6/01/input/I1/full/graphics/src/apple/render.rs',D/'reviews/R6/01/input/I1/full/graphics/src/apple/mod.rs',
              D/'reviews/R6/01/input/I1/lean/full/graphics/src/apple/meter.rs',
              D/'reviews/R6/01/input/I1/lean/full/graphics/src/apple/render.rs',D/'reviews/R6/01/input/I1/lean/full/graphics/src/apple/mod.rs'])
assert len(paths)==len(set(paths))
Path('inputs.sha256').write_text(''.join(sha256(p.read_bytes()).hexdigest()+'  '+str(p)+'\n' for p in paths))
print('pinned',len(paths))
