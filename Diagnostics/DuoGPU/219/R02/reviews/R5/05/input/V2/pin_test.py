"""Regression cases use private copies, never edit upstream manifests."""
from pathlib import Path
from tempfile import mkdtemp
import sys
from unittest.mock import patch
import pins

def run():
    if not __debug__ or not sys.dont_write_bytecode:
        raise RuntimeError('use python3 -Bu pin_test.py')
    src = pins.J
    tmp = src/'tmp'
    tmp.mkdir(exist_ok=True)
    assert tmp.resolve(strict=True) == tmp
    root = Path(mkdtemp(prefix='pins-',dir=tmp))
    for name in ['review-inputs.sha256','interface.sha256','minimal.patch',*pins.read(src/'interface.sha256')]:
        (root/name).write_bytes((src/name).read_bytes())
    current = (src/'partners.sha256').read_text().splitlines(True)
    cases = {}
    for short, prior in pins.STALE.items():
        target = '  jobs/05/R4/'+short+'\n'
        assert sum(s.endswith(target) for s in current)==1
        cases['stale '+short] = [prior+target if s.endswith(target) else s for s in current]
        cases['missing '+short] = [s for s in current if not s.endswith(target)]
    cases['duplicate'] = current+[current[0]]
    cases['mixed C04'] = [s.replace('jobs/05/R4/V1/c04b219.rs','jobs/05/R3/V1/c04b219.rs') for s in current]
    with patch.object(pins,'J',root):
        manifest = root/'partners.sha256'
        manifest.write_text(''.join(current))
        pins.verify()
        for kind, bad in cases.items():
            manifest.write_text(''.join(bad))
            try:
                pins.verify()
            except ValueError as error:
                assert 'partner list differs' in str(error) or 'duplicate or unsafe' in str(error)
                print('rejected',kind)
            else:
                raise AssertionError(kind)
    pins.verify()
    print('PASS',len(cases),'negative partner cases')

if __name__=='__main__':
    run()
