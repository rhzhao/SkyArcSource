"""R6 author identity and synthetic failure sources. All sidecars live in memory."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from order_check import require

ROOT = Path(__file__).resolve().parent
PIN = '37fd33dea31a2d4d24353eac76d1edf3d3749a1eb478721c0833184c1771bb30'
PLANES = ('A-E','G-E','A-C','G-C','D')


def manifest(path):
    rows = [line.split('  ',1) for line in path.read_text().splitlines()]
    result = {name:digest for digest,name in rows}
    require(len(rows)==len(result), 'duplicate manifest entry')
    return result


def authors():
    pin = ROOT/'authors.sha256'
    require(sha256(pin.read_bytes()).hexdigest()==PIN, 'untrusted author manifest')
    require(not (ROOT/'comparators.patch').exists(), 'withdrawn comparator patch')
    hashes = manifest(pin)
    require(len(hashes)==10, 'incomplete author manifest')
    for name, digest in hashes.items():
        path = ROOT/name
        require(path.resolve()==path and sha256(path.read_bytes()).hexdigest()==digest, name)
    # The final delivery must bind the same pristine copies as the author pin.
    delivered = manifest(ROOT/'DELIVERY.sha256')
    require(all(delivered.get(k)==v for k,v in hashes.items()), 'delivery/author drift')
    sys.path[:0] = [str(ROOT/'G1'),str(ROOT/'G2')]
    import pair
    import hit_pair
    for name in hashes:
        path = ROOT/name
        if path.suffix=='.py':
            require(Path(sys.modules[path.stem].__file__).resolve()==path, 'shadowed '+name)
    require(pair.PLANES==PLANES[:4] and set(hit_pair.KEYS)==set(PLANES[:4]), 'plane drift')
    require(pair.decode.manifest('GC3')==hit_pair.manifest(), 'different E/C registry')
    require(all(pair.decode.hash_for('D',i)==hit_pair.receiver_manifest()[str(i)]
                for i in range(1,6)), 'different D registry')
    return pair, hit_pair, hashes


def failure_source(actual, mode):
    # The whole virtual plan agrees with its failure sidecar. Supplying the
    # wrong requested plane must still prevent attribution of the first fault.
    files = {}

    class MemoryPath(type(ROOT)):
        def lstat(self):
            if self not in files:
                raise FileNotFoundError(self)
            return object()

        def is_file(self):
            return self in files

        def is_symlink(self):
            return False

        def read_text(self, *args, **kwargs):
            return json.dumps(files[self])

        def open(self, *args, **kwargs):
            raise AssertionError('attempted to read a payload after rejection')

    east, cold = mode=='east', mode=='cold'
    run = 'synthetic-'+mode+'-'+actual
    base = MemoryPath(ROOT)/'tmp'/'memory'/run
    duo = 'nora-photos' if east else 'photos'
    stem = 'GP-East/frame-0550' if east else 'warmup/21' if cold else '21'
    path = base/'data'/(stem+'.gp219')
    args = ['--duo',duo,'--run',run,'--quality','1','--experiment219','GP','--only-period','1']
    args += ['--gp219-east-window'] if east else ['--only-shot','21']
    if actual!='D':
        args += ['--gp219-plane',actual]
    files[base/'run.json'] = dict(run=run,mode=duo,quality=1,arm='GP',plane=actual,
                                  args=args,ids=['01','02','03','04','05'] if east else ['21'],period=1)
    files[path.with_suffix('.gp219.failure.json')] = dict(
        run=run,plane=actual,shot=4 if east else 21,serial=550 if east else 1,period=1,
        cold=cold,nora=east,schema='GP219-REJECT-R5',accepted=False,samples=0,
        failure_code=1,failure_reason='UnmeasuredWriter')
    return path


def sidecars(pair):
    def failure(fn):
        try:
            fn()
        except ValueError as error:
            return str(error)
        raise AssertionError('sidecar accepted')

    rows = []
    for mode in ('survey','cold','east'):
        for actual in PLANES:
            path = failure_source(actual,mode)
            for expected in PLANES:
                if expected=='D':
                    result = failure(lambda: pair.decode.decode(path))
                else:
                    paths = [path if plane==expected else path.parent/plane/path.name
                             for plane in pair.PLANES]
                    result = failure(lambda: pair.compare(paths,'GC3'))
                selected = failure(lambda: pair.decode.select(path,False,expected))
                require(result==selected, 'direct/selected disagreement')
                if expected==actual:
                    require('GP219 failure 1 UnmeasuredWriter' in result
                            and 'plane='+expected+' ' in result, result)
                else:
                    require(result=='invalid GP rejection source (cause unverified)', result)
                rows.append(dict(mode=mode,plan=actual,requested=expected,
                                 status='rejected',cause_verified=(expected==actual)))
    return rows
