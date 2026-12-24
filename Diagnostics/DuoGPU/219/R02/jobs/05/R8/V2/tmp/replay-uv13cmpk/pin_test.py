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
    cases['wrong G1']=raw.replace('jobs/02/R5/G1/patch.py','jobs/02/R4/G1/patch.py')
    cases['wrong I2']=raw.replace('reviews/R6/01/input/I2/ledger_guard.py','reviews/R4/01/input/I2/ledger_guard.py')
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
        drift=['compat/C03/src/lab218_tail.rs','compat7/C03/src/lab218_tail.rs',
               'receivers/V1/collector.py','receivers/V3/host_hooks.py','compat7/I2/use_patch.py',
               'receivers/V3/c03-r7/collector.patch','compat7/I2/ledger_guard.py','receivers/V3/v3.rs',
               'source-take.sha256','owners8/V1/collector.py','owners8/V3/host_hooks.py',
               'owners8/V3/collector.patch','owners8/V3/c03-r7/collector.patch']
        for n in drift:
            f=out/n
            raw=f.read_bytes()
            replacement=out/'cohort'/Path(n).relative_to('receivers') if n.startswith('receivers/') else None
            if n.startswith('owners8/'):
                replacement=out/'receivers'/Path(n).relative_to('owners8')
            f.write_bytes(replacement.read_bytes() if replacement and replacement.is_file() else raw+b'//drift')
            try: pins.verify()
            except ValueError as err:
                assert 'changed '+n in str(err)
                print('rejected stale or changed',n)
            else: raise AssertionError(n)
            finally: f.write_bytes(raw)
    pins.verify()
    print('PASS',len(cases)+len(drift),'negative pins')

if __name__=='__main__':
    run()
