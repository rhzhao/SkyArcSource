"""Bounded, host-only scheduler failures on the actual mobile triangle stream."""
import os,re,subprocess
from pathlib import Path
h=Path(os.environ['H'])
tag=os.environ['SOLAR_CPU']
exe=re.findall(r'Running unittests .* \((.*)\)$',(h/'logs'/f'cpu-{tag}.log').read_text(),re.M)[-1]
for side in ('day','dusk'):
    for fail in ('second','reject','bin'):
        for i in range(3):
            log=h/'logs'/f'smoke-{tag}-{side}-{fail}-{i}.log'
            env=dict(os.environ,S07_WANT="0",S07_ARGS=f"--solar07 {side} --solar07-budget-mib 768",S07_FAULT=fail,S07_POINTS=str(h/'tests/mobile-f32x3.bin'))
            with log.open('xb') as out:
                r=subprocess.run([exe,'phone_s07_smoke','--ignored','--nocapture','--test-threads=1'],env=env,timeout=18,stdout=out,stderr=subprocess.STDOUT)
            text=log.read_text()
            assert r.returncode==0 and '1 passed; 0 failed;' in text and 'S07_TEST injected' in text and 'active snapshot=' not in text and 'frame table' not in text and 'Rejected(Budget)' in text,(log,text[-900:])
            assert fail!='second' or 'at_wait=true' in text
        print(side,fail,'3/3',flush=True)
