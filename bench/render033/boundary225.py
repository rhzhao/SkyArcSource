"""Check the fixed-build per-period budget edges on the Mac against the frozen mobile point stream."""
from pathlib import Path
import subprocess, os, re, math, csv, hashlib
H = Path(os.environ['H'])
log = H/'logs'
unit = 1<<20
binpath=Path(re.findall(r'Running unittests .* \((.*)\)$',(log/'cpu-final225.log').read_text(),re.M)[-1])
assert binpath.is_file()
fixture = H/'tests/mobile-f32x3.bin'
assert fixture.stat().st_size == 3720158 * 36
report=[]
for mask, period in enumerate(('day','dusk'),1):
    base = (log/f'smoke-final225-{period}.log').read_text()
    m=re.search(r'S07Budget debit=(\d+) existing=0 limit=(\d+) headroom=(\d+)',base)
    amount,limit,margin=map(int,m.groups())
    assert margin==8*unit and limit+margin==768*unit
    # A one-worker schedule is a second admissible plan. Its window and pool
    # need two planes instead of five, and a single worker's staging.
    def item(key):
        return int(re.search(r'\b'+key+r': (\d+)',base).group(1))
    planes,gather,plain,dusk=[item(k) for k in ('planes','gather','plain_workers','dusk')]
    assert planes%5==0 and (gather|plain|dusk)%2==0
    low=amount-(planes//5)*3-(gather+plain+dusk)//2
    upper=math.ceil((amount+margin)/unit)
    lower=math.ceil((low+margin)/unit)
    assert lower<upper
    for mib in sorted({upper-1,upper,lower-1,lower}):
        want=mask if mib>=lower else 0
        minimum=low if mib<upper else amount
        schedule='ordinary' if mib>=upper else ('one' if mib>=lower else 'fallback')
        env=dict(os.environ,S07_POINTS=str(fixture),S07_ARGS=f'--solar07 {period} --solar07-budget-mib {mib}',S07_WANT=str(want))
        path=log/f'edge-both225-{period}-{mib}.log'
        if not path.exists():
            with path.open('xb')as f:
                proc=subprocess.run([str(binpath),'phone_s07_smoke','--ignored','--nocapture','--test-threads=1'],stdout=f,stderr=subprocess.STDOUT,env=env,timeout=25)
                proc.check_returncode()
        line=path.read_text()
        assert 'test result: ok. 1 passed' in line
        assert ('S07Budget debit=' in line)==bool(want)
        assert (' active snapshot=' in line)==bool(want)
        if want:
            assert f'debit={minimum} existing=0 limit={mib*unit-margin} headroom={margin}'in line
            assert ('low=Some(true)' if schedule=='one' else 'low=Some(false)') in line
            assert 'unmeasured: 0' in line and 'complete: true' in line and 'over: false' in line
        else: assert 'original hardware RT' in line
        row=dict(period=period,mib=mib,schedule=schedule,minimum_B=minimum,debit_B=minimum if want else 0,margin_B=margin,available_B=mib*unit-margin,spare_B=mib*unit-margin-minimum,mask=want,log=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        report.append(row)
        print(period,mib,'mask',want,'spare',row['spare_B'])
if 'export' in os.sys.argv:
    with (Path(os.environ['L'])/'host-boundaries.csv').open('x') as f:
        d=csv.DictWriter(f,report[0].keys());d.writeheader();d.writerows(report)
