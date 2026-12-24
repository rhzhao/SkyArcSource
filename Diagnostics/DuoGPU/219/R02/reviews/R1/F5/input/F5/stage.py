"""Regenerate five-library evidence in a fresh subdirectory of this job."""
from hashlib import sha256
from pathlib import Path
import sys
import tempfile

import patch


def stage():
    base = patch.D / 'baseline/A1'
    job = Path(__file__).resolve().parent
    dest = job/'evidence'
    if dest.exists():
        dest = Path(tempfile.mkdtemp(prefix='stage-', dir=job/'tmp'))
    else:
        dest.mkdir()
    print('Evidence:', dest)
    m1 = patch.D/'jobs/MSL/R1/M1'
    sys.path.insert(0, str(m1))
    import msl219
    print('M1 sha256', sha256(Path(msl219.__file__).read_bytes()).hexdigest())
    for mode in ('split', 'on'):
        target = dest/mode
        target.mkdir()
        for lib in patch.LIBS:
            name = lib + '.metal'
            src = (base/name).read_bytes().decode()
            (target/name).write_bytes(patch.transform(src, mode).encode())
        findings = msl219.check_set(base, target, mode)
        (dest/(mode+'.txt')).write_text(msl219.render(findings, mode)+'\n',encoding='utf-8')
        issues = [f for f in findings if f['level']!='INFO']
        print(mode, len(findings), 'findings;', len(issues), 'non-info')
        if issues:
            raise AssertionError(issues)


if __name__ == '__main__':
    stage()
