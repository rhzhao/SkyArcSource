from pathlib import Path
from hashlib import sha256
import os
D=Path(os.environ['D'])
O=Path(os.environ['O'])
J=Path(os.environ['J'])
paths=[]
for line in (O/'inputs.sha256').read_text().splitlines():
    digest,name=line.split('  ',1)
    if any(x in name for x in ['/reviews/R5/01/', '/jobs/01/R5/']):
        name=name.replace('/R5/','/R6/')
    elif any(x in name for x in ['/jobs/01/R6/I2/', '/jobs/01/R6/C03/']):
        name=name.replace('/R6/','/R7/')
    elif name.endswith('/05/R6/V1/api.md'):
        assert Path(name).read_bytes()==(D/'reviews/R6/05/input/V1/api.md').read_bytes()
    else:
        assert sha256(Path(name).read_bytes()).hexdigest()==digest,name
    paths.append(Path(name))
paths.extend([D/'jobs'/name for name in ('02/R5/G1/selector_policy.py','02/R5/G1/gc3.json','02/R5/G1/gc3_deltas.json',
              '05/R6/V3/host_hooks.py', '01/R7/C03/report.md','01/R7/I2/ledger_patch.py','01/R7/I2/use_patch.py',
              '01/R7/I2/duo-map-cut.py','01/R7/I2/binding.py')])
paths.extend([D/'reviews/R5/01/input/I2/duo-nora.py',D/'baseline/src218/graphics/build.rs',
              D/'baseline/src218/platform/Apple/duo-nora.py',D/'baseline/src218/platform/Apple/duo-flight.py'])
paths.extend([D/'reviews/R6/05/input.sha256',D/'reviews/R5/02/input.sha256'])
assert len(paths)==len(set(paths))
(J/'inputs.sha256').write_text(''.join(sha256(p.read_bytes()).hexdigest()+'  '+str(p)+'\n' for p in paths))
print('inputs',len(paths))
