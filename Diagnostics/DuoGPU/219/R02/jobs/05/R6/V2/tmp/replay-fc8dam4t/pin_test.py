"""Negative pins in a private fixture only. Keep the initial source intact."""
from pathlib import Path
import tempfile
from unittest.mock import patch
import sys
import pins

def run():
    if not __debug__ or not sys.dont_write_bytecode:
        raise RuntimeError('use python3 -Bu pin_test.py')
    entries=pins.verify()
    tmp=pins.J/'tmp'
    tmp.mkdir(exist_ok=True)
    assert tmp.resolve(strict=True)==tmp
    out=Path(tempfile.mkdtemp(prefix='badpins-',dir=tmp))
    fixed=['review-inputs.sha256','compat.sha256','cohort.sha256','interface.sha256','ref_core.rs','ref_indirect.rs']
    for name in fixed+[n[len(pins.SELF):] for n in entries if n.startswith(pins.SELF)]:
        dest=out/name
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes((pins.J/name).read_bytes())
    raw=(pins.J/'partners.sha256').read_text()
    cases={}
    for label in ('C03','I2','I1'):
        old='reviews/R5/01/input/'+label+'/patch.py'
        cases['R3 '+label]=raw.replace(old,'jobs/01/R3/'+label+'/patch.py')
    for label in ('V3/v3_close.rs','V3/minimal-vb.patch','V1/collector.py','V3/host_hooks.py','V3/indirect.rs'):
        cases['absent '+label]=''.join(row for row in raw.splitlines(True) if not row.endswith('/'+label+'\n'))
    cases['duplicate']=raw+raw.splitlines(True)[0]
    cases['mixed C04']=raw.replace('C04/src/c04b219.rs','V1/c04b219.rs')
    with patch.object(pins,'J',out),patch.object(pins,'PEERS',out/'cohort'):
        manifest=out/'partners.sha256'
        manifest.write_text(raw)
        pins.verify()
        for label,bad in cases.items():
            assert raw!=bad
            manifest.write_text(bad)
            try: pins.verify()
            except ValueError as err:
                assert 'duplicate pin' in str(err) or 'partner list differs' in str(err)
                print('rejected',label)
            else: raise AssertionError(label)
        manifest.write_text(raw)
        with (out/'compat/C03/src/lab218_tail.rs').open('ab') as f:
            f.write(b'//drift')
        try: pins.verify()
        except ValueError as err:
            assert 'changed compat/C03/src/lab218_tail.rs' in str(err)
            print('rejected changed R6 registry')
        else: raise AssertionError('changed R6 registry accepted')
    pins.verify()
    print('PASS',len(cases)+1,'negative pins')

if __name__=='__main__':
    run()
